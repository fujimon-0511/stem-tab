"""採譜結果のノート列を整える（モデルに依存しない後処理）。

自動採譜でよく出る誤りを、音楽的なルールで取り除く。
- 1 つの音が途中で途切れて 2 つに分かれる → つなげる
- 鳴っている音の倍音（1 オクターブ上など）を別の音として拾う → 弱い方を捨てる
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from stem_tab.domain.music import Note

# 倍音として誤検出されやすい音程（半音数）: 1 オクターブ、1 オクターブ + 5 度、2 オクターブ
HARMONIC_INTERVALS = (12, 19, 24)


@dataclass(frozen=True)
class NoteCleanup:
    # 同じ音の切れ目がこの秒数以下ならつなげる（0 で無効）。
    # Basic Pitch は弾き直しを隙間なしの 2 音として出すため、つなげると弾き直しが消える
    # （GuitarSet で再現率 0.87 → 0.60）。既定では無効
    merge_gap: float = 0.0
    ghost_window: float = 0.05  # 倍音とみなす発音タイミングのずれ
    ghost_ratio: float = 0.8  # 倍音側の強さがこの割合未満なら捨てる（0 で無効）

    def apply(self, notes: list[Note]) -> list[Note]:
        result = sorted(notes, key=lambda n: (n.start, n.pitch))
        if self.merge_gap > 0:
            result = self._merge_fragments(result)
        if self.ghost_ratio > 0:
            result = self._drop_harmonic_ghosts(result)
        return result

    def _merge_fragments(self, notes: list[Note]) -> list[Note]:
        last_by_pitch: dict[int, int] = {}
        out: list[Note] = []
        for note in notes:
            i = last_by_pitch.get(note.pitch)
            if i is not None and 0 <= note.start - out[i].end <= self.merge_gap:
                prev = out[i]
                out[i] = replace(prev, duration=note.end - prev.start,
                                 velocity=max(prev.velocity, note.velocity))
                continue
            last_by_pitch[note.pitch] = len(out)
            out.append(note)
        return sorted(out, key=lambda n: (n.start, n.pitch))

    def _drop_harmonic_ghosts(self, notes: list[Note]) -> list[Note]:
        drop: set[int] = set()
        for i, low in enumerate(notes):
            for j in range(i + 1, len(notes)):
                high = notes[j]
                if high.start - low.start > self.ghost_window:
                    break
                if (high.pitch - low.pitch in HARMONIC_INTERVALS
                        and high.velocity < low.velocity * self.ghost_ratio):
                    drop.add(j)
        return [n for k, n in enumerate(notes) if k not in drop]
