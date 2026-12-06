from __future__ import annotations

import uuid
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from enum import Enum

from stem_tab.domain.analysis import AnalysisResult, LyricWord
from stem_tab.domain.errors import InvalidStateTransition
from stem_tab.domain.music import Instrument, Note, Sensitivity, Tuning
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
    LYRICS = "lyrics"
    ARRANGING = "arranging"
    COMPLETED = "completed"
    FAILED = "failed"


_PIPELINE = [
    JobStatus.PENDING,
    JobStatus.SEPARATING,
    JobStatus.ANALYZING,
    JobStatus.TRANSCRIBING,
    JobStatus.LYRICS,
    JobStatus.ARRANGING,
    JobStatus.COMPLETED,
]

# 分離したパートを何として採譜するか。
# 楽器を指定したパートはタブ譜にし、None のパートは音の一覧（ピアノロール）だけにする。
# ドラムは音の高さがないので採譜しない。
_STEM_PARTS: dict[StemType, Instrument | None] = {
    StemType.GUITAR: Instrument.GUITAR,
    StemType.BASS: Instrument.BASS,
    StemType.VOCALS: None,
    StemType.PIANO: None,
    StemType.OTHER: None,
}

# タブ譜にしないパートの音域（MIDI 番号）。None は制限なし
_NOTE_RANGES: dict[StemType, tuple[int, int] | None] = {
    StemType.VOCALS: (40, 84),  # E2〜C6
    StemType.PIANO: None,
    StemType.OTHER: None,
}

# 最初に表示するパートの優先順位
_MAIN_STEM: dict[Instrument, tuple[StemType, ...]] = {
    Instrument.GUITAR: (StemType.GUITAR, StemType.MIX, StemType.OTHER),
    Instrument.BASS: (StemType.BASS, StemType.MIX),
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class Part:
    """1 つのパートの採譜結果。instrument があるパートだけタブ譜を持つ。"""

    stem: StemType
    instrument: Instrument | None
    sensitivity: Sensitivity
    tuning: Tuning | None = None
    notes: tuple[Note, ...] = ()
    tablature: Tablature | None = None

    @property
    def has_tab(self) -> bool:
        return self.instrument is not None

    @property
    def pitch_range(self) -> tuple[int, int] | None:
        """採譜で拾う音域。楽器の音域外の音（ほかの楽器のにじみ）を拾わないために使う。"""
        if self.tuning is not None:
            return (self.tuning.lowest, self.tuning.highest)
        return _NOTE_RANGES.get(self.stem)


@dataclass
class Job:
    """1 曲の解析ジョブ（集約ルート）。状態は決められた順にしか進まない。

    instrument は「メインの楽器」。分離しない場合はこの楽器としてタブ譜にし、
    画面でも最初に表示する。tuning はメインの楽器のチューニング。
    """

    id: str
    source_filename: str
    instrument: Instrument
    tuning: Tuning
    sensitivity: Sensitivity = Sensitivity.NORMAL
    status: JobStatus = JobStatus.PENDING
    stems: dict[StemType, str] = field(default_factory=dict)  # ステム → 保存キー
    analysis: AnalysisResult | None = None
    parts: dict[StemType, Part] = field(default_factory=dict)
    source: str | None = None  # 元音源の保存キー（再解析に使う）
    error: str | None = None
    created_at: datetime = field(default_factory=_now)
    updated_at: datetime = field(default_factory=_now)

    @classmethod
    def create(cls, source_filename: str, instrument: Instrument, tuning: Tuning | None = None,
               sensitivity: Sensitivity = Sensitivity.NORMAL) -> Job:
        return cls(
            id=uuid.uuid4().hex,
            source_filename=source_filename,
            instrument=instrument,
            tuning=tuning or Tuning.standard(instrument),
            sensitivity=sensitivity,
        )

    @property
    def is_finished(self) -> bool:
        return self.status in (JobStatus.COMPLETED, JobStatus.FAILED)

    @property
    def main_stem(self) -> StemType | None:
        for stem in _MAIN_STEM[self.instrument]:
            if stem in self.parts:
                return stem
        return next(iter(self.parts), None)

    def advance_to(self, status: JobStatus) -> None:
        if status == JobStatus.FAILED:
            raise InvalidStateTransition("失敗は fail() で記録してください")
        if self.is_finished or _PIPELINE.index(status) <= _PIPELINE.index(self.status):
            raise InvalidStateTransition(f"{self.status.value} から {status.value} には進めません")
        self.status = status
        self.updated_at = _now()

    def attach_stems(self, stems: dict[StemType, str]) -> None:
        """分離結果を受け取り、採譜するパートを決める。"""
        if not stems:
            raise InvalidStateTransition("ステムが1つもありません")
        self.stems = dict(stems)
        self.parts = {}
        for stem in stems:
            instrument = self.instrument if stem == StemType.MIX else _STEM_PARTS.get(stem)
            if stem not in _STEM_PARTS and stem != StemType.MIX:
                continue  # ドラムなど
            tuning = None
            if instrument is not None:
                tuning = self.tuning if instrument == self.instrument else Tuning.standard(instrument)
            self.parts[stem] = Part(stem, instrument, self.sensitivity, tuning)
        self.updated_at = _now()

    def record_analysis(self, analysis: AnalysisResult) -> None:
        self.analysis = analysis
        self.updated_at = _now()

    def record_lyrics(self, lyrics: list[LyricWord]) -> None:
        base = self.analysis or AnalysisResult()
        self.analysis = replace(base, lyrics=tuple(sorted(lyrics, key=lambda w: w.start)))
        self.updated_at = _now()

    def _part(self, stem: StemType) -> Part:
        if stem not in self.parts:
            raise InvalidStateTransition(f"{stem.value} は採譜していないパートです")
        return self.parts[stem]

    def record_notes(self, stem: StemType, notes: list[Note]) -> None:
        self._part(stem).notes = tuple(sorted(notes, key=lambda n: (n.start, n.pitch)))
        self.updated_at = _now()

    def record_tablature(self, stem: StemType, tablature: Tablature) -> None:
        part = self._part(stem)
        if not part.has_tab:
            raise InvalidStateTransition(f"{stem.value} はタブ譜にしないパートです")
        part.tablature = tablature
        self.updated_at = _now()

    def complete(self) -> None:
        self.advance_to(JobStatus.COMPLETED)

    def change_part(self, stem: StemType, tuning: Tuning | None = None,
                    sensitivity: Sensitivity | None = None) -> Part:
        """完了済みジョブのパートの設定を変える。作り直しは呼び出し側が行う。"""
        if self.status != JobStatus.COMPLETED:
            raise InvalidStateTransition("完了したジョブだけ作り直せます")
        part = self._part(stem)
        if tuning is not None:
            if not part.has_tab:
                raise InvalidStateTransition(f"{stem.value} はタブ譜にしないパートです")
            part.tuning = tuning
        if sensitivity is not None:
            part.sensitivity = sensitivity
        self.updated_at = _now()
        return part

    def restart(self) -> None:
        """終わったジョブを、同じ元音源・同じ設定で最初からやり直す。"""
        if not self.is_finished:
            raise InvalidStateTransition("処理中のジョブはやり直せません")
        if self.source is None:
            raise InvalidStateTransition("元の音源が残っていないため、やり直せません")
        self.status = JobStatus.PENDING
        self.stems = {}
        self.analysis = None
        self.parts = {}
        self.error = None
        self.updated_at = _now()

    def fail(self, message: str) -> None:
        if self.is_finished:
            raise InvalidStateTransition("終了済みのジョブです")
        self.status = JobStatus.FAILED
        self.error = message
        self.updated_at = _now()
