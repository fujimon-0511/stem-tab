import type { Capabilities, JobGateway, PartChange, SubmitOptions } from '../application/ports'
import type { Analysis, Job, JobStatus, Part, PlainNote, StemType } from '../domain/job'
import type { Sensitivity, Tuning } from '../domain/music'
import type { TabNote } from '../domain/tablature'

const PRESETS: Record<string, Tuning> = {
  'guitar-standard': { name: 'standard', strings: [64, 59, 55, 50, 45, 40], maxFret: 22 },
  'guitar-drop-d': { name: 'drop-d', strings: [64, 59, 55, 50, 45, 38], maxFret: 22 },
  'bass-standard': { name: '5-string', strings: [43, 38, 33, 28, 23], maxFret: 24 },
  'bass-4-standard': { name: '4-string', strings: [43, 38, 33, 28], maxFret: 20 },
}

const STAGES: JobStatus[] = ['pending', 'separating', 'analyzing', 'transcribing', 'lyrics', 'arranging', 'completed']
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
function synthWav(notes: PlainNote[], rate = 22050): Blob {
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

/** デモ用の解析結果: 4 小節分の拍、1 小節ごとのコード、拍ごとの歌詞 */
function demoAnalysis(): Analysis {
  const beat = 60 / TEMPO
  const bars = 4
  const beats = Array.from({ length: bars * 4 + 1 }, (_, i) => i * beat)
  const chordNames = ['Am', 'C', 'G', 'Am']
  const words = ['ゆ', 'め', 'の', 'な', 'か', 'で', 'う', 'た', 'う']
  return {
    tempoBpm: TEMPO,
    key: 'A minor',
    grid: { beats, barStarts: Array.from({ length: bars }, (_, i) => i * 4), subdivision: 4 },
    chords: chordNames.map((label, i) => ({ start: i * 4 * beat, end: (i + 1) * 4 * beat, label })),
    lyrics: words.map((text, i) => ({ start: i * beat, end: (i + 0.9) * beat, text })),
  }
}

// 歌のデモ: A4 から下がるメロディ
const MELODY = [69, 67, 64, 62, 64, 67, 69, 72]

interface MockRecord {
  job: Job
  submittedAt: number
  tuningPreset?: string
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
      bassTranscriber: 'mock',
      lyrics: 'mock',
      instruments: ['guitar', 'bass'],
      sensitivities: ['strict', 'normal', 'sensitive'],
      tuningPresets: PRESETS,
    }
  }

  async submit(file: File, { instrument, tuningPreset, sensitivity = 'normal' }: SubmitOptions): Promise<Job> {
    const job: Job = {
      id: crypto.randomUUID(),
      sourceFilename: file.name,
      instrument,
      status: 'pending',
      stems: [],
      analysis: null,
      mainPart: null,
      parts: [],
      error: null,
      canReprocess: false,
      createdAt: new Date(),
    }
    this.records.set(job.id, { job, submittedAt: Date.now(), tuningPreset })
    this.sensitivity.set(job.id, sensitivity)
    return structuredClone(job)
  }

  private sensitivity = new Map<string, Sensitivity>()

  async get(id: string): Promise<Job> {
    const record = this.records.get(id)
    if (!record) throw new Error(`ジョブが見つかりません: ${id}`)
    const elapsed = this.stepMs === 0 ? Infinity : (Date.now() - record.submittedAt) / this.stepMs
    const status = STAGES[Math.min(STAGES.length - 1, Math.floor(elapsed))]
    const job = record.job
    job.status = status
    job.canReprocess = status === 'completed'
    if (status === 'completed' && job.parts.length === 0) this.finish(record)
    return structuredClone(job)
  }

  async list(): Promise<Job[]> {
    const jobs = await Promise.all([...this.records.keys()].map((id) => this.get(id)))
    return jobs.sort((a, b) => b.createdAt.getTime() - a.createdAt.getTime())
  }

  async reprocess(id: string): Promise<Job> {
    const record = this.records.get(id)
    if (!record) throw new Error(`ジョブが見つかりません: ${id}`)
    Object.assign(record.job, { status: 'pending', stems: [], analysis: null, mainPart: null, parts: [], error: null })
    record.submittedAt = Date.now()
    return structuredClone(record.job)
  }

  async updatePart(id: string, stem: StemType, { tuningPreset, sensitivity }: PartChange): Promise<Job> {
    await this.get(id)
    const job = this.records.get(id)!.job
    const part = job.parts.find((p) => p.stem === stem)
    if (!part) throw new Error(`${stem} は採譜していないパートです`)
    if (sensitivity) part.sensitivity = sensitivity
    if (tuningPreset && part.instrument) {
      part.tuning = PRESETS[tuningPreset] ?? part.tuning
      const notes = demoNotes(part.tuning!)
      part.tablature = { tuning: part.tuning!, tempoBpm: TEMPO, notes, unplayableCount: 0 }
      part.noteCount = notes.length
    }
    return structuredClone(job)
  }

  stemUrl(id: string, stem: StemType): string {
    const key = `${id}/${stem}`
    const part = this.records.get(id)?.job.parts.find((p) => p.stem === stem)
    const notes = part?.tablature?.notes ?? part?.notes ?? this.records.get(id)?.job.parts[0]?.tablature?.notes
    if (!this.audioUrls.has(key) && notes?.length) {
      this.audioUrls.set(key, URL.createObjectURL(synthWav(notes)))
    }
    return this.audioUrls.get(key) ?? ''
  }

  private finish(record: MockRecord) {
    const job = record.job
    const sensitivity = this.sensitivity.get(job.id) ?? 'normal'
    const tabPart = (stem: StemType, instrument: 'guitar' | 'bass'): Part => {
      const preset = instrument === job.instrument ? record.tuningPreset : undefined
      const tuning = PRESETS[preset ?? `${instrument}-standard`]
      const notes = demoNotes(tuning)
      return {
        stem,
        instrument,
        sensitivity,
        tuning,
        noteCount: notes.length,
        notes: null,
        tablature: { tuning, tempoBpm: TEMPO, notes, unplayableCount: 0 },
      }
    }
    const step = 60 / TEMPO
    const melody = MELODY.map((pitch, i) => ({ pitch, start: i * step, duration: step * 0.9 }))
    job.stems = ['vocals', 'drums', 'bass', 'guitar', 'other']
    job.analysis = demoAnalysis()
    job.parts = [
      tabPart('guitar', 'guitar'),
      tabPart('bass', 'bass'),
      { stem: 'vocals', instrument: null, sensitivity, tuning: null, noteCount: melody.length, notes: melody, tablature: null },
    ]
    job.mainPart = job.instrument
  }
}
