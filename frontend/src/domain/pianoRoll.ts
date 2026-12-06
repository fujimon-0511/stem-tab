import type { PlainNote } from './job'

export interface PianoRollRect {
  x: number
  y: number
  width: number
  pitch: number
  start: number
}

export interface PianoRollLayout {
  width: number
  height: number
  /** 表示する最低音・最高音（MIDI） */
  low: number
  high: number
  rowHeight: number
  pxPerSecond: number
  rects: PianoRollRect[]
  /** 目盛りを引く C の音（MIDI）と、その y 座標 */
  octaves: Array<{ pitch: number; y: number }>
}

export interface PianoRollOptions {
  pxPerSecond?: number
  rowHeight?: number
  /** 上下に足す余白（半音） */
  padding?: number
}

/** 音の一覧を「横 = 時間、縦 = 音の高さ」に並べる。描画方法（SVG / Canvas）には依存しない。 */
export function layoutPianoRoll(notes: PlainNote[], opts: PianoRollOptions = {}): PianoRollLayout {
  const pxPerSecond = opts.pxPerSecond ?? 60
  const rowHeight = opts.rowHeight ?? 5
  const padding = opts.padding ?? 2
  const pitches = notes.map((n) => n.pitch)
  const low = (pitches.length ? Math.min(...pitches) : 48) - padding
  const high = (pitches.length ? Math.max(...pitches) : 72) + padding
  const end = notes.reduce((m, n) => Math.max(m, n.start + n.duration), 0)
  const yOf = (pitch: number) => (high - pitch) * rowHeight

  const octaves = []
  for (let p = Math.ceil(low / 12) * 12; p <= high; p += 12) octaves.push({ pitch: p, y: yOf(p) })

  return {
    width: Math.max(1, Math.ceil((end + 1) * pxPerSecond)),
    height: (high - low + 1) * rowHeight,
    low,
    high,
    rowHeight,
    pxPerSecond,
    rects: notes.map((n) => ({
      x: n.start * pxPerSecond,
      y: yOf(n.pitch),
      width: Math.max(2, n.duration * pxPerSecond),
      pitch: n.pitch,
      start: n.start,
    })),
    octaves,
  }
}
