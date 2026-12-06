import type { PartChange } from '../../application/ports'
import { STEM_LABELS, type Analysis, type Part } from '../../domain/job'
import { presetKeyOf, type Sensitivity, type Tuning } from '../../domain/music'
import { PianoRoll } from './PianoRoll'
import { SensitivitySelect } from './SensitivitySelect'
import { TabView } from './TabView'
import { TuningSelect } from './TuningSelect'

interface Props {
  part: Part
  analysis: Analysis | null
  follow: boolean
  presets: Record<string, Tuning>
  sensitivities: Sensitivity[]
  updating: boolean
  currentTime: number
  onChange: (change: PartChange) => void
  onSeek: (seconds: number) => void
}

/** 1 つのパートの表示。ギター・ベースはタブ譜、それ以外はピアノロール。 */
export function PartView({ part, analysis, follow, presets, sensitivities, updating, currentTime, onChange, onSeek }: Props) {
  const tuningKey = part.instrument && part.tuning ? presetKeyOf(presets, part.instrument, part.tuning) : null
  return (
    <>
      <div className="row">
        {part.instrument && tuningKey && (
          <TuningSelect
            presets={presets}
            instrument={part.instrument}
            value={tuningKey}
            disabled={updating}
            onChange={(tuningPreset) => onChange({ tuningPreset })}
          />
        )}
        <SensitivitySelect
          options={sensitivities}
          value={part.sensitivity}
          disabled={updating}
          onChange={(sensitivity) => onChange({ sensitivity })}
        />
        <span className="note">
          {STEM_LABELS[part.stem]}: {part.noteCount} 音{updating && '（作り直し中…）'}
        </span>
      </div>
      {part.tablature ? (
        <TabView tab={part.tablature} analysis={analysis} follow={follow} currentTime={currentTime} onSeek={onSeek} />
      ) : (
        <PianoRoll notes={part.notes ?? []} currentTime={currentTime} onSeek={onSeek} />
      )}
    </>
  )
}
