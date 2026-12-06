"""拍の目盛り・コード・小節頭・歌詞・ベース専用採譜のテスト。"""

import io
from pathlib import Path

import numpy as np
import pytest
from conftest import FakeSeparator, FakeTranscriber

from stem_tab.domain.analysis import AnalysisResult, ChordSpan, LyricWord
from stem_tab.domain.job import JobStatus, StemType
from stem_tab.domain.music import Instrument, Note, Tuning, key_prefers_flats
from stem_tab.domain.services.beat_grid import BeatGrid
from stem_tab.domain.services.fingering import FingeringService
from stem_tab.domain.services.tab_renderer import render_ascii
from stem_tab.infrastructure.analysis import (
    chord_label,
    chord_templates,
    estimate_chords,
    estimate_downbeats,
)

GUITAR = Tuning.standard(Instrument.GUITAR)


# --- 拍の目盛り ---------------------------------------------------------------


def test_grid_follows_detected_beats_and_downbeats():
    # 1 拍目は 3 番目の拍（1.0 秒）。テンポは少しずつ遅くなる
    beats = (0.0, 0.5, 1.0, 1.52, 2.05, 2.6, 3.16, 3.73, 4.31)
    a = AnalysisResult(beats=beats, downbeats=(2, 6), duration=4.5)
    grid = BeatGrid.build(a, 4.5)
    assert grid.beats[0] <= 0
    # 小節頭が 1.0 秒と 3.16 秒になっている
    starts = [grid.beats[b] for b in grid.bar_starts]
    assert pytest.approx(1.0) in starts and pytest.approx(3.16) in starts
    # 拍の中間は 2 マス目（16 分音符 2 つ分）
    cell = grid.nearest_cell((1.52 + 2.05) / 2)
    assert cell % 4 == 2
    assert grid.cell_time(cell) == pytest.approx((1.52 + 2.05) / 2)
    assert grid.beats[-1] >= 4.5


def test_grid_handles_short_bar_in_the_middle():
    beats = tuple(i * 0.5 for i in range(14))
    # 4 拍・2 拍（変則）・4 拍
    grid = BeatGrid.build(AnalysisResult(beats=beats, downbeats=(0, 4, 6, 10)), 6.5)
    lengths = [(b - a) // 4 for a, b in grid.bars()]
    assert lengths[:3] == [4, 2, 4]


def test_grid_without_beats_uses_tempo():
    grid = BeatGrid.build(None, 3.0, tempo_bpm=120)
    assert grid.cell_time(1) == pytest.approx(0.125)
    assert grid.bars()[1][0] == 16


def test_ascii_shows_chords_and_lyrics_aligned_with_notes():
    tab = FingeringService().arrange([Note(40, 0.0, 0.5), Note(45, 2.0, 0.5)], GUITAR, 120)
    a = AnalysisResult(tempo_bpm=120, beats=tuple(i * 0.5 for i in range(9)), downbeats=(0, 4),
                       chords=(ChordSpan(0, 2, "Em"), ChordSpan(2, 4, "Am")),
                       lyrics=(LyricWord(0.0, 0.4, "ゆめ"), LyricWord(2.0, 2.4, "うた")))
    lines = render_ascii(tab, a).splitlines()
    chord, low_e, lyric = lines[0], lines[6], lines[7]
    assert chord.index("Em") == low_e.index("0")
    # 2 小節目の頭: コード・音・歌詞が同じ列
    am = chord.index("Am")
    assert low_e[am - 1] == "|" or lines[5][am] == "0"
    assert "ゆめ" in lyric and "うた" in lyric


def test_key_spelling():
    assert key_prefers_flats("F major") and key_prefers_flats("D minor")
    assert not key_prefers_flats("E minor") and not key_prefers_flats("A major")


# --- コード・小節頭の推定 -------------------------------------------------------


def _chroma_for(labels: list[str], noise: float = 0.15, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    names = [chord_label(i, False) for i in range(24)]
    t = chord_templates()
    cols = [t[names.index(lab)] + rng.uniform(0, noise, 12) for lab in labels]
    return np.array(cols).T


def test_chords_follow_progression_and_resist_noise():
    prog = ["C"] * 8 + ["Am"] * 8 + ["F"] * 8 + ["G"] * 8
    chroma = _chroma_for(prog)
    chroma[:, 3] = chord_templates()[14]  # 1 拍だけ G が混ざる（経過音）
    idx = estimate_chords(chroma, None, None, key="C major")
    assert [chord_label(i, False) for i in idx] == prog


def test_power_chord_takes_quality_from_key():
    # 3 度のない D5（D と A だけ）は、F メジャーの曲なら Dm と読む
    chroma = np.zeros((12, 8))
    chroma[[2, 9], :] = 1.0
    assert {chord_label(i, True) for i in estimate_chords(chroma, None, None, key="F major")} == {"Dm"}


def test_downbeats_recover_after_odd_bar():
    # 4 拍子で 1 拍目が強い。途中（16 拍目の後）に 2 拍だけの小節が入る
    strength = []
    for bar_len in [4, 4, 4, 4, 2, 4, 4, 4, 4]:
        strength += [1.0] + [0.0] * (bar_len - 1)
    rng = np.random.default_rng(1)
    downbeats = estimate_downbeats(np.array(strength) + rng.normal(0, 0.1, len(strength)))
    expected = [i for i, s in enumerate(strength) if s == 1.0]
    assert downbeats == expected


# --- パイプライン: ベース専用の採譜と歌詞 ---------------------------------------


class FakeLyrics:
    name = "fake"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def transcribe_lyrics(self, vocals: Path) -> list[LyricWord]:
        self.calls.append(vocals.stem)
        return [LyricWord(1.0, 1.2, "うた"), LyricWord(0.5, 0.7, "ゆめ")]


def test_bass_part_uses_its_own_transcriber_and_lyrics_are_recorded(make_container):
    default = FakeTranscriber([Note(64, 0, 0.5)])
    bass = FakeTranscriber([Note(28, 0, 0.5)])
    lyrics = FakeLyrics()
    c = make_container(separator=FakeSeparator([StemType.GUITAR, StemType.BASS, StemType.VOCALS]),
                       transcriber=default, bass_transcriber=bass, lyrics=lyrics)
    job = c.submit_job.execute("song.wav", io.BytesIO(b"RIFF"), Instrument.GUITAR)
    job = c.get_job.execute(job.id)

    assert job.status == JobStatus.COMPLETED, job.error
    assert [call[0] for call in bass.calls] == ["bass.wav"]
    assert "bass.wav" not in [call[0] for call in default.calls]
    assert lyrics.calls == ["vocals"]
    assert [w.text for w in job.analysis.lyrics] == ["ゆめ", "うた"]  # 時刻順

    # 感度を変えて作り直すときも、ベースは専用の採譜を使う
    c.update_part.execute(job.id, StemType.BASS, sensitivity=job.parts[StemType.BASS].sensitivity.__class__("strict"))
    assert [call[0] for call in bass.calls] == ["bass.wav", "bass.wav"]


def test_lyrics_failure_does_not_break_the_job(make_container):
    class Broken:
        name = "broken"

        def transcribe_lyrics(self, vocals: Path) -> list[LyricWord]:
            raise RuntimeError("no model")

    c = make_container(separator=FakeSeparator([StemType.GUITAR, StemType.VOCALS]),
                       transcriber=FakeTranscriber([Note(64, 0, 0.5)]), lyrics=Broken())
    job = c.get_job.execute(c.submit_job.execute("s.wav", io.BytesIO(b"RIFF"), Instrument.GUITAR).id)
    assert job.status == JobStatus.COMPLETED
    assert job.parts[StemType.GUITAR].tablature is not None


# --- ベース専用の採譜（librosa が必要） -----------------------------------------


def _pluck(freq: float, dur: float, sr: int, rng: np.random.Generator) -> np.ndarray:
    n = int(dur * sr)
    period = int(round(sr / freq))
    buf = rng.uniform(-1, 1, period)
    out = np.empty(n)
    for i in range(n):
        out[i] = buf[i % period]
        buf[i % period] = 0.498 * (buf[i % period] + buf[(i + 1) % period])
    t = np.arange(n) / sr
    out = 0.6 * out + 0.4 * np.sin(2 * np.pi * freq * t) * np.exp(-1.5 * t)
    out[-int(0.01 * sr):] *= np.linspace(1, 0, int(0.01 * sr))
    return out


def test_mono_bass_finds_repeated_notes_and_octaves(tmp_path):
    pytest.importorskip("librosa")
    sf = pytest.importorskip("soundfile")
    from stem_tab.infrastructure.bass_transcription import MonoBassTranscriber

    sr = 22050
    rng = np.random.default_rng(0)
    eighth = 60 / 150 / 2
    # 同じ音の連打・オクターブ・5 弦の低い B を含むフレーズ
    pitches = [28, 28, 28, 28, 33, 45, 33, 45, 23, 23, 35, 23, 31, 33, 35, 36]
    y = np.zeros(int((len(pitches) * eighth + 1) * sr))
    ref = []
    for k, p in enumerate(pitches):
        start = 0.3 + k * eighth
        seg = _pluck(440 * 2 ** ((p - 69) / 12), eighth * 0.9, sr, rng) * 0.6
        s = int(start * sr)
        y[s:s + len(seg)] += seg
        ref.append((start, p))
    wav = tmp_path / "bass.wav"
    sf.write(wav, y / np.abs(y).max() * 0.8, sr)

    notes = MonoBassTranscriber().transcribe(wav, (23, 67))
    hits = sum(any(abs(n.start - t) < 0.05 and n.pitch == p for n in notes) for t, p in ref)
    assert hits >= len(ref) - 1
    assert len(notes) <= len(ref) + 2
