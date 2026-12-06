from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ChordSpan:
    """コードが鳴っている区間。label は "C", "Am", "B♭" など。"""

    start: float
    end: float
    label: str


@dataclass(frozen=True)
class LyricWord:
    """歌詞の 1 語（日本語では 1〜数文字）と、歌い始め・終わりの時刻。"""

    start: float
    end: float
    text: str


@dataclass(frozen=True)
class AnalysisResult:
    """楽曲全体の解析結果。推定できなかった項目は None / 空。

    beats: 拍の時刻（秒）。テンポの揺れもそのまま反映される。
    downbeats: beats のうち小節頭（1 拍目）になる拍の番号。
        途中に 2 拍だけの小節などがあっても表せるように、小節頭を 1 つずつ持つ。
    """

    tempo_bpm: float | None = None
    key: str | None = None  # 例: "A minor"
    duration: float | None = None  # 曲の長さ（秒）
    beats: tuple[float, ...] = ()
    beats_per_bar: int = 4
    downbeats: tuple[int, ...] = ()
    chords: tuple[ChordSpan, ...] = field(default_factory=tuple)
    lyrics: tuple[LyricWord, ...] = field(default_factory=tuple)
