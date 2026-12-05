from __future__ import annotations

from pathlib import Path

from stem_tab.domain.analysis import AnalysisResult
from stem_tab.domain.music import NOTE_NAMES


class NullAnalyzer:
    """解析しない。テンポ不明として扱う。"""

    name = "none"

    def analyze(self, audio: Path) -> AnalysisResult:
        return AnalysisResult()


# Krumhansl-Schmuckler のキープロファイル
_MAJOR = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
_MINOR = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]


class LibrosaAnalyzer:
    """librosa でテンポ（ビート追跡）とキー（クロマ特徴）を推定する。"""

    name = "librosa"

    def analyze(self, audio: Path) -> AnalysisResult:
        import librosa
        import numpy as np

        y, sr = librosa.load(str(audio), sr=22050, mono=True)
        tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
        chroma = librosa.feature.chroma_cqt(y=y, sr=sr).mean(axis=1)

        best_score, best_key = -2.0, None
        for tonic in range(12):
            for profile, mode in ((_MAJOR, "major"), (_MINOR, "minor")):
                score = float(np.corrcoef(chroma, np.roll(profile, tonic))[0, 1])
                if score > best_score:
                    best_score, best_key = score, f"{NOTE_NAMES[tonic]} {mode}"
        return AnalysisResult(tempo_bpm=round(float(np.atleast_1d(tempo)[0]), 1), key=best_key)
