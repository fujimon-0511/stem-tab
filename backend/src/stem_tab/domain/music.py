from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from stem_tab.domain.errors import InvalidTuning

NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def midi_to_name(midi: int) -> str:
    """60 -> 'C4'"""
    return f"{NOTE_NAMES[midi % 12]}{midi // 12 - 1}"


FLAT_NAMES = ("C", "D♭", "D", "E♭", "E", "F", "G♭", "G", "A♭", "A", "B♭", "B")
# ♭ で書くのが慣習のキー（主音, 長調か）
_FLAT_KEYS = {(5, True), (10, True), (3, True), (8, True), (1, True), (6, True),
              (2, False), (7, False), (0, False), (5, False), (10, False), (3, False)}


def key_prefers_flats(key: str | None) -> bool:
    """'F major' → True（B♭ と書く）、'E minor' → False（F# と書く）。"""
    if not key:
        return False
    tonic, _, mode = key.partition(" ")
    names = NOTE_NAMES if tonic in NOTE_NAMES else FLAT_NAMES
    if tonic not in names:
        return False
    return (names.index(tonic), mode != "minor") in _FLAT_KEYS


def pitch_class_name(pc: int, flats: bool = False) -> str:
    return (FLAT_NAMES if flats else NOTE_NAMES)[pc % 12]


def key_name(tonic: int, major: bool) -> str:
    """キーの表記。B♭ major のように慣習に合わせて ♭ を使う。"""
    flats = (tonic % 12, major) in _FLAT_KEYS
    return f"{pitch_class_name(tonic, flats)} {'major' if major else 'minor'}"


def name_to_midi(name: str) -> int:
    """'E2' -> 40, 'C#4' -> 61"""
    name = name.strip()
    pitch, octave = (name[:2], name[2:]) if len(name) > 2 and name[1] in "#b" else (name[:1], name[1:])
    pitch = pitch.upper().replace("DB", "C#").replace("EB", "D#").replace("GB", "F#")
    pitch = pitch.replace("AB", "G#").replace("BB", "A#")
    if pitch not in NOTE_NAMES:
        raise InvalidTuning(f"不明な音名です: {name}")
    return NOTE_NAMES.index(pitch) + (int(octave) + 1) * 12


@dataclass(frozen=True)
class Note:
    """採譜結果の1音。時間は秒、音高は MIDI ノート番号。"""

    pitch: int
    start: float
    duration: float
    velocity: int = 80

    @property
    def end(self) -> float:
        return self.start + self.duration

    @property
    def name(self) -> str:
        return midi_to_name(self.pitch)


class Instrument(str, Enum):
    GUITAR = "guitar"
    BASS = "bass"


@dataclass(frozen=True)
class Tuning:
    """弦の開放音。strings[0] が 1 弦（最も高い弦）。"""

    name: str
    strings: tuple[int, ...]
    max_fret: int = 22

    def __post_init__(self) -> None:
        if not 4 <= len(self.strings) <= 8:
            raise InvalidTuning("弦の数は 4〜8 本にしてください")
        if list(self.strings) != sorted(self.strings, reverse=True):
            raise InvalidTuning("1 弦から順に高い音 → 低い音で指定してください")

    @property
    def lowest(self) -> int:
        return self.strings[-1]

    @property
    def highest(self) -> int:
        return self.strings[0] + self.max_fret

    def can_play(self, pitch: int) -> bool:
        return self.lowest <= pitch <= self.highest

    def string_names(self) -> list[str]:
        return [NOTE_NAMES[s % 12] for s in self.strings]

    @classmethod
    def from_names(cls, names: list[str], name: str = "custom", max_fret: int = 22) -> Tuning:
        """['E4','B3','G3','D3','A2','E2'] のような 1 弦→低音弦の並びから作る。"""
        return cls(name=name, strings=tuple(name_to_midi(n) for n in names), max_fret=max_fret)

    @classmethod
    def standard(cls, instrument: Instrument) -> Tuning:
        return STANDARD_TUNINGS[instrument]


class Sensitivity(str, Enum):
    """採譜でどこまで音を拾うか。

    厳しめ: 余計な音は少ないが、弱い音（和音の内側の音など）が抜けやすい
    多めに拾う: 抜けは少ないが、倍音や雑音も音として出やすい
    """

    STRICT = "strict"
    NORMAL = "normal"
    SENSITIVE = "sensitive"


STANDARD_TUNINGS: dict[Instrument, Tuning] = {
    Instrument.GUITAR: Tuning("standard", (64, 59, 55, 50, 45, 40), max_fret=22),
    # ベースは 5 弦（B E A D G）を標準にする
    Instrument.BASS: Tuning("5-string", (43, 38, 33, 28, 23), max_fret=24),
}

PRESET_TUNINGS: dict[str, Tuning] = {
    "guitar-standard": STANDARD_TUNINGS[Instrument.GUITAR],
    "guitar-drop-d": Tuning("drop-d", (64, 59, 55, 50, 45, 38), max_fret=22),
    "guitar-half-down": Tuning("half-step-down", (63, 58, 54, 49, 44, 39), max_fret=22),
    "bass-standard": STANDARD_TUNINGS[Instrument.BASS],
    "bass-half-down": Tuning("5-string-half-down", (42, 37, 32, 27, 22), max_fret=24),
    "bass-4-standard": Tuning("4-string", (43, 38, 33, 28), max_fret=20),
    "bass-4-drop-d": Tuning("4-string-drop-d", (43, 38, 33, 26), max_fret=20),
}
