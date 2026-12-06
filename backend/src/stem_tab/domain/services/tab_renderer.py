"""Tablature を ASCII のタブ譜に変換する（テキストでのダウンロード用）。

拍の時刻から作った目盛り（BeatGrid）に合わせて 16 分音符を 1 マスで並べ、
小節線は検出した 1 拍目に引く。解析結果があれば、上にコード、下に歌詞を添える。
"""

from __future__ import annotations

import unicodedata

from stem_tab.domain.analysis import AnalysisResult
from stem_tab.domain.services.beat_grid import BeatGrid
from stem_tab.domain.tablature import Tablature


def string_labels(tab: Tablature) -> list[str]:
    names = tab.tuning.string_names()
    # 慣習で 1 弦と最低音弦が同じ音名なら 1 弦を小文字にする（e|...E|）
    if len(names) > 1 and names[0] == names[-1]:
        names[0] = names[0].lower()
    width = max(len(n) for n in names)
    return [n.ljust(width) for n in names]


def _width(text: str) -> int:
    """等幅フォントでの表示幅（全角は 2）。"""
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)


def _gap(row: str, col: int) -> str:
    """row の後ろに、表示位置 col まで空白を足す。届いていれば（前の文字がはみ出していれば）1 文字あける。"""
    w = _width(row)
    if w < col:
        return " " * (col - w)
    return " " if row.strip() else ""


def song_duration(tab: Tablature, analysis: AnalysisResult | None) -> float:
    ends = [tab.duration]
    if analysis:
        ends += [analysis.duration or 0.0]
        ends += [c.end for c in analysis.chords[-1:]] + [w.end for w in analysis.lyrics[-1:]]
    return max(ends)


def chord_cells(grid: BeatGrid, analysis: AnalysisResult | None) -> dict[int, str]:
    """コードが変わるマス → コード名。"""
    out: dict[int, str] = {}
    last = None
    for c in analysis.chords if analysis else ():
        if c.label != last:
            out[grid.nearest_cell(c.start)] = c.label
        last = c.label
    return out


def lyric_cells(grid: BeatGrid, analysis: AnalysisResult | None) -> dict[int, str]:
    """歌い始めのマス → 歌詞（同じマスに入る語はつなげる）。"""
    out: dict[int, str] = {}
    for w in analysis.lyrics if analysis else ():
        cell = grid.nearest_cell(w.start)
        out[cell] = out.get(cell, "") + w.text
    return out


def render_ascii(tab: Tablature, analysis: AnalysisResult | None = None, bars_per_line: int = 4) -> str:
    grid = BeatGrid.build(analysis, song_duration(tab, analysis), tab.tempo_bpm)
    n_strings = len(tab.tuning.strings)
    labels = string_labels(tab)
    indent = " " * (len(labels[0]) + 1)

    cells: dict[int, dict[int, int]] = {}
    for note in tab.notes:
        cells.setdefault(grid.nearest_cell(note.start), {}).setdefault(note.string - 1, note.fret)
    chords = chord_cells(grid, analysis)
    lyrics = lyric_cells(grid, analysis)

    bars = grid.bars()
    # 最後の音・コード・歌詞より後ろの空の小節は出さない
    last = max([*cells, *chords, *lyrics, 0])
    bars = [b for b in bars if b[0] <= last] or bars[:1]

    systems: list[str] = []
    for first in range(0, len(bars), bars_per_line):
        rows = [f"{label}|" for label in labels]
        chord_row, lyric_row = indent, indent
        for a, b in bars[first:first + bars_per_line]:
            for cell in range(a, b):
                frets = cells.get(cell, {})
                width = max((len(str(f)) for f in frets.values()), default=1) + 1
                col = len(rows[0])
                for s in range(n_strings):
                    text = str(frets[s]) if s in frets else ""
                    rows[s] += text.ljust(width, "-")
                # 前の文字が長くてはみ出しているときは 1 文字あけて続ける
                if cell in chords:
                    chord_row += _gap(chord_row, col) + chords[cell]
                if cell in lyrics:
                    lyric_row += _gap(lyric_row, col) + lyrics[cell]
            rows = [r + "|" for r in rows]
        block = ([chord_row.rstrip()] if chords else []) + rows + ([lyric_row.rstrip()] if lyrics else [])
        systems.append("\n".join(block))
    return "\n\n".join(systems) + "\n"
