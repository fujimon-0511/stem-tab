import { useMemo } from 'react'
import { stringLabels } from '../../domain/music'
import { cellAt, layoutTab, type Tablature } from '../../domain/tablature'

interface Props {
  tab: Tablature
  currentTime?: number
  onSeek?: (seconds: number) => void
}

/**
 * タブ譜の表示。配置の計算はドメインの layoutTab に任せ、ここは描画だけを行う。
 * alphaTab などの描画ライブラリに替えるときは、このコンポーネントだけを差し替える。
 */
export function TabView({ tab, currentTime, onSeek }: Props) {
  // 16 分音符 16 マス × 3 小節で画面幅（最大 1100px）に収まる
  const lines = useMemo(() => layoutTab(tab, { barsPerLine: 3 }), [tab])
  const labels = stringLabels(tab.tuning)
  const current = currentTime === undefined ? -1 : cellAt(currentTime, tab.tempoBpm)

  if (tab.notes.length === 0) {
    return <p className="card">タブ譜にできる音が見つかりませんでした。</p>
  }

  return (
    <section className="card tab">
      {tab.unplayableCount > 0 && (
        <p className="note">音域外などで {tab.unplayableCount} 音を省きました。チューニングを変えると入る場合があります。</p>
      )}
      {lines.map((bars, li) => (
        <div className="tab-line" key={li}>
          <div className="tab-labels">
            {labels.map((l, s) => (
              <span key={s}>{l}</span>
            ))}
          </div>
          {bars.map((bar) => (
            <div className="tab-bar" key={bar.index}>
              {bar.cells.map((cell) => (
                <div
                  key={cell.index}
                  className={`tab-cell ${cell.index === current ? 'current' : ''}`}
                  onClick={() => onSeek?.(cell.time)}
                  title={`${cell.time.toFixed(2)} 秒`}
                >
                  {labels.map((_, s) => (
                    <span key={s}>{cell.frets.get(s) ?? ''}</span>
                  ))}
                </div>
              ))}
            </div>
          ))}
        </div>
      ))}
    </section>
  )
}
