import { useState, type DragEvent, type FormEvent } from 'react'
import type { Capabilities, SubmitOptions } from '../../application/ports'
import type { Instrument, Sensitivity } from '../../domain/music'
import { SensitivitySelect } from './SensitivitySelect'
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
  const [sensitivity, setSensitivity] = useState<Sensitivity>('normal')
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
    if (file) onSubmit(file, { instrument, tuningPreset: tuning, sensitivity })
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
          accept="audio/*,video/mp4,video/quicktime,video/webm,.wav,.mp3,.flac,.ogg,.m4a,.aiff,.aif,.mp4,.m4v,.mov,.webm"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          hidden
        />
        {file ? <strong>{file.name}</strong> : <span>音源ファイルをドロップ、またはクリックして選択</span>}
      </label>

      <div className="row">
        <label title="分離したギター・ベース・歌などはすべて採譜します。ここで選んだパートを最初に表示します">
          メインの楽器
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
        <SensitivitySelect
          options={capabilities?.sensitivities ?? ['strict', 'normal', 'sensitive']}
          value={sensitivity}
          onChange={setSensitivity}
        />
        <button type="submit" disabled={!file || disabled}>
          解析する
        </button>
      </div>
    </form>
  )
}
