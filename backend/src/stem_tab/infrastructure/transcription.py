from __future__ import annotations

import threading
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from stem_tab.domain.music import Note, Sensitivity
from stem_tab.domain.services.note_cleanup import NoteCleanup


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

    def transcribe(self, audio: Path, pitch_range: tuple[int, int] | None = None,
                   sensitivity: Sensitivity = Sensitivity.NORMAL) -> list[Note]:
        signal, rate = read_wav_mono(audio)
        notes = self._segment(self._track(signal, rate), self.hop / rate)
        if pitch_range:
            notes = [n for n in notes if pitch_range[0] <= n.pitch <= pitch_range[1]]
        return notes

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



@dataclass(frozen=True)
class BasicPitchParams:
    onset_threshold: float  # 音の始まりとみなす確率
    frame_threshold: float  # 鳴り続けているとみなす確率
    min_note_ms: float  # これより短い音は捨てる
    cleanup: NoteCleanup | None = None


# 感度ごとの設定。GuitarSet で探索した結果（scripts/eval_guitarset.py）から選んだ。
# 探索に使っていない 100 曲で、標準は 適合率 0.84 / 再現率 0.81 / F 値 0.81。
SENSITIVITY_PARAMS: dict[Sensitivity, BasicPitchParams] = {
    Sensitivity.STRICT: BasicPitchParams(0.7, 0.5, 50, NoteCleanup()),  # 適合率 0.86 / 再現率 0.80
    Sensitivity.NORMAL: BasicPitchParams(0.6, 0.4, 80, NoteCleanup()),
    # 以前の既定値。適合率 0.71 / 再現率 0.86
    Sensitivity.SENSITIVE: BasicPitchParams(0.5, 0.3, 80, None),
}


class BasicPitchTranscriber:
    """Spotify Basic Pitch (https://github.com/spotify/basic-pitch) で多声の採譜を行う。

    モデルの推論結果（音高ごとの確率）は音声ファイルの隣に保存して使い回す。
    感度やチューニングを変えたときは、しきい値の当て直しだけで済む（数秒）。
    """

    name = "basic_pitch"

    def __init__(self, params: dict[Sensitivity, BasicPitchParams] | None = None) -> None:
        self.params = params or SENSITIVITY_PARAMS
        self._model = None
        self._lock = threading.Lock()  # 複数パートを同時に採譜しても、モデルの読み込みは 1 回だけ

    def transcribe(self, audio: Path, pitch_range: tuple[int, int] | None = None,
                   sensitivity: Sensitivity = Sensitivity.NORMAL) -> list[Note]:
        return self.notes_from_model_output(self._model_output(audio), pitch_range, self.params[sensitivity])

    def _model_output(self, audio: Path) -> dict[str, np.ndarray]:
        cache = audio.with_name(f".{audio.name}.basic-pitch.npz")
        if cache.exists() and cache.stat().st_mtime >= audio.stat().st_mtime:
            with np.load(cache) as data:
                return {k: data[k] for k in data.files}

        # 重いので使うときだけ読み込む
        from basic_pitch import ICASSP_2022_MODEL_PATH
        from basic_pitch.inference import Model, run_inference

        with self._lock:
            if self._model is None:
                self._model = Model(ICASSP_2022_MODEL_PATH)
        output = run_inference(audio, self._model)
        np.savez_compressed(cache, **output)
        return output

    @staticmethod
    def notes_from_model_output(output: dict, pitch_range: tuple[int, int] | None = None,
                                params: BasicPitchParams = SENSITIVITY_PARAMS[Sensitivity.NORMAL]) -> list[Note]:
        """モデルの出力（音高ごとの確率）からノート列を作る。しきい値の調整はここだけで済む。"""
        from basic_pitch.constants import AUDIO_SAMPLE_RATE, FFT_HOP
        from basic_pitch.note_creation import model_output_to_notes

        low, high = pitch_range or (None, None)
        hz = lambda midi: 440.0 * 2 ** ((midi - 69) / 12)  # noqa: E731
        _, events = model_output_to_notes(
            output,
            onset_thresh=params.onset_threshold,
            frame_thresh=params.frame_threshold,
            min_note_len=int(round(params.min_note_ms / 1000 * AUDIO_SAMPLE_RATE / FFT_HOP)),
            # 半音の半分だけ外側まで許す（音程の揺れで範囲外にならないように）
            min_freq=hz(low - 0.5) if low is not None else None,
            max_freq=hz(high + 0.5) if high is not None else None,
            include_pitch_bends=False,
        )
        notes = [Note(pitch=int(pitch), start=float(start), duration=float(end - start),
                      velocity=int(min(127, max(1, amp * 127))))
                 for start, end, pitch, amp, *_ in events]
        if low is not None and high is not None:
            notes = [n for n in notes if low <= n.pitch <= high]
        notes.sort(key=lambda n: (n.start, n.pitch))
        return params.cleanup.apply(notes) if params.cleanup else notes
