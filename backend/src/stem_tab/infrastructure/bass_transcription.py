"""ベース専用の採譜（単音の音程追跡 + 弾き直しの検出）。

ベースはほとんどの場合 1 度に 1 音しか鳴らさない。和音向けの Basic Pitch は
低音の取りこぼしやオクターブ違いが多い（実曲で鳴っている時間の半分以上が抜けた）ため、
- pYIN（単音の音程追跡）で「どの高さの音が鳴っているか」を求め、
- 音量で「鳴っているかどうか」を決め、
- オンセット検出で「同じ高さの音を弾き直した位置」を見つけて区切り、
- 倍音の並びを見てオクターブの取り違えを直す。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from stem_tab.domain.music import Note, Sensitivity

SR = 22050
HOP = 256  # 約 11.6 ミリ秒
FRAME = 2048
CQT_MIN_MIDI = 21  # A0
CQT_BINS = 84  # 7 オクターブ（倍音の確認用）
_CACHE_VERSION = 3


@dataclass(frozen=True)
class BassParams:
    gate_db: float  # 曲中の最大音量からこの dB 以内の音だけ拾う
    min_prob: float  # pYIN の「音程がある確率」の下限（打撃音や雑音を除く）
    onset_delta: float  # 弾き直しとみなすオンセットの強さ（小さいほど細かく区切る）
    min_note_ms: float  # これより短い音は捨てる


SENSITIVITY_PARAMS: dict[Sensitivity, BassParams] = {
    Sensitivity.STRICT: BassParams(30, 0.10, 0.08, 70),
    Sensitivity.NORMAL: BassParams(38, 0.05, 0.05, 50),
    Sensitivity.SENSITIVE: BassParams(45, 0.02, 0.035, 40),
}


def bass_features(audio: Path) -> dict[str, np.ndarray]:
    """重い計算（pYIN・オンセット強度・CQT）を行う。結果は音声ファイルの隣に保存して使い回す。"""
    cache = audio.with_name(f".{audio.name}.mono-bass-v{_CACHE_VERSION}.npz")
    if cache.exists() and cache.stat().st_mtime >= audio.stat().st_mtime:
        with np.load(cache) as data:
            return {k: data[k] for k in data.files}

    import librosa

    y, _ = librosa.load(str(audio), sr=SR, mono=True)
    # 5 弦ベースの最低音 B0（約 31Hz）〜 24 フレットの G4（約 392Hz）。
    # fill_na=None で「鳴っていない」と判定したフレームにも音程の推定値を入れてもらう。
    # ベースの音程にはサンプリング周波数の半分（11025Hz）で十分で、そのほうが速い
    # （実測で音程の 99.8% が一致）。窓と間隔も半分にして、時刻の細かさは変えない。
    y_low = librosa.resample(y, orig_sr=SR, target_sr=SR // 2)
    f0, _, prob = librosa.pyin(y_low, fmin=28.0, fmax=440.0, sr=SR // 2, frame_length=FRAME // 2,
                               hop_length=HOP // 2, fill_na=None)
    onset = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP, lag=1, max_size=3)
    rms = librosa.feature.rms(y=y, frame_length=FRAME, hop_length=HOP)[0]
    cqt = np.abs(librosa.cqt(y, sr=SR, hop_length=HOP, fmin=librosa.midi_to_hz(CQT_MIN_MIDI),
                             n_bins=CQT_BINS, bins_per_octave=12)).astype(np.float32)
    n = min(len(f0), len(onset), len(rms), cqt.shape[1])
    feats = {"f0": f0[:n], "prob": prob[:n], "onset": onset[:n], "rms": rms[:n], "cqt": cqt[:, :n]}
    np.savez_compressed(cache, **feats)
    return feats


def _onset_frames(env: np.ndarray, delta: float) -> np.ndarray:
    """オンセット強度のピーク（弾いた瞬間）を取り出す。"""
    if len(env) == 0 or env.max() <= 0:
        return np.array([], dtype=int)
    e = env / np.percentile(env, 99.5)
    pre = post = 3  # 前後 35 ミリ秒で一番高い山
    avg = 10
    wait = 5  # 連続検出は 58 ミリ秒あける
    peaks: list[int] = []
    last = -wait - 1
    for i in range(1, len(e) - 1):
        if e[i] < e[max(0, i - pre):i + post + 1].max():
            continue
        if e[i] < e[max(0, i - avg):i + avg + 1].mean() + delta:
            continue
        if i - last <= wait:
            continue
        peaks.append(i)
        last = i
    return np.array(peaks, dtype=int)


def _fix_octave(pitch: int, cqt_mean: np.ndarray) -> int:
    """pYIN が 1 オクターブ下を選んだ音を直す。

    本当の音が p なら、p の 3 倍音（p+19）がはっきり鳴る。
    p+12 の音を p と取り違えた場合、p+12 の倍音（p+12, p+24, p+31 …）しかなく、
    p そのものと p+19 は弱い。基音が録音で弱くなっていても 3 倍音で見分けられる。
    """
    def e(m: int) -> float:
        i = m - CQT_MIN_MIDI
        return float(cqt_mean[i]) if 0 <= i < len(cqt_mean) else 0.0

    odd = max(e(pitch), e(pitch + 19))
    even = e(pitch + 12)
    if even > 2.5 * odd:
        return pitch + 12
    return pitch


def notes_from_features(feats: dict[str, np.ndarray], pitch_range: tuple[int, int] | None,
                        params: BassParams) -> list[Note]:
    f0, prob, env, rms, cqt = feats["f0"], feats["prob"], feats["onset"], feats["rms"], feats["cqt"]
    hop_sec = HOP / SR
    n = len(f0)
    db = 20 * np.log10(np.maximum(rms, 1e-9))
    loud = db >= np.percentile(db, 99.5) - params.gate_db
    voiced = loud & (prob >= params.min_prob) & np.isfinite(f0) & (f0 > 0)
    midi = np.full(n, -1)
    midi[voiced] = np.round(12 * np.log2(f0[voiced] / 440.0) + 69).astype(int)

    # 1〜2 フレームだけ音程が飛ぶ揺れを消す（すぐ前の音に戻るなら前の音とみなす）
    for i in range(1, n - 2):
        if midi[i] != midi[i - 1] and midi[i - 1] >= 0:
            if midi[i + 1] == midi[i - 1] or midi[i + 2] == midi[i - 1]:
                midi[i] = midi[i - 1]
    # 音の途中の短い途切れ（2 フレーム以下）は埋める
    i = 0
    while i < n:
        if midi[i] >= 0:
            i += 1
            continue
        j = i
        while j < n and midi[j] < 0:
            j += 1
        if 0 < i and j < n and j - i <= 2 and midi[i - 1] == midi[j]:
            midi[i:j] = midi[i - 1]
        i = j

    onsets = _onset_frames(env, params.onset_delta)
    is_onset = np.zeros(n + 1, dtype=bool)
    is_onset[onsets[onsets < n]] = True

    # 区切り: 無音 / 音程の変化 / 弾き直し
    notes: list[Note] = []
    min_frames = max(1, int(round(params.min_note_ms / 1000 / hop_sec)))
    start: int | None = None
    prev_end = 0
    for i in range(n + 1):
        cur = midi[i] if i < n else -1
        boundary = (cur < 0 or start is None or cur != midi[start]
                    or (is_onset[i] and i - start >= 3))
        if not boundary:
            continue
        if start is not None and i - start >= min_frames:
            pitch = int(np.bincount(midi[start:i]).argmax())
            pitch = _fix_octave(pitch, cqt[:, start:i].mean(axis=1))
            # 発音時刻は少し前のオンセットに合わせる（pYIN は窓が長いので遅れて反応する）
            s = start
            near = onsets[(onsets <= start) & (onsets >= max(prev_end, start - 8))]
            if len(near):
                s = int(near[-1])
            level = float(rms[start:i].max())
            notes.append(Note(pitch=pitch, start=s * hop_sec, duration=(i - s) * hop_sec,
                              velocity=int(np.clip(127 * level / (rms.max() + 1e-9) * 1.5, 1, 127))))
            prev_end = i
        start = i if cur >= 0 else None

    if pitch_range:
        notes = [nt for nt in notes if pitch_range[0] <= nt.pitch <= pitch_range[1]]
    return notes


class MonoBassTranscriber:
    """ベースパート用。Transcriber ポートの実装。"""

    name = "mono_bass"

    def __init__(self, params: dict[Sensitivity, BassParams] | None = None) -> None:
        self.params = params or SENSITIVITY_PARAMS

    def transcribe(self, audio: Path, pitch_range: tuple[int, int] | None = None,
                   sensitivity: Sensitivity = Sensitivity.NORMAL) -> list[Note]:
        return notes_from_features(bass_features(audio), pitch_range, self.params[sensitivity])
