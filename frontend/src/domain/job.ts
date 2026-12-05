import type { Instrument, Tuning } from './music'
import type { Tablature } from './tablature'

export type StemType = 'vocals' | 'drums' | 'bass' | 'guitar' | 'piano' | 'other' | 'mix'

export type JobStatus =
  | 'pending'
  | 'separating'
  | 'analyzing'
  | 'transcribing'
  | 'arranging'
  | 'completed'
  | 'failed'

export interface Analysis {
  tempoBpm: number | null
  key: string | null
}

export interface Job {
  id: string
  sourceFilename: string
  instrument: Instrument
  status: JobStatus
  tuning: Tuning
  stems: StemType[]
  analysis: Analysis | null
  transcribedStem: StemType | null
  noteCount: number
  tablature: Tablature | null
  error: string | null
  createdAt: Date
}

const PIPELINE: JobStatus[] = ['pending', 'separating', 'analyzing', 'transcribing', 'arranging', 'completed']

export const STATUS_LABELS: Record<JobStatus, string> = {
  pending: '待機中',
  separating: 'パート分離中',
  analyzing: 'テンポ・キー解析中',
  transcribing: '採譜中',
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
