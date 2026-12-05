import { useMemo } from 'react'
import type { PlainNote } from '../../domain/job'
import { midiToName } from '../../domain/music'
import { layoutPianoRoll } from '../../domain/pianoRoll'

interface Props {
  notes: PlainNote[]
  currentTime?: number
  onSeek?: (seconds: number) => void
}

/** タブ譜にしないパート（歌・ピアノなど）を「横 = 時間、縦 = 音の高さ」で表示する。 */
export function PianoRoll({ notes, currentTime, onSeek }: Props) {
  const layout = useMemo(() => layoutPianoRoll(notes), [notes])

  if (notes.length === 0) {
    return <p className="card">音が見つかりませんでした。</p>
  }

  const playhead = currentTime === undefined ? null : currentTime * layout.pxPerSecond
  return (
    <section className="card roll">
      <p className="note">横が時間、縦が音の高さです。帯をクリックするとその位置から再生します。</p>
      <div className="roll-scroll">
        <svg width={layout.width} height={layout.height} role="img" aria-label="ピアノロール">
          {layout.octaves.map((o) => (
            <g key={o.pitch}>
              <line x1={0} x2={layout.width} y1={o.y + layout.rowHeight} y2={o.y + layout.rowHeight} className="roll-grid" />
              <text x={2} y={o.y} className="roll-label">
                {midiToName(o.pitch)}
              </text>
            </g>
          ))}
          {layout.rects.map((r, i) => (
            <rect
              key={i}
              x={r.x}
              y={r.y}
              width={r.width}
              height={layout.rowHeight}
              rx={1}
              className="roll-note"
              onClick={() => onSeek?.(r.start)}
            >
              <title>
                {midiToName(r.pitch)}（{r.start.toFixed(2)} 秒）
              </title>
            </rect>
          ))}
          {playhead !== null && <line x1={playhead} x2={playhead} y1={0} y2={layout.height} className="roll-playhead" />}
        </svg>
      </div>
    </section>
  )
}
