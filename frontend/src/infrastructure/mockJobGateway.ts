import type { Capabilities, JobGateway, SubmitOptions } from '../application/ports'
import type { Job, JobStatus, StemType } from '../domain/job'
import type { Tuning } from '../domain/music'
import type { TabNote } from '../domain/tablature'

const PRESETS: Record<string, Tuning> = {
  'guitar-standard': { name: 'standard', strings: [64, 59, 55, 50, 45, 40], maxFret: 22 },
  'guitar-drop-d': { name: 'drop-d', strings: [64, 59, 55, 50, 45, 38], maxFret: 22 },
  'bass-standard': { name: 'standard', strings: [43, 38, 33, 28], maxFret: 20 },
}

const STAGES: JobStatus[] = ['pending', 'separating', 'analyzing', 'transcribing', 'arranging', 'completed']
const TEMPO = 100

// デモ用のフレーズ（弦, フレット）: 5 フレットの A マイナーペンタトニック
const RIFF: Array<[number, number]> = [
  [6, 5], [6, 8], [5, 5], [5, 7], [4, 5], [4, 7], [3, 5], [3, 7],
  [2, 5], [2, 8], [1, 5], [1, 8], [1, 5], [2, 8], [2, 5], [3, 7],
]

function demoNotes(tuning: Tuning): TabNote[] {
  const step = 60 / TEMPO / 2 // 8 分音符
  return RIFF.filter(([s]) => s <= tuning.strings.length).map(([string, fret], i) => ({
    string,
    fret,
    start: i * step,
    duration: step * 0.9,
    pitch: tuning.strings[string - 1] + fret,
  }))
}

/** ノート列から簡単なサイン波の WAV を作る（モックで再生を試せるように）。 */
function synthWav(notes: TabNote[], rate = 22050): Blob {
  const end = Math.max(...notes.map((n) => n.start + n.duration)) + 0.5
  const samples = new Int16Array(Math.ceil(end * rate))
  for (const n of notes) {
    const freq = 440 * 2 ** ((n.pitch - 69) / 12)
    const from = Math.floor(n.start * rate)
    const len = Math.floor(n.duration * rate)
    for (let i = 0; i < len; i++) {
      const env = Math.exp((-3 * i) / len)
      samples[from + i] += Math.round(8000 * env * Math.sin((2 * Math.PI * freq * i) / rate))
    }
  }
  const header = new DataView(new ArrayBuffer(44))
  const text = (o: number, s: string) => [...s].forEach((c, i) => header.setUint8(o + i, c.charCodeAt(0)))
  text(0, 'RIFF')
  header.setUint32(4, 36 + samples.byteLength, true)
  text(8, 'WAVEfmt ')
  header.setUint32(16, 16, true)
  header.setUint16(20, 1, true)
  header.setUint16(22, 1, true)
  header.setUint32(24, rate, true)
  header.setUint32(28, rate * 2, true)
  header.setUint16(32, 2, true)
  header.setUint16(34, 16, true)
  text(36, 'data')
  header.setUint32(40, samples.byteLength, true)
  return new Blob([header, samples], { type: 'audio/wav' })
}

interface MockRecord {
  job: Job
  submittedAt: number
}

/** バックエンドなしで画面を動かすための実装。時間経過で処理が進んだように見せる。 */
export class MockJobGateway implements JobGateway {
  private records = new Map<string, MockRecord>()
  private audioUrls = new Map<string, string>()
  private readonly stepMs: number

  constructor({ stepMs = 700 }: { stepMs?: number } = {}) {
    this.stepMs = stepMs
  }

  async capabilities(): Promise<Capabilities> {
    return {
      separator: 'mock',
      transcriber: 'mock',
      analyzer: 'mock',
      instruments: ['guitar', 'bass'],
      tuningPresets: PRESETS,
    }
  }

  async submit(file: File, { instrument, tuningPreset }: SubmitOptions): Promise<Job> {
    const tuning = PRESETS[tuningPreset ?? `${instrument}-standard`] ?? PRESETS['guitar-standard']
    const job: Job = {
      id: crypto.randomUUID(),
      sourceFilename: file.name,
      instrument,
      status: 'pending',
      tuning,
      stems: [],
      analysis: null,
      transcribedStem: null,
      noteCount: 0,
      tablature: null,
      error: null,
      createdAt: new Date(),
    }
    this.records.set(job.id, { job, submittedAt: Date.now() })
    return structuredClone(job)
  }

  async get(id: string): Promise<Job> {
    const record = this.records.get(id)
    if (!record) throw new Error(`ジョブが見つかりません: ${id}`)
    const elapsed = this.stepMs === 0 ? Infinity : (Date.now() - record.submittedAt) / this.stepMs
    const status = STAGES[Math.min(STAGES.length - 1, Math.floor(elapsed))]
    const job = record.job
    job.status = status
    if (status === 'completed' && !job.tablature) this.finish(job)
    return structuredClone(job)
  }

  async list(): Promise<Job[]> {
    return Promise.all([...this.records.keys()].map((id) => this.get(id)))
  }

  async changeTuning(id: string, preset: string): Promise<Job> {
    const job = await this.get(id)
    const record = this.records.get(id)!
    record.job.tuning = PRESETS[preset] ?? job.tuning
    this.finish(record.job)
    return structuredClone(record.job)
  }

  stemUrl(id: string, stem: StemType): string {
    const key = `${id}/${stem}`
    const job = this.records.get(id)?.job
    if (!this.audioUrls.has(key) && job?.tablature) {
      this.audioUrls.set(key, URL.createObjectURL(synthWav(job.tablature.notes)))
    }
    return this.audioUrls.get(key) ?? ''
  }

  private finish(job: Job) {
    const notes = demoNotes(job.tuning)
    job.stems = ['vocals', 'drums', 'bass', 'guitar', 'other']
    job.analysis = { tempoBpm: TEMPO, key: 'A minor' }
    job.transcribedStem = job.instrument
    job.noteCount = notes.length
    job.tablature = { tuning: job.tuning, tempoBpm: TEMPO, notes, unplayableCount: 0 }
  }
}
