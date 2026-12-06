import type { Instrument, Sensitivity, Tuning } from './music'
import type { BeatGrid, ChordSpan, LyricWord, Tablature } from './tablature'

export type StemType = 'vocals' | 'drums' | 'bass' | 'guitar' | 'piano' | 'other' | 'mix'

export type JobStatus =
  | 'pending'
  | 'separating'
  | 'analyzing'
  | 'transcribing'
  | 'lyrics'
  | 'arranging'
  | 'completed'
  | 'failed'

export interface Analysis {
  tempoBpm: number | null
  key: string | null
  /** タブ譜の目盛り（検出した拍と小節頭） */
  grid: BeatGrid | null
  chords: ChordSpan[]
  lyrics: LyricWord[]
}

export interface PlainNote {
  pitch: number
  start: number
  duration: number
}

/** 1 つのパートの採譜結果。instrument があるパートだけタブ譜を持つ。 */
export interface Part {
  stem: StemType
  instrument: Instrument | null
  sensitivity: Sensitivity
  tuning: Tuning | null
  noteCount: number
  /** タブ譜にしないパートの音（ピアノロール表示用） */
  notes: PlainNote[] | null
  tablature: Tablature | null
}

export interface Job {
  id: string
  sourceFilename: string
  instrument: Instrument
  status: JobStatus
  stems: StemType[]
  analysis: Analysis | null
  mainPart: StemType | null
  parts: Part[]
  error: string | null
  /** 元音源が残っていて、最初からやり直せるか */
  canReprocess: boolean
  createdAt: Date
}

const PIPELINE: JobStatus[] = ['pending', 'separating', 'analyzing', 'transcribing', 'lyrics', 'arranging', 'completed']

export const STATUS_LABELS: Record<JobStatus, string> = {
  pending: '待機中',
  separating: 'パート分離中',
  analyzing: 'テンポ・拍・コード解析中',
  transcribing: '採譜中',
  lyrics: '歌詞を認識中',
  arranging: 'タブ譜を作成中',
  completed: '完了',
  failed: '失敗',
}

export const STEM_LABELS: Record<StemType, string> = {
  vocals: 'ボーカル',
  drums: 'ドラム',
  bass: 'ベース',
  guitar: 'ギター',
  piano: 'ピアノ',
  other: 'その他',
  mix: '元音源',
}

export function isFinished(job: Pick<Job, 'status'>): boolean {
  return job.status === 'completed' || job.status === 'failed'
}

/** 進捗率 0〜1。失敗時は 1。 */
export function progressOf(status: JobStatus): number {
  if (status === 'failed') return 1
  return PIPELINE.indexOf(status) / (PIPELINE.length - 1)
}

const PART_ORDER: StemType[] = ['guitar', 'bass', 'vocals', 'piano', 'other', 'mix']

/** 画面に並べる順（ギター → ベース → 歌 → …）。 */
export function orderedParts(job: Pick<Job, 'parts'>): Part[] {
  return [...job.parts].sort((a, b) => PART_ORDER.indexOf(a.stem) - PART_ORDER.indexOf(b.stem))
}
