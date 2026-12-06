import type { Capabilities, JobGateway, PartChange, SubmitOptions } from '../application/ports'
import type { Analysis, Job, Part, PlainNote, StemType } from '../domain/job'
import type { Tuning } from '../domain/music'
import type { ChordSpan, LyricWord, Tablature } from '../domain/tablature'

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

interface PartDto {
  stem: StemType
  instrument: Part['instrument']
  sensitivity: Part['sensitivity']
  tuning: TuningDto | null
  note_count: number
  notes: PlainNote[] | null
  tablature: TablatureDto | null
}

interface JobDto {
  id: string
  source_filename: string
  instrument: Job['instrument']
  status: Job['status']
  stems: StemType[]
  analysis: AnalysisDto | null
  main_part: StemType | null
  parts: PartDto[]
  error: string | null
  can_reprocess?: boolean
  created_at: string
}

interface CapabilitiesDto {
  separator: string
  transcriber: string
  analyzer: string
  bass_transcriber?: string
  lyrics?: string
  instruments: Capabilities['instruments']
  sensitivities: Capabilities['sensitivities']
  tuning_presets: Record<string, TuningDto>
}

interface AnalysisDto {
  tempo_bpm: number | null
  key: string | null
  grid?: { beats: number[]; bar_starts: number[]; subdivision: number } | null
  chords?: ChordSpan[]
  lyrics?: LyricWord[]
}

const toAnalysis = (d: AnalysisDto): Analysis => ({
  tempoBpm: d.tempo_bpm,
  key: d.key,
  grid: d.grid ? { beats: d.grid.beats, barStarts: d.grid.bar_starts, subdivision: d.grid.subdivision } : null,
  chords: d.chords ?? [],
  lyrics: d.lyrics ?? [],
})

const toTuning = (d: TuningDto): Tuning => ({ name: d.name, strings: d.strings, maxFret: d.max_fret })

const toTablature = (d: TablatureDto): Tablature => ({
  tuning: toTuning(d.tuning),
  tempoBpm: d.tempo_bpm,
  notes: d.notes,
  unplayableCount: d.unplayable_count,
})

const toPart = (d: PartDto): Part => ({
  stem: d.stem,
  instrument: d.instrument,
  sensitivity: d.sensitivity,
  tuning: d.tuning && toTuning(d.tuning),
  noteCount: d.note_count,
  notes: d.notes,
  tablature: d.tablature && toTablature(d.tablature),
})

const toJob = (d: JobDto): Job => ({
  id: d.id,
  sourceFilename: d.source_filename,
  instrument: d.instrument,
  status: d.status,
  stems: d.stems,
  analysis: d.analysis && toAnalysis(d.analysis),
  mainPart: d.main_part,
  parts: d.parts.map(toPart),
  error: d.error,
  canReprocess: d.can_reprocess ?? false,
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
      bassTranscriber: d.bass_transcriber ?? d.transcriber,
      lyrics: d.lyrics ?? 'none',
      instruments: d.instruments,
      sensitivities: d.sensitivities,
      tuningPresets: Object.fromEntries(
        Object.entries(d.tuning_presets).map(([k, t]) => [k, toTuning(t)]),
      ),
    }
  }

  async submit(file: File, { instrument, tuningPreset, sensitivity }: SubmitOptions): Promise<Job> {
    const form = new FormData()
    form.append('file', file)
    form.append('instrument', instrument)
    if (tuningPreset) form.append('tuning', tuningPreset)
    if (sensitivity) form.append('sensitivity', sensitivity)
    return toJob(await this.request<JobDto>('/jobs', { method: 'POST', body: form }))
  }

  async get(id: string): Promise<Job> {
    return toJob(await this.request<JobDto>(`/jobs/${encodeURIComponent(id)}`))
  }

  async list(): Promise<Job[]> {
    return (await this.request<JobDto[]>('/jobs')).map(toJob)
  }

  async reprocess(id: string): Promise<Job> {
    return toJob(await this.request<JobDto>(`/jobs/${encodeURIComponent(id)}/reprocess`, { method: 'POST' }))
  }

  async updatePart(id: string, stem: StemType, { tuningPreset, sensitivity }: PartChange): Promise<Job> {
    return toJob(
      await this.request<JobDto>(`/jobs/${encodeURIComponent(id)}/parts/${stem}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ preset: tuningPreset, sensitivity }),
      }),
    )
  }

  stemUrl(id: string, stem: StemType): string {
    return `${this.baseUrl}/jobs/${encodeURIComponent(id)}/stems/${stem}`
  }
}
