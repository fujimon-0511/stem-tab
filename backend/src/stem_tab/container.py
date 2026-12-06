"""Composition Root: どの実装（アダプタ）を使うかを決める唯一の場所。

新しいモデルを試すときは、infrastructure/ にクラスを追加して下の辞書に1行足す。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from stem_tab.application.ports import (
    AudioAnalyzer,
    FileStorage,
    JobRepository,
    StemSeparator,
    TaskRunner,
    Transcriber,
)
from stem_tab.application.use_cases import (
    GetJob,
    GetStemFile,
    ListJobs,
    ProcessJob,
    SubmitJob,
    UpdatePart,
)
from stem_tab.config import Settings
from stem_tab.domain.services.fingering import FingeringService
from stem_tab.infrastructure.analysis import LibrosaAnalyzer, NullAnalyzer
from stem_tab.infrastructure.persistence import InMemoryJobRepository, LocalFileStorage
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
}
ANALYZERS: dict[str, Callable[[Settings], AudioAnalyzer]] = {
    "none": lambda s: NullAnalyzer(),
    "librosa": lambda s: LibrosaAnalyzer(),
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

    @property
    def process_job(self) -> ProcessJob:
        return ProcessJob(self.repo, self.storage, self.separator, self.analyzer,
                          self.transcriber, self.fingering)

    @property
    def submit_job(self) -> SubmitJob:
        return SubmitJob(self.repo, self.storage, self.runner, self.process_job)

    @property
    def get_job(self) -> GetJob:
        return GetJob(self.repo)

    @property
    def list_jobs(self) -> ListJobs:
        return ListJobs(self.repo)

    @property
    def update_part(self) -> UpdatePart:
        return UpdatePart(self.repo, self.storage, self.transcriber, self.fingering)

    @property
    def get_stem_file(self) -> GetStemFile:
        return GetStemFile(self.repo, self.storage)


def build_container(settings: Settings | None = None, **overrides) -> Container:
    """設定から部品を組み立てる。テストでは overrides で好きな部品に差し替えられる。"""
    s = settings or Settings.from_env()
    parts = dict(
        settings=s,
        repo=InMemoryJobRepository(),
        storage=LocalFileStorage(s.data_dir),
        runner=ThreadPoolTaskRunner(max_workers=s.workers),
        separator=_pick(SEPARATORS, s.separator, "separator", s),
        transcriber=_pick(TRANSCRIBERS, s.transcriber, "transcriber", s),
        analyzer=_pick(ANALYZERS, s.analyzer, "analyzer", s),
        fingering=FingeringService(),
    )
    parts.update(overrides)
    return Container(**parts)
