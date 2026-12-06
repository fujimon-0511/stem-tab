import { memo, useEffect, useMemo, useRef } from 'react'
import type { Analysis } from '../../domain/job'
import { stringLabels } from '../../domain/music'
import {
  layoutSheet,
  nearestCell,
  regularGrid,
  type SheetLine,
  type Tablature,
} from '../../domain/tablature'

interface Props {
  tab: Tablature
  analysis: Analysis | null
  currentTime?: number
  /** 再生位置の行が見えるように自動でスクロールする */
  follow?: boolean
  onSeek?: (seconds: number) => void
}

/**
 * タブ譜の表示。上にコード、下に歌詞を、同じ拍の目盛りで並べる。
 * 配置の計算はドメインの layoutSheet に任せ、ここは描画だけを行う。
 */
export function TabView({ tab, analysis, currentTime, follow = true, onSeek }: Props) {
  const grid = useMemo(() => {
    if (analysis?.grid) return analysis.grid
    const end = tab.notes.reduce((m, n) => Math.max(m, n.start + n.duration), 0)
    return regularGrid(tab.tempoBpm, end)
  }, [analysis, tab])
  const lines = useMemo(
    () => layoutSheet(tab, grid, analysis?.chords ?? [], analysis?.lyrics ?? []),
    [tab, grid, analysis],
  )
  const labels = stringLabels(tab.tuning)
  const current = currentTime === undefined ? -1 : nearestCell(grid, currentTime)
  const currentLine = lines.find((l) => current >= l.firstCell && current <= l.lastCell)?.index ?? -1
  const hasChords = (analysis?.chords.length ?? 0) > 0
  const hasLyrics = (analysis?.lyrics.length ?? 0) > 0

  // 再生位置の行が画面の上 1/3 あたりに来るようにスクロールする
  const lineRefs = useRef(new Map<number, HTMLDivElement>())
  useEffect(() => {
    if (!follow || currentLine < 0) return
    const el = lineRefs.current.get(currentLine)
    if (!el) return
    const rect = el.getBoundingClientRect()
    const top = window.innerHeight * 0.25
    if (rect.top < top - 10 || rect.bottom > window.innerHeight * 0.85) {
      window.scrollTo({ top: window.scrollY + rect.top - top, behavior: 'smooth' })
    }
  }, [currentLine, follow])

  if (tab.notes.length === 0) {
    return <p className="card">タブ譜にできる音が見つかりませんでした。</p>
  }

  return (
    <section className="card tab">
      {tab.unplayableCount > 0 && (
        <p className="note">音域外などで {tab.unplayableCount} 音を省きました。チューニングを変えると入る場合があります。</p>
      )}
      {lines.map((line) => (
        <div
          key={line.index}
          ref={(el) => {
            if (el) lineRefs.current.set(line.index, el)
            else lineRefs.current.delete(line.index)
          }}
        >
          <TabLine
            line={line}
            labels={labels}
            current={line.index === currentLine ? current : -1}
            showChords={hasChords}
            showLyrics={hasLyrics}
            onSeek={onSeek}
          />
        </div>
      ))}
    </section>
  )
}

interface LineProps {
  line: SheetLine
  labels: string[]
  /** この行の中の再生位置のマス（この行にないなら -1） */
  current: number
  showChords: boolean
  showLyrics: boolean
  onSeek?: (seconds: number) => void
}

/** 1 行（4 小節）。再生位置が動いても、その行以外は描き直さない。 */
const TabLine = memo(function TabLine({ line, labels, current, showChords, showLyrics, onSeek }: LineProps) {
  return (
    <div className={`tab-line ${current >= 0 ? 'playing' : ''}`}>
      <div className="tab-labels">
        {showChords && <span className="chord-slot" />}
        {labels.map((l, s) => (
          <span key={s}>{l}</span>
        ))}
        {showLyrics && <span className="lyric-slot" />}
      </div>
      {line.bars.map((bar) => (
        <div className="tab-bar" key={bar.number}>
          <span className="bar-number">{bar.number}</span>
          {bar.cells.map((cell) => (
            <div
              key={cell.index}
              className={`tab-cell${cell.index === current ? ' current' : ''}${cell.beatStart ? ' beat' : ''}`}
              onClick={() => onSeek?.(cell.time)}
              title={`${bar.number} 小節目・${cell.time.toFixed(2)} 秒`}
            >
              {showChords && <span className="chord-slot">{cell.chord ?? ''}</span>}
              <div className="strings">
                {labels.map((_, s) => {
                  const fret = cell.frets.get(s)
                  return (
                    <span key={s} className={fret === undefined && cell.sustain.has(s) ? 'sustain' : ''}>
                      {fret ?? ''}
                    </span>
                  )
                })}
              </div>
              {showLyrics && <span className="lyric-slot">{cell.lyric ?? ''}</span>}
            </div>
          ))}
        </div>
      ))}
    </div>
  )
})
