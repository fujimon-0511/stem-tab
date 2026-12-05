from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

import pytest

from stem_tab.config import Settings
from stem_tab.container import build_container
from stem_tab.domain.analysis import AnalysisResult
from stem_tab.domain.music import Note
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

    def __init__(self, notes: list[Note]) -> None:
        self.notes = notes

    def transcribe(self, audio: Path, pitch_range: tuple[int, int] | None = None) -> list[Note]:
        return list(self.notes)


class FakeAnalyzer:
    name = "fake"

    def analyze(self, audio: Path) -> AnalysisResult:
        return AnalysisResult(tempo_bpm=120.0, key="E minor")


class BrokenTranscriber:
    name = "broken"

    def transcribe(self, audio: Path, pitch_range: tuple[int, int] | None = None) -> list[Note]:
        raise RuntimeError("model crashed")


@pytest.fixture
def make_container(tmp_path):
    def make(**overrides):
        return build_container(Settings(data_dir=tmp_path / "data"),
                               runner=InlineTaskRunner(), **overrides)
    return make
