import type { Capabilities, JobGateway, SubmitOptions } from '../application/ports'
import type { Job, StemType } from '../domain/job'
import type { Tuning } from '../domain/music'
import type { Tablature } from '../domain/tablature'

// --- API のレスポンスの形（snake_case）。ドメインの型とはここで変換する ---

interface TuningDto {
  name: string
  strings: number[]
  max_fret: number
}

interface TablatureDto {
  tuning: TuningDto
  tempo_bpm: number | null
  notes: Tablature['notes']
  unplayable_count: number
}

interface JobDto {
  id: string
  source_filename: string
  instrument: Job['instrument']
  status: Job['status']
  tuning: TuningDto
  stems: StemType[]
  analysis: { tempo_bpm: number | null; key: string | null } | null
  transcribed_stem: StemType | null
  note_count: number
  tablature: TablatureDto | null
  error: string | null
  created_at: string
}

interface CapabilitiesDto {
  separator: string
  transcriber: string
  analyzer: string
  instruments: Capabilities['instruments']
  tuning_presets: Record<string, TuningDto>
}

const toTuning = (d: TuningDto): Tuning => ({ name: d.name, strings: d.strings, maxFret: d.max_fret })

const toJob = (d: JobDto): Job => ({
  id: d.id,
  sourceFilename: d.source_filename,
  instrument: d.instrument,
  status: d.status,
  tuning: toTuning(d.tuning),
  stems: d.stems,
  analysis: d.analysis && { tempoBpm: d.analysis.tempo_bpm, key: d.analysis.key },
  transcribedStem: d.transcribed_stem,
  noteCount: d.note_count,
  tablature: d.tablature && {
    tuning: toTuning(d.tablature.tuning),
    tempoBpm: d.tablature.tempo_bpm,
    notes: d.tablature.notes,
    unplayableCount: d.tablature.unplayable_count,
  },
  error: d.error,
  createdAt: new Date(d.created_at),
})

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

export class HttpJobGateway implements JobGateway {
  constructor(private readonly baseUrl = '/api') {}

  private async request<T>(path: string, init?: RequestInit): Promise<T> {
    const res = await fetch(`${this.baseUrl}${path}`, init)
    if (!res.ok) {
      const body = await res.json().catch(() => null)
      throw new ApiError(res.status, body?.detail ?? `${res.status} ${res.statusText}`)
    }
    return res.json() as Promise<T>
  }

  async capabilities(): Promise<Capabilities> {
    const d = await this.request<CapabilitiesDto>('/capabilities')
    return {
      separator: d.separator,
      transcriber: d.transcriber,
      analyzer: d.analyzer,
      instruments: d.instruments,
      tuningPresets: Object.fromEntries(
        Object.entries(d.tuning_presets).map(([k, t]) => [k, toTuning(t)]),
      ),
    }
  }

  async submit(file: File, { instrument, tuningPreset }: SubmitOptions): Promise<Job> {
    const form = new FormData()
    form.append('file', file)
    form.append('instrument', instrument)
    if (tuningPreset) form.append('tuning', tuningPreset)
    return toJob(await this.request<JobDto>('/jobs', { method: 'POST', body: form }))
  }

  async get(id: string): Promise<Job> {
    return toJob(await this.request<JobDto>(`/jobs/${encodeURIComponent(id)}`))
  }

  async list(): Promise<Job[]> {
    return (await this.request<JobDto[]>('/jobs')).map(toJob)
  }

  async changeTuning(id: string, preset: string): Promise<Job> {
    return toJob(
      await this.request<JobDto>(`/jobs/${encodeURIComponent(id)}/tuning`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ preset }),
      }),
    )
  }

  stemUrl(id: string, stem: StemType): string {
    return `${this.baseUrl}/jobs/${encodeURIComponent(id)}/stems/${stem}`
  }
}
