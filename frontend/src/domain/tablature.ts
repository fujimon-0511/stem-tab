import type { Tuning } from './music'

export interface TabNote {
  /** 1 始まり。1 弦 = 最も高い弦 */
  string: number
  fret: number
  start: number
  duration: number
  pitch: number
}

export interface Tablature {
  tuning: Tuning
  tempoBpm: number | null
  notes: TabNote[]
  unplayableCount: number
}

/**
 * タブ譜の目盛り。実際に検出した拍の時刻を使い、拍と拍の間を subdivision 等分して 1 マスにする。
 * テンポが揺れてもマスが音楽に追従し、小節は検出した 1 拍目から始まる。
 */
export interface BeatGrid {
  /** 拍の時刻（秒）。beats[0] は 0 秒以前の小節頭、最後は曲の終わり以降 */
  beats: number[]
  /** 小節頭になる拍の番号（先頭は 0） */
  barStarts: number[]
  subdivision: number
}

export interface ChordSpan {
  start: number
  end: number
  label: string
}

export interface LyricWord {
  start: number
  end: number
  text: string
}

/** 拍が分からないときの目盛り（テンポがあればその間隔、なければ 1 拍 0.5 秒）。4/4 拍子。 */
export function regularGrid(tempoBpm: number | null, duration: number, beatsPerBar = 4): BeatGrid {
  const ibi = tempoBpm ? 60 / tempoBpm : 0.5
  const bars = Math.max(1, Math.floor(duration / (ibi * beatsPerBar)) + 1)
  return {
    beats: Array.from({ length: bars * beatsPerBar + 1 }, (_, i) => i * ibi),
    barStarts: Array.from({ length: bars }, (_, i) => i * beatsPerBar),
    subdivision: 4,
  }
}

export function cellCount(grid: BeatGrid): number {
  return (grid.beats.length - 1) * grid.subdivision
}

/** マスの始まりの時刻。 */
export function cellTime(grid: BeatGrid, cell: number): number {
  const c = Math.min(Math.max(cell, 0), cellCount(grid))
  const beat = Math.floor(c / grid.subdivision)
  if (beat >= grid.beats.length - 1) return grid.beats[grid.beats.length - 1]
  const a = grid.beats[beat]
  const b = grid.beats[beat + 1]
  return a + ((b - a) * (c % grid.subdivision)) / grid.subdivision
}

/** 時刻 t に一番近いマス。音もハイライトも同じ規則でマスに置くので、表示と音が一致する。 */
export function nearestCell(grid: BeatGrid, t: number): number {
  const { beats, subdivision } = grid
  let lo = 0
  let hi = beats.length - 2
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1
    if (beats[mid] <= t) lo = mid
    else hi = mid - 1
  }
  const a = beats[lo]
  const b = beats[lo + 1]
  const cell = lo * subdivision + Math.round(((t - a) / (b - a)) * subdivision)
  return Math.min(Math.max(cell, 0), cellCount(grid) - 1)
}

export interface SheetCell {
  index: number
  time: number
  /** 弦インデックス（0 = 1 弦）→ フレット */
  frets: Map<number, number>
  /** 前のマスから音が伸びている弦 */
  sustain: Set<number>
  chord?: string
  lyric?: string
  /** 拍の頭のマスか（小節頭を除く） */
  beatStart: boolean
}

export interface SheetBar {
  /** 小節番号（1 始まり） */
  number: number
  cells: SheetCell[]
}

export interface SheetLine {
  index: number
  bars: SheetBar[]
  firstCell: number
  lastCell: number
}

export interface SheetLayoutOptions {
  barsPerLine?: number
  /** 歌詞が重ならないようにするための、1 マスの幅と文字の大きさ（px） */
  cellPx?: number
  lyricFontPx?: number
}

/** 表示幅（全角 1、半角 0.55、文字の大きさに対する比） */
function textWidth(text: string): number {
  let w = 0
  for (const ch of text) w += WIDE.test(ch) ? 1 : 0.55
  return w
}

// 全角（CJK 記号・かな・漢字・全角英数）。リンターが全角空白を嫌うのでエスケープで書く
const WIDE = new RegExp('[\\u3000-\\u9fff\\uff00-\\uffef]')

/**
 * タブ譜を「行 → 小節 → マス」に並べ、コード名と歌詞を同じマスに割り当てる。
 * 描画方法（DOM / SVG / Canvas）には依存しない。
 */
export function layoutSheet(
  tab: Tablature,
  grid: BeatGrid,
  chords: ChordSpan[] = [],
  lyrics: LyricWord[] = [],
  opts: SheetLayoutOptions = {},
): SheetLine[] {
  const barsPerLine = opts.barsPerLine ?? 4
  const cellPx = opts.cellPx ?? 16
  const fontPx = opts.lyricFontPx ?? 12
  const total = cellCount(grid)

  const frets = new Map<number, Map<number, number>>()
  const sustain = new Map<number, Set<number>>()
  for (const n of tab.notes) {
    const cell = nearestCell(grid, n.start)
    const s = n.string - 1
    const at = frets.get(cell) ?? new Map<number, number>()
    if (!at.has(s)) at.set(s, n.fret)
    frets.set(cell, at)
    const end = nearestCell(grid, n.start + n.duration)
    for (let c = cell + 1; c < end; c++) {
      const set = sustain.get(c) ?? new Set<number>()
      set.add(s)
      sustain.set(c, set)
    }
  }

  const chordAt = new Map<number, string>()
  let last: string | null = null
  for (const c of chords) {
    if (c.label !== last) chordAt.set(nearestCell(grid, c.start), c.label)
    last = c.label
  }

  // 歌詞: 前の語の文字が次の語のマスまで届くなら、前の語につなげる（文字が重ならないように）
  const lyricAt = new Map<number, string>()
  let prevCell = -1
  let prevEnd = -1
  for (const w of lyrics) {
    const cell = nearestCell(grid, w.start)
    if (prevCell >= 0 && cell < prevEnd) {
      const text = lyricAt.get(prevCell)! + w.text
      lyricAt.set(prevCell, text)
      prevEnd = prevCell + Math.ceil((textWidth(text) * fontPx) / cellPx)
    } else {
      lyricAt.set(cell, (lyricAt.get(cell) ?? '') + w.text)
      prevCell = cell
      prevEnd = cell + Math.ceil((textWidth(w.text) * fontPx) / cellPx)
    }
  }

  // 最後の音・コード・歌詞より後ろの空の小節は出さない
  const lastContent = Math.max(0, ...frets.keys(), ...chordAt.keys(), ...lyricAt.keys())
  const barEnds = [...grid.barStarts.slice(1), grid.beats.length - 1]
  const bars: SheetBar[] = []
  grid.barStarts.forEach((startBeat, b) => {
    const from = startBeat * grid.subdivision
    const to = Math.min(barEnds[b] * grid.subdivision, total)
    if (from > lastContent && bars.length > 0) return
    const cells: SheetCell[] = []
    for (let c = from; c < to; c++) {
      cells.push({
        index: c,
        time: cellTime(grid, c),
        frets: frets.get(c) ?? new Map(),
        sustain: sustain.get(c) ?? new Set(),
        chord: chordAt.get(c),
        lyric: lyricAt.get(c),
        beatStart: c !== from && c % grid.subdivision === 0,
      })
    }
    bars.push({ number: b + 1, cells })
  })

  const lines: SheetLine[] = []
  for (let i = 0; i < bars.length; i += barsPerLine) {
    const lineBars = bars.slice(i, i + barsPerLine)
    const cells = lineBars.flatMap((b) => b.cells)
    lines.push({
      index: lines.length,
      bars: lineBars,
      firstCell: cells[0]?.index ?? 0,
      lastCell: cells[cells.length - 1]?.index ?? 0,
    })
  }
  return lines
}
