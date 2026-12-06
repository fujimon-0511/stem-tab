import { describe, expect, it } from 'vitest'
import { cellTime, layoutSheet, nearestCell, regularGrid, type BeatGrid, type Tablature } from './tablature'
import { stringLabels } from './music'
import { progressOf } from './job'

const tuning = { name: 'standard', strings: [64, 59, 55, 50, 45, 40], maxFret: 22 }
const tab = (notes: Tablature['notes']): Tablature => ({ tuning, tempoBpm: 120, notes, unplayableCount: 0 })

describe('layoutSheet', () => {
  it('places notes on a 16th-note grid', () => {
    const t = tab([
      { string: 6, fret: 0, start: 0, duration: 0.1, pitch: 40 },
      { string: 5, fret: 2, start: 0.125, duration: 0.1, pitch: 47 },
      { string: 1, fret: 3, start: 2.0, duration: 0.1, pitch: 67 }, // 2 小節目の頭
    ])
    const lines = layoutSheet(t, regularGrid(120, 2.5))
    expect(lines).toHaveLength(1)
    expect(lines[0].bars).toHaveLength(2)
    expect(lines[0].bars[0].cells[0].frets.get(5)).toBe(0)
    expect(lines[0].bars[0].cells[1].frets.get(4)).toBe(2)
    expect(lines[0].bars[1].cells[0].frets.get(0)).toBe(3)
  })

  it('wraps bars into lines and drops empty bars at the end', () => {
    const notes = [{ string: 1, fret: 0, start: 9 * 2.0, duration: 0.1, pitch: 64 }]
    const lines = layoutSheet(tab(notes), regularGrid(120, 30), [], [], { barsPerLine: 4 })
    expect(lines.map((l) => l.bars.length)).toEqual([4, 4, 2])
  })

  it('follows detected beats even when the tempo drifts', () => {
    // 1 拍目が 0.3 秒から始まり、テンポが少しずつ遅くなる
    const grid: BeatGrid = { beats: [0.3 - 0.5, 0.3, 0.8, 1.31, 1.83, 2.36, 2.9], barStarts: [0, 1, 5], subdivision: 4 }
    // 拍の中間 = 2 マス目
    expect(nearestCell(grid, (1.31 + 1.83) / 2)).toBe(3 * 4 + 2)
    expect(cellTime(grid, 3 * 4 + 2)).toBeCloseTo((1.31 + 1.83) / 2)
    const lines = layoutSheet(tab([{ string: 1, fret: 5, start: 1.83, duration: 0.2, pitch: 69 }]), grid)
    // 最初の 1 拍は弱起（前の小節）、2 小節目は 4 拍。音のない 3 小節目は出さない
    expect(lines[0].bars.map((b) => b.cells.length)).toEqual([4, 16])
    const bar2 = lines[0].bars[1]
    expect(bar2.cells[3 * 4].frets.get(0)).toBe(5)
  })

  it('puts chords above and lyrics below on the same cells', () => {
    const grid = regularGrid(120, 4)
    const lines = layoutSheet(
      tab([{ string: 6, fret: 3, start: 0, duration: 1.0, pitch: 43 }]),
      grid,
      [
        { start: 0, end: 2, label: 'G' },
        { start: 2, end: 3, label: 'G' }, // 同じコードが続くときは書かない
        { start: 3, end: 4, label: 'Em' },
      ],
      [
        { start: 0.5, end: 0.7, text: 'あ' },
        { start: 0.51, end: 0.7, text: 'い' }, // 同じマスはつなげる
        { start: 1.0, end: 1.2, text: 'う' },
      ],
    )
    const cells = lines[0].bars.flatMap((b) => b.cells)
    expect(cells.filter((c) => c.chord).map((c) => [c.index, c.chord])).toEqual([[0, 'G'], [24, 'Em']])
    expect(cells[4].lyric).toBe('あい')
    // 「あい」は 2 文字分の幅があり、次の「う」（8 マス目）までは届かないので別々
    expect(cells[8].lyric).toBe('う')
    // 伸ばしている音
    expect(cells[1].sustain.has(5)).toBe(true)
    expect(cells[8].sustain.has(5)).toBe(false)
  })
})

describe('helpers', () => {
  it('labels strings like e B G D A E', () => {
    expect(stringLabels(tuning)).toEqual(['e', 'B', 'G', 'D', 'A', 'E'])
  })
  it('maps time to the nearest cell', () => {
    const grid = regularGrid(120, 4)
    expect(nearestCell(grid, 0.13)).toBe(1)
    expect(nearestCell(grid, 0.19)).toBe(2) // 0.1875 秒（2 マス目）の方が近い
    expect(nearestCell(regularGrid(null, 4), 0.13)).toBe(1)
  })
  it('reports progress', () => {
    expect(progressOf('pending')).toBe(0)
    expect(progressOf('completed')).toBe(1)
  })
})
