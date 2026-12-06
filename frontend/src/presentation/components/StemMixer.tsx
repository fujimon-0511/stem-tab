import { useEffect, useRef, useState, type ReactNode } from 'react'
import { STEM_LABELS, type StemType } from '../../domain/job'

interface Props {
  stems: StemType[]
  urlOf: (stem: StemType) => string
  onTime: (seconds: number) => void
  /** 外から再生位置を動かす（タブ譜のクリックなど）。id が変わるたびに反映 */
  seekRequest?: { time: number; id: number }
  /** 再生バーに並べる追加の操作（自動スクロールの切り替えなど） */
  extra?: ReactNode
}

interface Channel {
  muted: boolean
  volume: number
}

/** パートどうしの再生位置がこれ以上ずれたら合わせ直す（秒） */
const MAX_DRIFT = 0.04

/** ステムごとの <audio> をまとめて再生し、ミュート・音量・速度を操作する。 */
export function StemMixer({ stems, urlOf, onTime, seekRequest, extra }: Props) {
  const audios = useRef(new Map<StemType, HTMLAudioElement>())
  const [playing, setPlaying] = useState(false)
  const [time, setTime] = useState(0)
  const [duration, setDuration] = useState(0)
  const [rate, setRate] = useState(1)
  const [channels, setChannels] = useState<Record<string, Channel>>({})
  const [solo, setSolo] = useState<StemType | null>(null)

  const master = () => audios.current.get(stems[0])

  // 再生中は毎フレーム位置を通知する（タブ譜のハイライト用）。
  // <audio> を複数同時に鳴らすと少しずつずれるので、ときどき先頭のパートに合わせ直す
  useEffect(() => {
    if (!playing) return
    let frame = 0
    let lastSync = 0
    const tick = (now: number) => {
      const m = master()
      const t = m?.currentTime ?? 0
      if (m && now - lastSync > 500) {
        lastSync = now
        audios.current.forEach((a) => {
          if (a !== m && !a.paused && Math.abs(a.currentTime - t) > MAX_DRIFT) a.currentTime = t
        })
      }
      setTime(t)
      onTime(t)
      frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, onTime])

  useEffect(() => {
    audios.current.forEach((a, stem) => {
      const ch = channels[stem] ?? { muted: false, volume: 1 }
      a.muted = ch.muted || (solo !== null && solo !== stem)
      a.volume = ch.volume
      a.playbackRate = rate
      a.preservesPitch = true // 速度を変えても音程は変えない
    })
  }, [channels, solo, rate, stems])

  const each = (fn: (a: HTMLAudioElement) => void) => audios.current.forEach(fn)

  const toggle = async () => {
    if (playing) {
      each((a) => a.pause())
      setPlaying(false)
    } else {
      const t = master()?.currentTime ?? 0
      each((a) => (a.currentTime = t))
      await Promise.all([...audios.current.values()].map((a) => a.play()))
      setPlaying(true)
    }
  }

  const seek = (t: number) => {
    each((a) => (a.currentTime = t))
    setTime(t)
    onTime(t)
  }

  useEffect(() => {
    if (seekRequest) seek(seekRequest.time)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seekRequest])

  // スペースキーで再生・一時停止（入力欄にいるときは除く）
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement
      if (e.code !== 'Space' || ['INPUT', 'SELECT', 'TEXTAREA', 'BUTTON'].includes(target.tagName)) return
      e.preventDefault()
      void toggle()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  const update = (stem: StemType, patch: Partial<Channel>) =>
    setChannels((prev) => ({ ...prev, [stem]: { ...(prev[stem] ?? { muted: false, volume: 1 }), ...patch } }))

  return (
    <>
      <section className="card transport">
        <div className="row">
          <button onClick={toggle} title="スペースキーでも操作できます">
            {playing ? '一時停止' : '再生'}
          </button>
          <input
            type="range"
            min={0}
            max={duration || 0}
            step={0.01}
            value={time}
            onChange={(e) => seek(Number(e.target.value))}
            className="grow"
          />
          <span className="mono">
            {formatTime(time)} / {formatTime(duration)}
          </span>
          <label>
            速度
            <select value={rate} onChange={(e) => setRate(Number(e.target.value))}>
              {[0.5, 0.75, 0.9, 1, 1.25].map((r) => (
                <option key={r} value={r}>
                  ×{r}
                </option>
              ))}
            </select>
          </label>
          {extra}
        </div>
      </section>

      <details className="card mixer">
        <summary>パートごとの音量（ミュート M / ソロ S）</summary>
        <table>
          <tbody>
            {stems.map((stem) => {
              const ch = channels[stem] ?? { muted: false, volume: 1 }
              return (
                <tr key={stem}>
                  <td>{STEM_LABELS[stem]}</td>
                  <td>
                    <button className={ch.muted ? 'on' : ''} onClick={() => update(stem, { muted: !ch.muted })}>
                      M
                    </button>
                    <button className={solo === stem ? 'on' : ''} onClick={() => setSolo(solo === stem ? null : stem)}>
                      S
                    </button>
                  </td>
                  <td className="grow">
                    <input
                      type="range"
                      min={0}
                      max={1}
                      step={0.01}
                      value={ch.volume}
                      onChange={(e) => update(stem, { volume: Number(e.target.value) })}
                    />
                  </td>
                  <td>
                    <audio
                      ref={(el) => {
                        if (el) audios.current.set(stem, el)
                        else audios.current.delete(stem)
                      }}
                      src={urlOf(stem)}
                      preload="auto"
                      onLoadedMetadata={(e) => {
                        const loaded = e.currentTarget.duration // イベント後は currentTarget が null になる
                        setDuration((d) => Math.max(d, loaded))
                      }}
                      onEnded={() => setPlaying(false)}
                      // 画面が裏に回ると requestAnimationFrame が止まるので、音声側の通知でも更新する
                      onTimeUpdate={(e) => {
                        if (stem !== stems[0]) return
                        const t = e.currentTarget.currentTime
                        setTime(t)
                        onTime(t)
                      }}
                    />
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </details>
    </>
  )
}

function formatTime(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}
