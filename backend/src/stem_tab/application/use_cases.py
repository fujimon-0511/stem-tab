"""ユースケース: アプリが提供する操作。ポートだけに依存し、具体的な実装は知らない。"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import BinaryIO

from stem_tab.application.errors import JobNotFound, UnsupportedAudioFormat
from stem_tab.application.ports import (
    AudioAnalyzer,
    FileStorage,
    JobRepository,
    StemSeparator,
    TaskRunner,
    Transcriber,
)
from stem_tab.domain.job import Job, JobStatus, StemType
from stem_tab.domain.music import Instrument, Tuning
from stem_tab.domain.services.fingering import FingeringService

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aiff", ".aif"}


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
    """分離 → 解析 → 採譜 → 運指推定 のパイプラインを実行する。"""

    def __init__(self, repo: JobRepository, storage: FileStorage, separator: StemSeparator,
                 analyzer: AudioAnalyzer, transcriber: Transcriber,
                 fingering: FingeringService) -> None:
        self.repo = repo
        self.storage = storage
        self.separator = separator
        self.analyzer = analyzer
        self.transcriber = transcriber
        self.fingering = fingering

    def execute(self, job_id: str, source_key: str) -> Job:
        job = GetJob(self.repo).execute(job_id)
        try:
            source = self.storage.path_of(source_key)

            self._step(job, JobStatus.SEPARATING)
            stems = self.separator.separate(source, self.storage.work_dir(job.id) / "stems")
            job.attach_stems({stem: self.storage.key_of(path) for stem, path in stems.items()})

            self._step(job, JobStatus.ANALYZING)
            job.record_analysis(self.analyzer.analyze(source))

            self._step(job, JobStatus.TRANSCRIBING)
            stem = job.stem_for_transcription()
            pitch_range = (job.tuning.lowest, job.tuning.highest)
            job.record_notes(stem, self.transcriber.transcribe(stems[stem], pitch_range))

            self._step(job, JobStatus.ARRANGING)
            tempo = job.analysis.tempo_bpm if job.analysis else None
            job.complete(self.fingering.arrange(job.notes, job.tuning, tempo))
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
                tuning: Tuning | None = None) -> Job:
        if Path(filename).suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise UnsupportedAudioFormat(
                f"対応していない形式です: {filename}（対応: {', '.join(sorted(SUPPORTED_EXTENSIONS))}）"
            )
        job = Job.create(filename, instrument, tuning)
        key = self.storage.save_upload(job.id, filename, data)
        self.repo.save(job)
        self.runner.submit(lambda: self.process.execute(job.id, key))
        return job


class RearrangeTab:
    """採譜済みのノートを別のチューニングでタブ譜にし直す（再解析は不要）。"""

    def __init__(self, repo: JobRepository, fingering: FingeringService) -> None:
        self.repo = repo
        self.fingering = fingering

    def execute(self, job_id: str, tuning: Tuning) -> Job:
        job = GetJob(self.repo).execute(job_id)
        tempo = job.analysis.tempo_bpm if job.analysis else None
        job.rearrange(tuning, self.fingering.arrange(job.notes, tuning, tempo))
        self.repo.save(job)
        return job


class GetStemFile:
    def __init__(self, repo: JobRepository, storage: FileStorage) -> None:
        self.repo = repo
        self.storage = storage

    def execute(self, job_id: str, stem: StemType) -> Path:
        job = GetJob(self.repo).execute(job_id)
        if stem not in job.stems:
            raise JobNotFound(f"{job_id}/{stem.value}")
        return self.storage.path_of(job.stems[stem])
