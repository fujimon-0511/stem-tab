export type Instrument = 'guitar' | 'bass'

export const NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'] as const

export function midiToName(midi: number): string {
  return `${NOTE_NAMES[midi % 12]}${Math.floor(midi / 12) - 1}`
}

/** 弦の開放音。strings[0] が 1 弦（最も高い弦）。 */
export interface Tuning {
  name: string
  strings: number[]
  maxFret: number
}

/** タブ譜の左端に出す弦名。1 弦と最低音弦が同じ音名なら 1 弦を小文字にする慣習に合わせる。 */
export function stringLabels(tuning: Tuning): string[] {
  const names = tuning.strings.map((s) => NOTE_NAMES[s % 12] as string)
  if (names.length > 1 && names[0] === names[names.length - 1]) names[0] = names[0].toLowerCase()
  return names
}

/** 採譜でどこまで音を拾うか。 */
export type Sensitivity = 'strict' | 'normal' | 'sensitive'

export const SENSITIVITY_LABELS: Record<Sensitivity, string> = {
  strict: '厳しめ（余計な音が少ない）',
  normal: '標準',
  sensitive: '多めに拾う（抜けが少ない）',
}

/** プリセットの中から、同じ弦の並びのものを探す（画面の選択肢を合わせるため）。 */
export function presetKeyOf(presets: Record<string, Tuning>, instrument: Instrument, tuning: Tuning): string | null {
  const hit = Object.entries(presets).find(
    ([key, t]) => key.startsWith(`${instrument}-`) && t.strings.join() === tuning.strings.join(),
  )
  return hit ? hit[0] : null
}
