"""楽曲全体の解析（テンポ・拍・小節頭・キー・コード進行）。"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import numpy as np

from stem_tab.domain.analysis import AnalysisResult, ChordSpan
from stem_tab.domain.job import StemType
from stem_tab.domain.music import key_name, key_prefers_flats, pitch_class_name


class NullAnalyzer:
    """解析しない。テンポ不明として扱う。"""

    name = "none"

    def analyze(self, audio: Path, stems: Mapping[StemType, Path] | None = None) -> AnalysisResult:
        return AnalysisResult()


# Krumhansl-Schmuckler のキープロファイル
_MAJOR = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
_MINOR = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]

SR = 22050
HOP = 512
PER_BAR = 4  # 4/4 拍子を前提にする（途中の変則的な小節は小節頭の推定で吸収する）

# コードの種類: (表記の接尾辞, 構成音の半音数)
QUALITIES: tuple[tuple[str, tuple[int, ...]], ...] = (
    ("", (0, 4, 7)),
    ("m", (0, 3, 7)),
)
# コードを推定するのに使うパート（歌は経過音が多く、ドラムは音程がないので除く）
_HARMONY_STEMS = (StemType.GUITAR, StemType.PIANO, StemType.OTHER)


def _load(path: Path) -> np.ndarray:
    import librosa

    y, _ = librosa.load(str(path), sr=SR, mono=True)
    return y


def beat_sync(feature: np.ndarray, beat_frames: np.ndarray, agg=np.median) -> np.ndarray:
    """フレームごとの特徴を拍ごとにまとめる（列 i = 拍 i 〜 拍 i+1 の間）。"""
    n = feature.shape[-1]
    bounds = list(np.clip(beat_frames, 0, n - 1)) + [n]
    cols = [agg(feature[..., a:b], axis=-1) if b > a else feature[..., a]
            for a, b in zip(bounds[:-1], bounds[1:])]
    return np.stack(cols, axis=-1)


def chord_templates() -> np.ndarray:
    """(コード数, 12) の行列。行の順は 根音 × QUALITIES。"""
    rows = []
    for root in range(12):
        for _, intervals in QUALITIES:
            t = np.zeros(12)
            for iv in intervals:
                t[(root + iv) % 12] = 1.0
            rows.append(t / np.linalg.norm(t))
    return np.array(rows)


def chord_label(index: int, flats: bool) -> str:
    root, q = divmod(index, len(QUALITIES))
    return pitch_class_name(root, flats) + QUALITIES[q][0]


def diatonic_bonus(key: str | None, bonus: float = 0.06) -> np.ndarray:
    """キーに合うコード（ダイアトニックコード）に少し点を足す。

    歪んだギターのパワーコード（3 度の音がない）は長調・短調の区別がつかないため、
    キーに合う方（F メジャーなら D ではなく Dm）を選べるようにする。
    """
    out = np.zeros(12 * len(QUALITIES))
    if not key:
        return out
    tonic_name, _, mode = key.partition(" ")
    tonic = next((i for i in range(12) if tonic_name in (pitch_class_name(i), pitch_class_name(i, True))), None)
    if tonic is None:
        return out
    # (根音の度数, 長調=0 / 短調=1)
    major_key = [(0, 0), (2, 1), (4, 1), (5, 0), (7, 0), (9, 1)]
    minor_key = [(0, 1), (3, 0), (5, 1), (7, 1), (7, 0), (8, 0), (10, 0)]
    for degree, q in (minor_key if mode == "minor" else major_key):
        out[((tonic + degree) % 12) * len(QUALITIES) + q] = bonus
    return out


def estimate_chords(chroma: np.ndarray, bass_chroma: np.ndarray | None, bar_pos: np.ndarray | None,
                    key: str | None = None, change_penalty: float = 0.35) -> np.ndarray:
    """拍ごとのコード番号を返す。

    拍ごとに「12 音の強さ（クロマ）とコードの構成音の近さ」を求め、
    コードがむやみに変わらないよう、変わるたびにペナルティを付けて動的計画法で最適な並びを選ぶ。
    bar_pos（拍の小節内の位置）が分かれば、小節頭と小節の真ん中ではペナルティを小さくする。
    """
    templates = chord_templates()
    n_beats = chroma.shape[1]
    c = chroma / (np.linalg.norm(chroma, axis=0, keepdims=True) + 1e-9)
    score = templates @ c + diatonic_bonus(key)[:, None]
    if bass_chroma is not None:
        b = bass_chroma / (bass_chroma.max(axis=0, keepdims=True) + 1e-9)
        roots = np.arange(len(templates)) // len(QUALITIES)
        score = score + 0.25 * b[roots]  # ベースが根音を弾いているコードを少し優先

    n_states = len(templates)
    total = score[:, 0].copy()
    back = np.zeros((n_beats, n_states), dtype=int)
    for t in range(1, n_beats):
        pen = change_penalty
        if bar_pos is not None:
            pen *= 0.4 if bar_pos[t] == 0 else 0.7 if bar_pos[t] == PER_BAR // 2 else 1.3
        best = int(total.argmax())
        switch = total[best] - pen
        back[t] = np.where(total >= switch, np.arange(n_states), best)
        total = np.maximum(total, switch) + score[:, t]
    path = [int(total.argmax())]
    for t in range(n_beats - 1, 0, -1):
        path.append(int(back[t, path[-1]]))
    return np.array(path[::-1])


def estimate_downbeats(strength: np.ndarray, per_bar: int = PER_BAR, reset_penalty: float = 6.0) -> list[int]:
    """小節頭（1 拍目）になる拍の番号を返す。

    strength: 拍ごとの「小節頭らしさ」（コードの変わり目・ベースやバスドラムの強さ）。
    拍の位置（1〜per_bar 拍目）を状態とする隠れマルコフモデルで、ふつうは 1 拍ずつ進み、
    まれに（ペナルティ付きで）小節の途中から 1 拍目に戻れるようにしている。
    曲の途中に 2 拍だけの小節があったり、拍の検出が 1 つ抜けたりしても、そこから合わせ直せる。
    """
    n = len(strength)
    if n == 0:
        return []
    z = (strength - strength.mean()) / (strength.std() + 1e-9)
    weight = np.zeros(per_bar)
    weight[0] = 1.0
    if per_bar % 2 == 0:
        weight[per_bar // 2] = 0.35  # 小節の真ん中も少し区切りになりやすい
    emit = weight[:, None] * z[None, :]  # (位置, 拍)

    score = emit[:, 0].copy()
    back = np.zeros((n, per_bar), dtype=int)
    for t in range(1, n):
        new = np.empty(per_bar)
        for pos in range(per_bar):
            prev = (pos - 1) % per_bar
            best_prev, best = prev, score[prev]
            if pos == 0:  # 小節を途中で切り上げて 1 拍目に戻る
                k = int(score.argmax())
                if score[k] - reset_penalty > best:
                    best_prev, best = k, score[k] - reset_penalty
            new[pos] = best + emit[pos, t]
            back[t, pos] = best_prev
        score = new
    pos = int(score.argmax())
    path = [pos]
    for t in range(n - 1, 0, -1):
        pos = int(back[t, pos])
        path.append(pos)
    path.reverse()
    return [t for t, p in enumerate(path) if p == 0]


def _zscore(x: np.ndarray) -> np.ndarray:
    return (x - x.mean()) / (x.std() + 1e-9)


def _at_beats(env: np.ndarray, beat_frames: np.ndarray, width: int = 2) -> np.ndarray:
    return np.array([env[max(0, f - width):f + width + 1].max() if f < len(env) else 0.0
                     for f in beat_frames])


def _estimate_key(chroma_mean: np.ndarray) -> str | None:
    best_score, best_key = -2.0, None
    for tonic in range(12):
        for profile, major in ((_MAJOR, True), (_MINOR, False)):
            score = float(np.corrcoef(chroma_mean, np.roll(profile, tonic))[0, 1])
            if score > best_score:
                best_score, best_key = score, key_name(tonic, major)
    return best_key


class LibrosaAnalyzer:
    """librosa でテンポ・拍・小節頭・キー・コード進行を推定する。

    パート分離の結果があれば、コードはギター・ピアノ・その他から、
    根音の手がかりはベースから、小節頭の手がかりはベースとバスドラムから取る。
    """

    name = "librosa"

    def analyze(self, audio: Path, stems: Mapping[StemType, Path] | None = None) -> AnalysisResult:
        import librosa

        stems = stems or {}
        y = _load(audio)
        _, beat_frames = librosa.beat.beat_track(y=y, sr=SR, hop_length=HOP)
        beat_frames = np.asarray(beat_frames, dtype=int)
        beats = librosa.frames_to_time(beat_frames, sr=SR, hop_length=HOP)

        harmony = [_load(stems[s]) for s in _HARMONY_STEMS if s in stems]
        h = np.sum(harmony, axis=0) if harmony else y
        chroma = librosa.feature.chroma_cqt(y=h, sr=SR, hop_length=HOP)
        key = _estimate_key(chroma.mean(axis=1))
        if len(beats) < 8:
            tempo = librosa.feature.tempo(y=y, sr=SR, hop_length=HOP)
            return AnalysisResult(tempo_bpm=round(float(np.atleast_1d(tempo)[0]), 1), key=key,
                                  duration=len(y) / SR)
        tempo_bpm = 60.0 / float(np.median(np.diff(beats)))

        bass_chroma = None
        cues: list[np.ndarray] = []
        if StemType.BASS in stems:
            yb = _load(stems[StemType.BASS])
            bc = librosa.feature.chroma_cqt(y=yb, sr=SR, hop_length=HOP, fmin=librosa.note_to_hz("A0"),
                                            n_octaves=4)
            bass_chroma = beat_sync(bc, beat_frames)
            cues.append(_zscore(_at_beats(librosa.onset.onset_strength(y=yb, sr=SR, hop_length=HOP),
                                          beat_frames)))
        if StemType.DRUMS in stems:
            yd = _load(stems[StemType.DRUMS])
            mel = librosa.feature.melspectrogram(y=yd, sr=SR, hop_length=HOP, n_mels=32, fmax=150)
            kick = librosa.onset.onset_strength(S=librosa.power_to_db(mel), sr=SR, hop_length=HOP)
            cues.append(0.5 * _zscore(_at_beats(kick, beat_frames)))

        sync = beat_sync(chroma, beat_frames)
        # 1 回目: 小節を気にせずコードを推定し、コードの変わり目を小節頭の手がかりにする
        first = estimate_chords(sync, bass_chroma, None, key)
        changed = np.r_[0.0, (first[1:] != first[:-1]).astype(float)]
        cues.append(2.0 * _zscore(changed))
        downbeats = estimate_downbeats(np.sum(cues, axis=0))

        # 2 回目: 小節の区切りに合わせてコードを推定し直す
        bar_pos = np.zeros(len(beats), dtype=int)
        for a, b in zip(downbeats, list(downbeats[1:]) + [len(beats)]):
            bar_pos[a:b] = np.arange(b - a)
        if downbeats:
            bar_pos[:downbeats[0]] = (np.arange(downbeats[0]) - downbeats[0]) % PER_BAR
        idx = estimate_chords(sync, bass_chroma, bar_pos, key)

        rms = librosa.feature.rms(y=h, hop_length=HOP)[0]
        energy = beat_sync(rms[None, :], beat_frames, np.mean)[0]
        quiet = energy < np.percentile(energy, 95) * 0.05

        flats = key_prefers_flats(key)
        ends = list(beats[1:]) + [beats[-1] + (beats[-1] - beats[-2])]
        chords: list[ChordSpan] = []
        for t, ci in enumerate(idx):
            if quiet[t]:
                continue
            label = chord_label(int(ci), flats)
            if chords and chords[-1].label == label and abs(chords[-1].end - beats[t]) < 1e-6:
                chords[-1] = ChordSpan(chords[-1].start, float(ends[t]), label)
            else:
                chords.append(ChordSpan(float(beats[t]), float(ends[t]), label))

        return AnalysisResult(tempo_bpm=round(tempo_bpm, 1), key=key, duration=len(y) / SR,
                              beats=tuple(float(b) for b in beats), beats_per_bar=PER_BAR,
                              downbeats=tuple(int(d) for d in downbeats), chords=tuple(chords))
