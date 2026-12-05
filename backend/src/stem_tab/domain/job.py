from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum

from stem_tab.domain.analysis import AnalysisResult
from stem_tab.domain.errors import InvalidStateTransition
from stem_tab.domain.music import Instrument, Note, Tuning
from stem_tab.domain.tablature import Tablature


class StemType(str, Enum):
    VOCALS = "vocals"
    DRUMS = "drums"
    BASS = "bass"
    GUITAR = "guitar"
    PIANO = "piano"
    OTHER = "other"
    MIX = "mix"  # 分離していない元音源


class JobStatus(str, Enum):
    PENDING = "pending"
    SEPARATING = "separating"
    ANALYZING = "analyzing"
    TRANSCRIBING = "transcribing"
    ARRANGING = "arranging"
    COMPLETED = "completed"
    FAILED = "failed"


_PIPELINE = [
    JobStatus.PENDING,
    JobStatus.SEPARATING,
    JobStatus.ANALYZING,
    JobStatus.TRANSCRIBING,
    JobStatus.ARRANGING,
    JobStatus.COMPLETED,
]

# 楽器ごとに「どのステムから採譜するか」の優先順位
_STEM_PREFERENCE: dict[Instrument, tuple[StemType, ...]] = {
    Instrument.GUITAR: (StemType.GUITAR, StemType.OTHER, StemType.MIX),
    Instrument.BASS: (StemType.BASS, StemType.MIX),
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class Job:
    """1 曲の解析ジョブ（集約ルート）。状態は決められた順にしか進まない。"""

    id: str
    source_filename: str
    instrument: Instrument
    tuning: Tuning
    status: JobStatus = JobStatus.PENDING
    stems: dict[StemType, str] = field(default_factory=dict)  # ステム → 保存キー
    analysis: AnalysisResult | None = None
    notes: tuple[Note, ...] = ()
    transcribed_stem: StemType | None = None
    tablature: Tablature | None = None
    error: str | None = None
    created_at: datetime = field(default_factory=_now)
    updated_at: datetime = field(default_factory=_now)

    @classmethod
    def create(cls, source_filename: str, instrument: Instrument, tuning: Tuning | None = None) -> Job:
        return cls(
            id=uuid.uuid4().hex,
            source_filename=source_filename,
            instrument=instrument,
            tuning=tuning or Tuning.standard(instrument),
        )

    @property
    def is_finished(self) -> bool:
        return self.status in (JobStatus.COMPLETED, JobStatus.FAILED)

    def advance_to(self, status: JobStatus) -> None:
        if status == JobStatus.FAILED:
            raise InvalidStateTransition("失敗は fail() で記録してください")
        if self.is_finished or _PIPELINE.index(status) <= _PIPELINE.index(self.status):
            raise InvalidStateTransition(f"{self.status.value} から {status.value} には進めません")
        self.status = status
        self.updated_at = _now()

    def attach_stems(self, stems: dict[StemType, str]) -> None:
        if not stems:
            raise InvalidStateTransition("ステムが1つもありません")
        self.stems = dict(stems)
        self.updated_at = _now()

    def stem_for_transcription(self) -> StemType:
        for stem in _STEM_PREFERENCE[self.instrument]:
            if stem in self.stems:
                return stem
        return next(iter(self.stems))

    def record_analysis(self, analysis: AnalysisResult) -> None:
        self.analysis = analysis
        self.updated_at = _now()

    def record_notes(self, stem: StemType, notes: list[Note]) -> None:
        self.transcribed_stem = stem
        self.notes = tuple(sorted(notes, key=lambda n: (n.start, n.pitch)))
        self.updated_at = _now()

    def complete(self, tablature: Tablature) -> None:
        self.tablature = tablature
        self.advance_to(JobStatus.COMPLETED)

    def rearrange(self, tuning: Tuning, tablature: Tablature) -> None:
        """完了済みジョブのチューニングを変えてタブ譜を作り直す。"""
        if self.status != JobStatus.COMPLETED:
            raise InvalidStateTransition("完了したジョブだけ作り直せます")
        self.tuning = tuning
        self.tablature = tablature
        self.updated_at = _now()

    def fail(self, message: str) -> None:
        if self.is_finished:
            raise InvalidStateTransition("終了済みのジョブです")
        self.status = JobStatus.FAILED
        self.error = message
        self.updated_at = _now()
