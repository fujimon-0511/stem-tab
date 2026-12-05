import { isFinished, type Job } from '../domain/job'
import type { JobGateway } from './ports'

export interface WatchOptions {
  intervalMs?: number
  signal?: AbortSignal
  sleep?: (ms: number) => Promise<void>
}

const defaultSleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms))

/** ジョブが終わるまで状態を取り直し、変化のたびに onUpdate を呼ぶ。 */
export async function watchJob(
  gateway: JobGateway,
  jobId: string,
  onUpdate: (job: Job) => void,
  { intervalMs = 1000, signal, sleep = defaultSleep }: WatchOptions = {},
): Promise<Job | null> {
  for (;;) {
    if (signal?.aborted) return null
    const job = await gateway.get(jobId)
    if (signal?.aborted) return null
    onUpdate(job)
    if (isFinished(job)) return job
    await sleep(intervalMs)
  }
}
