import { describe, expect, it } from 'vitest'
import { layoutPianoRoll } from './pianoRoll'

describe('layoutPianoRoll', () => {
  it('puts higher notes nearer the top and later notes further right', () => {
    const layout = layoutPianoRoll(
      [
        { pitch: 60, start: 0, duration: 0.5 },
        { pitch: 72, start: 1, duration: 0.5 },
      ],
      { pxPerSecond: 100, rowHeight: 4, padding: 0 },
    )
    const [c4, c5] = layout.rects
    expect(c5.y).toBeLessThan(c4.y)
    expect(c5.x).toBe(100)
    expect(c4.width).toBe(50)
    expect(layout.height).toBe(13 * 4)
    expect(layout.octaves.map((o) => o.pitch)).toEqual([60, 72])
  })

  it('handles an empty part', () => {
    const layout = layoutPianoRoll([])
    expect(layout.rects).toEqual([])
    expect(layout.width).toBeGreaterThan(0)
  })
})
