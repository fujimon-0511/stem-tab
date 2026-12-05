from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

from stem_tab.domain.music import Note


def read_wav_mono(path: Path) -> tuple[np.ndarray, int]:
    """PCM の WAV を -1.0〜1.0 のモノラル配列で読む（標準ライブラリ + numpy のみ）。"""
    if path.suffix.lower() != ".wav":
        raise ValueError(
            "簡易採譜（naive）は WAV のみ対応です。mp3 などは STEM_TAB_TRANSCRIBER=basic_pitch を使ってください"
        )
    with wave.open(str(path), "rb") as w:
        n_channels, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(w.getnframes())
    if width == 3:  # 24bit は 32bit に詰め直す
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        raw = np.pad(b, ((0, 0), (1, 0))).tobytes()
        width = 4
    dtype = {1: np.uint8, 2: np.int16, 4: np.int32}[width]
    data = np.frombuffer(raw, dtype=dtype).astype(np.float64)
    if width == 1:
        data = data - 128
    data /= float(2 ** (8 * width - 1))
    return data.reshape(-1, n_channels).mean(axis=1), rate


class NaivePitchTranscriber:
    """自己相関（YIN の簡易版）による単音のピッチ検出。

    和音は取れない。AI ライブラリなしで流れを確認するための実装。
    """

    name = "naive"

    def __init__(self, frame: int = 2048, hop: int = 256, fmin: float = 40.0, fmax: float = 1300.0,
                 threshold: float = 0.15, min_duration: float = 0.06, silence_db: float = -45.0) -> None:
        self.frame, self.hop = frame, hop
        self.fmin, self.fmax = fmin, fmax
        self.threshold = threshold
        self.min_duration = min_duration
        self.silence = 10 ** (silence_db / 20)

    def transcribe(self, audio: Path) -> list[Note]:
        signal, rate = read_wav_mono(audio)
        pitches = self._track(signal, rate)
        return self._segment(pitches, self.hop / rate)

    def _track(self, x: np.ndarray, rate: int) -> list[int | None]:
        min_lag, max_lag = int(rate / self.fmax), int(rate / self.fmin)
        result: list[int | None] = []
        for start in range(0, max(len(x) - self.frame, 0), self.hop):
            seg = x[start:start + self.frame]
            if np.sqrt(np.mean(seg ** 2)) < self.silence:
                result.append(None)
                continue
            # 差分関数 d(τ) = Σ (x[t] - x[t+τ])² を FFT で計算
            n = len(seg)
            spec = np.fft.rfft(seg, 2 * n)
            acf = np.fft.irfft(spec * np.conj(spec))[: max_lag + 1]
            energy = np.cumsum(seg ** 2)
            tau = np.arange(1, max_lag + 1)
            # Σ_{t<n-τ} x_t² + Σ_{t≥τ} x_t² - 2·r(τ)
            d = energy[n - tau - 1] + (energy[-1] - np.concatenate(([0], energy))[tau]) - 2 * acf[1:]
            cmnd = d * tau / np.maximum(np.cumsum(d), 1e-12)  # 累積平均で正規化
            candidates = np.where(cmnd[min_lag - 1:] < self.threshold)[0]
            if len(candidates) == 0:
                result.append(None)
                continue
            lag = candidates[0] + min_lag
            # しきい値を下回った谷の底を探す
            while lag < max_lag and cmnd[lag] < cmnd[lag - 1]:
                lag += 1
            freq = rate / lag
            result.append(int(round(69 + 12 * np.log2(freq / 440.0))))
        return result

    def _segment(self, pitches: list[int | None], hop_sec: float) -> list[Note]:
        notes: list[Note] = []
        current, start = None, 0
        for i, p in enumerate([*pitches, None]):
            if p != current:
                if current is not None and (i - start) * hop_sec >= self.min_duration:
                    notes.append(Note(pitch=current, start=start * hop_sec,
                                      duration=(i - start) * hop_sec))
                current, start = p, i
        return notes


class BasicPitchTranscriber:
    """Spotify Basic Pitch (https://github.com/spotify/basic-pitch) で多声の採譜を行う。"""

    name = "basic_pitch"

    def __init__(self, onset_threshold: float = 0.5, frame_threshold: float = 0.3,
                 min_note_ms: float = 80) -> None:
        self.onset_threshold = onset_threshold
        self.frame_threshold = frame_threshold
        self.min_note_ms = min_note_ms

    def transcribe(self, audio: Path) -> list[Note]:
        from basic_pitch.inference import predict  # 重いので使うときだけ読み込む

        _, _, events = predict(str(audio), onset_threshold=self.onset_threshold,
                               frame_threshold=self.frame_threshold,
                               minimum_note_length=self.min_note_ms)
        return [Note(pitch=int(pitch), start=float(start), duration=float(end - start),
                     velocity=int(min(127, max(1, amp * 127))))
                for start, end, pitch, amp, *_ in events]
