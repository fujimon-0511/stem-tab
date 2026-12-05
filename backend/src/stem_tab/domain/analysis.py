from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AnalysisResult:
    """楽曲全体の解析結果。推定できなかった項目は None。"""

    tempo_bpm: float | None = None
    key: str | None = None  # 例: "A minor"
