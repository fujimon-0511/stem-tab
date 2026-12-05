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

/** 1 マス = 16 分音符（テンポ不明なら 0.125 秒）。 */
export function gridStep(tempoBpm: number | null): number {
  return tempoBpm ? 60 / tempoBpm / 4 : 0.125
}

export interface TabCell {
  index: number
  time: number
  /** 弦インデックス（0 = 1 弦）→ フレット */
  frets: Map<number, number>
}

export interface TabBar {
  index: number
  cells: TabCell[]
}

export interface TabLayoutOptions {
  cellsPerBar?: number
  barsPerLine?: number
}

/** タブ譜を「行 → 小節 → マス」に並べる。描画方法（DOM / SVG / Canvas）には依存しない。 */
export function layoutTab(tab: Tablature, opts: TabLayoutOptions = {}): TabBar[][] {
  const cellsPerBar = opts.cellsPerBar ?? 16
  const barsPerLine = opts.barsPerLine ?? 4
  const step = gridStep(tab.tempoBpm)

  const byCell = new Map<number, Map<number, number>>()
  for (const n of tab.notes) {
    const cell = Math.round(n.start / step)
    const frets = byCell.get(cell) ?? new Map<number, number>()
    if (!frets.has(n.string - 1)) frets.set(n.string - 1, n.fret)
    byCell.set(cell, frets)
  }

  const lastCell = byCell.size ? Math.max(...byCell.keys()) : 0
  const barCount = Math.max(1, Math.ceil((lastCell + 1) / cellsPerBar))
  const bars: TabBar[] = Array.from({ length: barCount }, (_, b) => ({
    index: b,
    cells: Array.from({ length: cellsPerBar }, (_, c) => {
      const index = b * cellsPerBar + c
      return { index, time: index * step, frets: byCell.get(index) ?? new Map() }
    }),
  }))

  const lines: TabBar[][] = []
  for (let i = 0; i < bars.length; i += barsPerLine) lines.push(bars.slice(i, i + barsPerLine))
  return lines
}

/** 再生位置（秒）がどのマスに当たるか。 */
export function cellAt(time: number, tempoBpm: number | null): number {
  return Math.floor(time / gridStep(tempoBpm))
}
