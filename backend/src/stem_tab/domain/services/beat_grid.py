"""拍の時刻からタブ譜の目盛り（16 分音符のマス）を作る。

以前は「テンポから計算した一定間隔のマスを 0 秒から並べる」方式だったため、
推定テンポのわずかな誤差が曲の後半で大きなずれになり、小節線も 1 拍目と合っていなかった。
ここでは実際に検出した拍の時刻を使い、拍と拍の間を 4 等分してマスにする。
テンポが揺れてもマスは音楽に追従し、小節は検出した 1 拍目から始まる。
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass

from stem_tab.domain.analysis import AnalysisResult

SUBDIVISION = 4  # 1 拍を 4 マス（16 分音符）に分ける
FALLBACK_IBI = 0.5  # 拍が分からないときの 1 拍の秒数（4 マス × 0.125 秒）


@dataclass(frozen=True)
class BeatGrid:
    """beats: 拍の時刻。beats[0] は 0 秒以前で、最後の拍は曲の終わり以降。

    bar_starts: 小節頭になる拍の番号（先頭は必ず 0）。最後の小節は beats の最後で終わる。
    """

    beats: tuple[float, ...]
    bar_starts: tuple[int, ...]
    subdivision: int = SUBDIVISION

    @classmethod
    def build(cls, analysis: AnalysisResult | None, duration: float,
              tempo_bpm: float | None = None) -> BeatGrid:
        """拍が分からなければ、テンポ（なければ 1 拍 0.5 秒）で一定間隔の目盛りを作る。"""
        per_bar = analysis.beats_per_bar if analysis else 4
        if analysis is None or len(analysis.beats) < 2:
            tempo = (analysis.tempo_bpm if analysis else None) or tempo_bpm
            ibi = 60.0 / tempo if tempo else FALLBACK_IBI
            n_bars = max(1, int(duration / (ibi * per_bar)) + 1)
            beats = tuple(i * ibi for i in range(n_bars * per_bar + 1))
            return cls(beats, tuple(range(0, n_bars * per_bar, per_bar)))
        downbeats = list(analysis.downbeats) or [0]
        return cls._extend(list(analysis.beats), downbeats, per_bar, duration)

    @classmethod
    def _extend(cls, beats: list[float], downbeats: list[int], per_bar: int,
                duration: float) -> BeatGrid:
        first_ibi = beats[1] - beats[0]
        last_ibi = beats[-1] - beats[-2]
        # 最初の小節頭より前は、1 小節 per_bar 拍で 0 秒まで延ばす
        d0 = downbeats[0]
        lead = -d0 % per_bar  # 最初の小節頭の前が per_bar の倍数になるよう足す拍数
        beats = [beats[0] - first_ibi * k for k in range(lead, 0, -1)] + beats
        shift = lead
        while beats[0] > 0:
            beats = [beats[0] - first_ibi * k for k in range(per_bar, 0, -1)] + beats
            shift += per_bar
        starts = list(range(0, d0 + shift, per_bar)) + [d + shift for d in downbeats]
        # 最後の小節頭より後ろは per_bar 拍ずつ区切り、曲の終わりまで延ばす
        last = starts[-1]
        while True:
            while len(beats) - 1 < last + per_bar:
                beats.append(beats[-1] + last_ibi)
            if beats[last + per_bar] >= duration:
                break
            last += per_bar
            starts.append(last)
        del beats[last + per_bar + 1:]
        return cls(tuple(beats), tuple(starts))

    # --- 小節・マス ------------------------------------------------------------

    @property
    def n_beats(self) -> int:
        """拍の区間の数（最後の拍は終端なので数えない）。"""
        return len(self.beats) - 1

    @property
    def n_cells(self) -> int:
        return self.n_beats * self.subdivision

    def bars(self) -> list[tuple[int, int]]:
        """各小節の (最初のマス, 終わりのマス（含まない）)。"""
        ends = list(self.bar_starts[1:]) + [self.n_beats]
        return [(a * self.subdivision, b * self.subdivision) for a, b in zip(self.bar_starts, ends)]

    def cell_time(self, cell: int) -> float:
        cell = min(max(cell, 0), self.n_cells)
        beat, sub = divmod(cell, self.subdivision)
        if beat >= self.n_beats:
            return self.beats[-1]
        a, b = self.beats[beat], self.beats[beat + 1]
        return a + (b - a) * sub / self.subdivision

    def nearest_cell(self, t: float) -> int:
        """時刻 t に一番近いマス。"""
        i = bisect.bisect_right(self.beats, t) - 1
        i = min(max(i, 0), self.n_beats - 1)
        a, b = self.beats[i], self.beats[i + 1]
        cell = i * self.subdivision + round((t - a) / (b - a) * self.subdivision)
        return min(max(cell, 0), self.n_cells - 1)
