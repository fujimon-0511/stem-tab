import { useEffect, useRef, useState } from 'react'
import { STEM_LABELS, type StemType } from '../../domain/job'

interface Props {
  stems: StemType[]
  urlOf: (stem: StemType) => string
  onTime: (seconds: number) => void
  /** 外から再生位置を動かす（タブ譜のクリックなど）。id が変わるたびに反映 */
  seekRequest?: { time: number; id: number }
}

interface Channel {
  muted: boolean
  volume: number
}

/** ステムごとの <audio> をまとめて再生し、ミュート・音量・速度を操作する。 */
export function StemMixer({ stems, urlOf, onTime, seekRequest }: Props) {
  const audios = useRef(new Map<StemType, HTMLAudioElement>())
  const [playing, setPlaying] = useState(false)
  const [time, setTime] = useState(0)
  const [duration, setDuration] = useState(0)
  const [rate, setRate] = useState(1)
  const [channels, setChannels] = useState<Record<string, Channel>>({})
  const [solo, setSolo] = useState<StemType | null>(null)

  const master = () => audios.current.get(stems[0])

  // 再生中は毎フレーム位置を通知する（タブ譜のハイライト用）
  useEffect(() => {
    if (!playing) return
    let frame = 0
    const tick = () => {
      const t = master()?.currentTime ?? 0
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

  const update = (stem: StemType, patch: Partial<Channel>) =>
    setChannels((prev) => ({ ...prev, [stem]: { ...(prev[stem] ?? { muted: false, volume: 1 }), ...patch } }))

  return (
    <section className="card mixer">
      <div className="row">
        <button onClick={toggle}>{playing ? '一時停止' : '再生'}</button>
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
          {time.toFixed(1)} / {duration.toFixed(1)} 秒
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
      </div>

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
    </section>
  )
}
