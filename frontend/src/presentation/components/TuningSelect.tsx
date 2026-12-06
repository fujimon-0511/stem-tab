import { midiToName, type Instrument, type Tuning } from '../../domain/music'

interface Props {
  presets: Record<string, Tuning>
  instrument: Instrument
  value: string
  disabled?: boolean
  onChange: (preset: string) => void
}

export function TuningSelect({ presets, instrument, value, disabled, onChange }: Props) {
  const options = Object.entries(presets).filter(([key]) => key.startsWith(`${instrument}-`))
  return (
    <label>
      チューニング
      <select value={value} onChange={(e) => onChange(e.target.value)} disabled={disabled || !options.length}>
        {options.map(([key, t]) => (
          <option key={key} value={key}>
            {t.name}（{[...t.strings].reverse().map(midiToName).join(' ')}）
          </option>
        ))}
      </select>
    </label>
  )
}
