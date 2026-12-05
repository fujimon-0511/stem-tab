import { useState, type DragEvent, type FormEvent } from 'react'
import type { Capabilities, SubmitOptions } from '../../application/ports'
import type { Instrument } from '../../domain/music'
import { TuningSelect } from './TuningSelect'

interface Props {
  capabilities: Capabilities | null
  disabled: boolean
  onSubmit: (file: File, options: SubmitOptions) => void
}

const INSTRUMENT_LABELS: Record<Instrument, string> = { guitar: 'ギター', bass: 'ベース' }

export function UploadForm({ capabilities, disabled, onSubmit }: Props) {
  const [file, setFile] = useState<File | null>(null)
  const [instrument, setInstrument] = useState<Instrument>('guitar')
  const [tuning, setTuning] = useState('guitar-standard')
  const [dragging, setDragging] = useState(false)

  const pickInstrument = (value: Instrument) => {
    setInstrument(value)
    setTuning(`${value}-standard`)
  }

  const onDrop = (e: DragEvent) => {
    e.preventDefault()
    setDragging(false)
    const dropped = e.dataTransfer.files[0]
    if (dropped) setFile(dropped)
  }

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (file) onSubmit(file, { instrument, tuningPreset: tuning })
  }

  return (
    <form className="card upload" onSubmit={submit}>
      <label
        className={`dropzone ${dragging ? 'dragging' : ''}`}
        onDragOver={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
      >
        <input
          type="file"
          accept="audio/*,.wav,.mp3,.flac,.ogg,.m4a"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          hidden
        />
        {file ? <strong>{file.name}</strong> : <span>音源ファイルをドロップ、またはクリックして選択</span>}
      </label>

      <div className="row">
        <label>
          楽器
          <select value={instrument} onChange={(e) => pickInstrument(e.target.value as Instrument)}>
            {(capabilities?.instruments ?? ['guitar', 'bass']).map((i) => (
              <option key={i} value={i}>
                {INSTRUMENT_LABELS[i]}
              </option>
            ))}
          </select>
        </label>
        <TuningSelect
          presets={capabilities?.tuningPresets ?? {}}
          instrument={instrument}
          value={tuning}
          onChange={setTuning}
        />
        <button type="submit" disabled={!file || disabled}>
          解析する
        </button>
      </div>
    </form>
  )
}
