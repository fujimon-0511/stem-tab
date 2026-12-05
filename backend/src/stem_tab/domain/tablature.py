from __future__ import annotations

from dataclasses import dataclass, field

from stem_tab.domain.music import Note, Tuning


@dataclass(frozen=True)
class TabNote:
    """タブ譜上の1音。string は 1 始まり（1 弦 = 最も高い弦）。"""

    string: int
    fret: int
    start: float
    duration: float
    pitch: int


@dataclass(frozen=True)
class Tablature:
    tuning: Tuning
    notes: tuple[TabNote, ...]
    tempo_bpm: float | None = None
    # 楽器の音域外などで配置できなかった音
    unplayable: tuple[Note, ...] = field(default_factory=tuple)

    @property
    def duration(self) -> float:
        return max((n.start + n.duration for n in self.notes), default=0.0)
