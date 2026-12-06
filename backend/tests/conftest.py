from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

import pytest

from stem_tab.config import Settings
from stem_tab.container import build_container
from stem_tab.domain.analysis import AnalysisResult
from stem_tab.domain.job import StemType
from stem_tab.domain.music import Note, Sensitivity
from stem_tab.infrastructure.task_runners import InlineTaskRunner


def write_sine_wav(path: Path, freqs: list[float], seconds_each: float = 0.4,
                   rate: int = 22050) -> Path:
    """周波数を順に鳴らすテスト用 WAV（16bit モノラル）を作る。"""
    frames = bytearray()
    for f in freqs:
        for i in range(int(rate * seconds_each)):
            frames += struct.pack("<h", int(0.5 * 32767 * math.sin(2 * math.pi * f * i / rate)))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    return path


class FakeTranscriber:
    name = "fake"

    def __init__(self, notes: list[Note], notes_by_file: dict[str, list[Note]] | None = None) -> None:
        self.notes = notes
        self.notes_by_file = notes_by_file or {}  # ステムのファイル名（拡張子なし）→ ノート
        self.calls: list[tuple] = []

    def transcribe(self, audio: Path, pitch_range: tuple[int, int] | None = None,
                   sensitivity: Sensitivity = Sensitivity.NORMAL) -> list[Note]:
        self.calls.append((audio.name, pitch_range, sensitivity))
        notes = self.notes_by_file.get(audio.stem, self.notes)
        if pitch_range:
            notes = [n for n in notes if pitch_range[0] <= n.pitch <= pitch_range[1]]
        return list(notes)


class FakeAnalyzer:
    name = "fake"

    def analyze(self, audio: Path, stems=None) -> AnalysisResult:
        return AnalysisResult(tempo_bpm=120.0, key="E minor")


class BrokenTranscriber:
    name = "broken"

    def transcribe(self, audio: Path, pitch_range: tuple[int, int] | None = None,
                   sensitivity: Sensitivity = Sensitivity.NORMAL) -> list[Note]:
        raise RuntimeError("model crashed")


@pytest.fixture
def make_container(tmp_path):
    def make(**overrides):
        return build_container(Settings(data_dir=tmp_path / "data"),
                               runner=InlineTaskRunner(), **overrides)
    return make


class FakeSeparator:
    """元音源をコピーして、指定したステムがあるように見せる。"""

    name = "fake"

    def __init__(self, stems: list[StemType]) -> None:
        self.stems = stems

    def separate(self, audio: Path, output_dir: Path) -> dict[StemType, Path]:
        output_dir.mkdir(parents=True, exist_ok=True)
        result = {}
        for stem in self.stems:
            target = output_dir / f"{stem.value}{audio.suffix}"
            target.write_bytes(audio.read_bytes())
            result[stem] = target
        return result
