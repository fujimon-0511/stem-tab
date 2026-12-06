"""ユースケース: アプリが提供する操作。ポートだけに依存し、具体的な実装は知らない。"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import BinaryIO

from stem_tab.application.errors import JobNotFound, UnsupportedAudioFormat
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
from stem_tab.domain.job import Job, JobStatus, Part, StemType
from stem_tab.domain.music import Instrument, Sensitivity, Tuning
from stem_tab.domain.services.fingering import FingeringService
from stem_tab.domain.tablature import Tablature

logger = logging.getLogger(__name__)

# 動画（mp4 など）は音声だけを取り出して使う
SUPPORTED_EXTENSIONS = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aiff", ".aif",
                        ".mp4", ".m4v", ".mov", ".webm"}


class Transcribers:
    """パートごとに使う採譜の部品。指定のないパートは default を使う。

    例: ベースは 1 度に 1 音なので、単音に強い専用の採譜を使う。
    """

    def __init__(self, default: Transcriber, by_stem: Mapping[StemType, Transcriber] | None = None) -> None:
        self.default = default
        self.by_stem = dict(by_stem or {})

    def for_stem(self, stem: StemType) -> Transcriber:
        return self.by_stem.get(stem, self.default)


class GetJob:
    def __init__(self, repo: JobRepository) -> None:
        self.repo = repo

    def execute(self, job_id: str) -> Job:
        job = self.repo.get(job_id)
        if job is None:
            raise JobNotFound(job_id)
        return job


class ListJobs:
    def __init__(self, repo: JobRepository) -> None:
        self.repo = repo

    def execute(self) -> list[Job]:
        return sorted(self.repo.list(), key=lambda j: j.created_at, reverse=True)


class ProcessJob:
    """分離 → 解析 → 採譜 → 歌詞 → 運指推定 のパイプラインを実行する。"""

    def __init__(self, repo: JobRepository, storage: FileStorage, separator: StemSeparator,
                 analyzer: AudioAnalyzer, transcribers: Transcribers,
                 fingering: FingeringService, lyrics: LyricsTranscriber | None = None,
                 workers: int = 3, converter: AudioConverter | None = None) -> None:
        self.converter = converter  # 動画や mp3 を WAV にする（None なら変換しない）
        self.workers = workers  # 同時に進める処理の数
        self.repo = repo
        self.storage = storage
        self.separator = separator
        self.analyzer = analyzer
        self.transcribers = transcribers
        self.fingering = fingering
        self.lyrics = lyrics

    def execute(self, job_id: str, source_key: str | None = None) -> Job:
        job = GetJob(self.repo).execute(job_id)
        try:
            key = source_key or job.source
            if key is None:
                raise ValueError("元の音源が見つかりません")
            source = self.storage.path_of(key)

            self._step(job, JobStatus.SEPARATING)
            if self.converter is not None:
                source = self.converter.to_wav(source)
                job.source = self.storage.key_of(source)  # 再解析では変換済みの WAV を使う
            stems = self.separator.separate(source, self.storage.work_dir(job.id) / "stems")
            job.attach_stems({stem: self.storage.key_of(path) for stem, path in stems.items()})

            # 歌詞・解析・各パートの採譜はお互いの結果を使わないので、同時に進める。
            # どれも CPU を一部しか使わない時間が長く、並べると全体が速くなる。
            # 結果の記録（job の更新）はこのスレッドだけで行う。
            with ThreadPoolExecutor(max_workers=self.workers) as pool:
                lyrics = (pool.submit(self.lyrics.transcribe_lyrics, stems[StemType.VOCALS])
                          if self.lyrics is not None and StemType.VOCALS in stems else None)
                analysis = pool.submit(self.analyzer.analyze, source, stems)
                notes = {part.stem: pool.submit(self.transcribers.for_stem(part.stem).transcribe,
                                                stems[part.stem], part.pitch_range, part.sensitivity)
                         for part in job.parts.values()}

                self._step(job, JobStatus.ANALYZING)
                job.record_analysis(analysis.result())

                self._step(job, JobStatus.TRANSCRIBING)
                for stem, future in notes.items():
                    job.record_notes(stem, future.result())
                    self.repo.save(job)

                if lyrics is not None:
                    self._step(job, JobStatus.LYRICS)
                    try:
                        job.record_lyrics(lyrics.result())
                    except Exception:  # 歌詞が取れなくてもタブ譜は作る
                        logger.exception("job %s: lyrics failed", job.id)

            self._step(job, JobStatus.ARRANGING)
            for part in job.parts.values():
                if part.has_tab:
                    job.record_tablature(part.stem, _arrange(self.fingering, job, part))
            job.complete()
        except Exception as exc:  # 1 曲の失敗でサーバー全体を止めない
            logger.exception("job %s failed", job.id)
            job.fail(f"{type(exc).__name__}: {exc}")
        self.repo.save(job)
        return job

    def _step(self, job: Job, status: JobStatus) -> None:
        job.advance_to(status)
        self.repo.save(job)  # 進捗を外から見えるようにする


class SubmitJob:
    """音源を受け取り、ジョブを登録して処理を開始する。"""

    def __init__(self, repo: JobRepository, storage: FileStorage, runner: TaskRunner,
                 process: ProcessJob) -> None:
        self.repo = repo
        self.storage = storage
        self.runner = runner
        self.process = process

    def execute(self, filename: str, data: BinaryIO, instrument: Instrument,
                tuning: Tuning | None = None, sensitivity: Sensitivity = Sensitivity.NORMAL) -> Job:
        if Path(filename).suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise UnsupportedAudioFormat(
                f"対応していない形式です: {filename}（対応: {', '.join(sorted(SUPPORTED_EXTENSIONS))}）"
            )
        job = Job.create(filename, instrument, tuning, sensitivity)
        job.source = self.storage.save_upload(job.id, filename, data)
        self.repo.save(job)
        self.runner.submit(lambda: self.process.execute(job.id))
        return job


class ReprocessJob:
    """解析済み（または失敗した）曲を、保存してある元音源から最初からやり直す。

    解析の方法を改良したあとや、途中で止まった曲に使う。アップロードし直す必要はない。
    """

    def __init__(self, repo: JobRepository, runner: TaskRunner, process: ProcessJob) -> None:
        self.repo = repo
        self.runner = runner
        self.process = process

    def execute(self, job_id: str) -> Job:
        job = GetJob(self.repo).execute(job_id)
        job.restart()
        self.repo.save(job)
        self.runner.submit(lambda: self.process.execute(job.id))
        return job


class RecoverInterruptedJobs:
    """起動時に呼ぶ。前回サーバーが止まったときに処理中だった曲を「失敗」にして、再解析できるようにする。"""

    MESSAGE = "処理の途中でサーバーが止まりました。「再解析」でやり直せます"

    def __init__(self, repo: JobRepository) -> None:
        self.repo = repo

    def execute(self) -> int:
        count = 0
        for job in self.repo.list():
            if not job.is_finished:
                job.fail(self.MESSAGE)
                self.repo.save(job)
                count += 1
        return count


class UpdatePart:
    """パートのチューニングや感度を変えて作り直す。

    チューニングだけなら運指推定のやり直しで済む（一瞬）。
    感度を変えると採譜からやり直すが、モデルの推論結果は使い回されるので数秒で済む。
    """

    def __init__(self, repo: JobRepository, storage: FileStorage, transcribers: Transcribers,
                 fingering: FingeringService) -> None:
        self.repo = repo
        self.storage = storage
        self.transcribers = transcribers
        self.fingering = fingering

    def execute(self, job_id: str, stem: StemType, tuning: Tuning | None = None,
                sensitivity: Sensitivity | None = None) -> Job:
        job = GetJob(self.repo).execute(job_id)
        before = job.parts[stem].sensitivity if stem in job.parts else None
        part = job.change_part(stem, tuning, sensitivity)
        # 音域が変わる（チューニング変更）か感度が変わったら、採譜からやり直す
        if sensitivity not in (None, before) or tuning is not None:
            audio = self.storage.path_of(job.stems[stem])
            job.record_notes(stem, self.transcribers.for_stem(stem).transcribe(
                audio, part.pitch_range, part.sensitivity))
        if part.has_tab:
            job.record_tablature(stem, _arrange(self.fingering, job, part))
        self.repo.save(job)
        return job


def _arrange(fingering: FingeringService, job: Job, part: Part) -> Tablature:
    assert part.tuning is not None
    tempo = job.analysis.tempo_bpm if job.analysis else None
    return fingering.arrange(part.notes, part.tuning, tempo)


class GetStemFile:
    def __init__(self, repo: JobRepository, storage: FileStorage) -> None:
        self.repo = repo
        self.storage = storage

    def execute(self, job_id: str, stem: StemType) -> Path:
        job = GetJob(self.repo).execute(job_id)
        if stem not in job.stems:
            raise JobNotFound(f"{job_id}/{stem.value}")
        return self.storage.path_of(job.stems[stem])
