import { SENSITIVITY_LABELS, type Sensitivity } from '../../domain/music'

interface Props {
  options: Sensitivity[]
  value: Sensitivity
  disabled?: boolean
  onChange: (value: Sensitivity) => void
}

export function SensitivitySelect({ options, value, disabled, onChange }: Props) {
  return (
    <label title="厳しめ: 余計な音が少ないが、和音の音が抜けやすい / 多めに拾う: 抜けは少ないが、余計な音も出やすい">
      感度
      <select value={value} disabled={disabled} onChange={(e) => onChange(e.target.value as Sensitivity)}>
        {options.map((s) => (
          <option key={s} value={s}>
            {SENSITIVITY_LABELS[s]}
          </option>
        ))}
      </select>
    </label>
  )
}
