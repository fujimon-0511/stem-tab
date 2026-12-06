"""Composition Root: どの実装（アダプタ）を使うかを決める唯一の場所。

新しいモデルを試すときは、infrastructure/ にクラスを追加して下の辞書に1行足す。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from stem_tab.application.ports import (
    AudioAnalyzer,
    AudioConverter,
    FileStorage,
    JobRepository,
    LyricsTranscriber,
    StemSeparator,
    TaskRunner,
    Transcriber,
)
from stem_tab.application.use_cases import (
    GetJob,
    GetStemFile,
    ListJobs,
    ProcessJob,
    RecoverInterruptedJobs,
    ReprocessJob,
    SubmitJob,
    Transcribers,
    UpdatePart,
)
from stem_tab.config import Settings
from stem_tab.domain.job import StemType
from stem_tab.domain.services.fingering import FingeringService
from stem_tab.infrastructure.analysis import LibrosaAnalyzer, NullAnalyzer
from stem_tab.infrastructure.audio_convert import FfmpegAudioConverter
from stem_tab.infrastructure.bass_transcription import MonoBassTranscriber
from stem_tab.infrastructure.lyrics import WhisperLyricsTranscriber
from stem_tab.infrastructure.persistence import FileJobRepository, InMemoryJobRepository, LocalFileStorage
from stem_tab.infrastructure.separation import DemucsSeparator, PassthroughSeparator
from stem_tab.infrastructure.task_runners import ThreadPoolTaskRunner
from stem_tab.infrastructure.transcription import BasicPitchTranscriber, NaivePitchTranscriber

SEPARATORS: dict[str, Callable[[Settings], StemSeparator]] = {
    "passthrough": lambda s: PassthroughSeparator(),
    "demucs": lambda s: DemucsSeparator(model=s.demucs_model, device=s.device),
}
TRANSCRIBERS: dict[str, Callable[[Settings], Transcriber]] = {
    "naive": lambda s: NaivePitchTranscriber(),
    "basic_pitch": lambda s: BasicPitchTranscriber(),
    "mono_bass": lambda s: MonoBassTranscriber(),
}
ANALYZERS: dict[str, Callable[[Settings], AudioAnalyzer]] = {
    "none": lambda s: NullAnalyzer(),
    "librosa": lambda s: LibrosaAnalyzer(),
}
LYRICS: dict[str, Callable[[Settings], LyricsTranscriber | None]] = {
    "none": lambda s: None,
    "whisper": lambda s: WhisperLyricsTranscriber(model=s.whisper_model),
}
REPOSITORIES: dict[str, Callable[[Settings], JobRepository]] = {
    "file": lambda s: FileJobRepository(s.data_dir),
    "memory": lambda s: InMemoryJobRepository(),
}


def _pick(registry: dict[str, Callable[[Settings], object]], key: str, kind: str,
          settings: Settings):
    if key not in registry:
        raise ValueError(f"{kind} '{key}' は登録されていません（選択肢: {', '.join(registry)}）")
    return registry[key](settings)


@dataclass
class Container:
    settings: Settings
    repo: JobRepository
    storage: FileStorage
    runner: TaskRunner
    separator: StemSeparator
    transcriber: Transcriber
    analyzer: AudioAnalyzer
    fingering: FingeringService
    # ベースパートだけ別の採譜を使うとき（None なら transcriber と同じ）
    bass_transcriber: Transcriber | None = None
    lyrics: LyricsTranscriber | None = None
    converter: AudioConverter | None = None

    @property
    def transcribers(self) -> Transcribers:
        by_stem = {StemType.BASS: self.bass_transcriber} if self.bass_transcriber else {}
        return Transcribers(self.transcriber, by_stem)

    @property
    def process_job(self) -> ProcessJob:
        return ProcessJob(self.repo, self.storage, self.separator, self.analyzer,
                          self.transcribers, self.fingering, self.lyrics, converter=self.converter)

    @property
    def submit_job(self) -> SubmitJob:
        return SubmitJob(self.repo, self.storage, self.runner, self.process_job)

    @property
    def reprocess_job(self) -> ReprocessJob:
        return ReprocessJob(self.repo, self.runner, self.process_job)

    @property
    def recover_interrupted_jobs(self) -> RecoverInterruptedJobs:
        return RecoverInterruptedJobs(self.repo)

    @property
    def get_job(self) -> GetJob:
        return GetJob(self.repo)

    @property
    def list_jobs(self) -> ListJobs:
        return ListJobs(self.repo)

    @property
    def update_part(self) -> UpdatePart:
        return UpdatePart(self.repo, self.storage, self.transcribers, self.fingering)

    @property
    def get_stem_file(self) -> GetStemFile:
        return GetStemFile(self.repo, self.storage)


def build_container(settings: Settings | None = None, **overrides) -> Container:
    """設定から部品を組み立てる。テストでは overrides で好きな部品に差し替えられる。"""
    s = settings or Settings.from_env()
    parts = dict(
        settings=s,
        repo=_pick(REPOSITORIES, s.repository, "repository", s),
        storage=LocalFileStorage(s.data_dir),
        runner=ThreadPoolTaskRunner(max_workers=s.workers),
        separator=_pick(SEPARATORS, s.separator, "separator", s),
        transcriber=_pick(TRANSCRIBERS, s.transcriber, "transcriber", s),
        analyzer=_pick(ANALYZERS, s.analyzer, "analyzer", s),
        fingering=FingeringService(),
        bass_transcriber=None if s.bass_transcriber == "same"
        else _pick(TRANSCRIBERS, s.bass_transcriber, "bass_transcriber", s),
        lyrics=_pick(LYRICS, s.lyrics, "lyrics", s),
        converter=FfmpegAudioConverter(),
    )
    parts.update(overrides)
    return Container(**parts)
