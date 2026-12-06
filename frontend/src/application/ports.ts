import type { Job, StemType } from '../domain/job'
import type { Instrument, Sensitivity, Tuning } from '../domain/music'

export interface Capabilities {
  separator: string
  transcriber: string
  analyzer: string
  bassTranscriber: string
  lyrics: string
  instruments: Instrument[]
  sensitivities: Sensitivity[]
  tuningPresets: Record<string, Tuning>
}

export interface SubmitOptions {
  /** メインの楽器（最初に表示するパート。分離しないときはこの楽器としてタブ譜にする） */
  instrument: Instrument
  tuningPreset?: string
  sensitivity?: Sensitivity
}

/** パートの設定変更。指定した項目だけ変える。 */
export interface PartChange {
  tuningPreset?: string
  sensitivity?: Sensitivity
}

/** バックエンドとのやりとりの約束事。実装は infrastructure 層（HTTP / モック）。 */
export interface JobGateway {
  capabilities(): Promise<Capabilities>
  submit(file: File, options: SubmitOptions): Promise<Job>
  get(id: string): Promise<Job>
  list(): Promise<Job[]>
  /** 保存してある元音源から、パート分離からやり直す */
  reprocess(id: string): Promise<Job>
  updatePart(id: string, stem: StemType, change: PartChange): Promise<Job>
  stemUrl(id: string, stem: StemType): string
}
