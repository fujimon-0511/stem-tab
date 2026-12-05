import type { Job, StemType } from '../domain/job'
import type { Instrument, Tuning } from '../domain/music'

export interface Capabilities {
  separator: string
  transcriber: string
  analyzer: string
  instruments: Instrument[]
  tuningPresets: Record<string, Tuning>
}

export interface SubmitOptions {
  instrument: Instrument
  tuningPreset?: string
}

/** バックエンドとのやりとりの約束事。実装は infrastructure 層（HTTP / モック）。 */
export interface JobGateway {
  capabilities(): Promise<Capabilities>
  submit(file: File, options: SubmitOptions): Promise<Job>
  get(id: string): Promise<Job>
  list(): Promise<Job[]>
  changeTuning(id: string, preset: string): Promise<Job>
  stemUrl(id: string, stem: StemType): string
}
