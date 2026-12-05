"""Tablature を ASCII のタブ譜に変換する。

テンポが分かれば 16 分音符を 1 マス・1 小節 16 マス（4/4 拍子）で並べる。
分からなければ 0.125 秒を 1 マスとして並べる。
"""

from __future__ import annotations

from stem_tab.domain.tablature import Tablature


def grid_step(tempo_bpm: float | None) -> float:
    return 60.0 / tempo_bpm / 4 if tempo_bpm else 0.125


def string_labels(tab: Tablature) -> list[str]:
    names = tab.tuning.string_names()
    # 慣習で 1 弦と最低音弦が同じ音名なら 1 弦を小文字にする（e|...E|）
    if len(names) > 1 and names[0] == names[-1]:
        names[0] = names[0].lower()
    width = max(len(n) for n in names)
    return [n.ljust(width) for n in names]


def render_ascii(tab: Tablature, cells_per_bar: int = 16, bars_per_line: int = 4) -> str:
    n_strings = len(tab.tuning.strings)
    step = grid_step(tab.tempo_bpm)
    labels = string_labels(tab)

    # マス番号 → {弦インデックス: フレット}
    cells: dict[int, dict[int, int]] = {}
    for note in tab.notes:
        cell = round(note.start / step)
        cells.setdefault(cell, {}).setdefault(note.string - 1, note.fret)

    total_cells = (max(cells) + 1) if cells else cells_per_bar
    n_bars = -(-total_cells // cells_per_bar)

    systems: list[str] = []
    for first_bar in range(0, n_bars, bars_per_line):
        rows = [f"{label}|" for label in labels]
        for bar in range(first_bar, min(first_bar + bars_per_line, n_bars)):
            for cell in range(bar * cells_per_bar, (bar + 1) * cells_per_bar):
                frets = cells.get(cell, {})
                width = max((len(str(f)) for f in frets.values()), default=1)
                for s in range(n_strings):
                    text = str(frets[s]) if s in frets else ""
                    rows[s] += text.ljust(width, "-") + "-"
            rows = [r + "|" for r in rows]
        systems.append("\n".join(rows))
    return "\n\n".join(systems) + "\n"
