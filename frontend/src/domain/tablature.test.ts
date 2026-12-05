import { describe, expect, it } from 'vitest'
import { cellAt, layoutTab, type Tablature } from './tablature'
import { stringLabels } from './music'
import { progressOf } from './job'

const tuning = { name: 'standard', strings: [64, 59, 55, 50, 45, 40], maxFret: 22 }

describe('layoutTab', () => {
  it('places notes on a 16th-note grid', () => {
    const tab: Tablature = {
      tuning,
      tempoBpm: 120,
      unplayableCount: 0,
      notes: [
        { string: 6, fret: 0, start: 0, duration: 0.1, pitch: 40 },
        { string: 5, fret: 2, start: 0.125, duration: 0.1, pitch: 47 },
        { string: 1, fret: 3, start: 2.0, duration: 0.1, pitch: 67 }, // 2 小節目の頭
      ],
    }
    const lines = layoutTab(tab)
    expect(lines).toHaveLength(1)
    expect(lines[0]).toHaveLength(2)
    expect(lines[0][0].cells[0].frets.get(5)).toBe(0)
    expect(lines[0][0].cells[1].frets.get(4)).toBe(2)
    expect(lines[0][1].cells[0].frets.get(0)).toBe(3)
  })

  it('wraps bars into lines', () => {
    const notes = [{ string: 1, fret: 0, start: 9 * 2.0, duration: 0.1, pitch: 64 }]
    const lines = layoutTab({ tuning, tempoBpm: 120, notes, unplayableCount: 0 }, { barsPerLine: 4 })
    expect(lines.map((l) => l.length)).toEqual([4, 4, 2])
  })
})

describe('helpers', () => {
  it('labels strings like e B G D A E', () => {
    expect(stringLabels(tuning)).toEqual(['e', 'B', 'G', 'D', 'A', 'E'])
  })
  it('maps time to cells', () => {
    expect(cellAt(0.13, 120)).toBe(1)
    expect(cellAt(0.13, null)).toBe(1)
  })
  it('reports progress', () => {
    expect(progressOf('pending')).toBe(0)
    expect(progressOf('completed')).toBe(1)
  })
})
