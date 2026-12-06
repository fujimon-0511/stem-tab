import { useCallback, useEffect, useRef, useState } from 'react'
import type { Capabilities, PartChange, SubmitOptions } from '../../application/ports'
import { watchJob } from '../../application/watchJob'
import type { Job, StemType } from '../../domain/job'
import { useGateway } from '../gatewayContext'

const message = (e: unknown) => (e instanceof Error ? e.message : String(e))

export function useCapabilities() {
  const gateway = useGateway()
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    gateway.capabilities().then(setCapabilities, (e) => setError(message(e)))
  }, [gateway])

  return { capabilities, error }
}

/** 1 つのジョブを送信し、完了まで見守る。 */
export function useJob() {
  const gateway = useGateway()
  const [job, setJob] = useState<Job | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const abortRef = useRef<AbortController | null>(null)

  useEffect(() => () => abortRef.current?.abort(), [])

  /** start で受け付けたジョブを、終わるまで見守る */
  const follow = useCallback(
    async (start: () => Promise<Job>) => {
      abortRef.current?.abort()
      const controller = new AbortController()
      abortRef.current = controller
      setError(null)
      setBusy(true)
      try {
        const started = await start()
        if (controller.signal.aborted) return
        setJob(started)
        await watchJob(gateway, started.id, setJob, { signal: controller.signal })
      } catch (e) {
        if (!controller.signal.aborted) setError(message(e))
      } finally {
        if (!controller.signal.aborted) setBusy(false)
      }
    },
    [gateway],
  )

  const submit = useCallback(
    (file: File, options: SubmitOptions) => follow(() => gateway.submit(file, options)),
    [follow, gateway],
  )

  /** 解析済みの曲を開く（処理中なら終わるまで見守る） */
  const open = useCallback((id: string) => follow(() => gateway.get(id)), [follow, gateway])

  /** 保存してある元音源から、最初から解析し直す */
  const reprocess = useCallback(
    (id: string) => follow(() => gateway.reprocess(id)),
    [follow, gateway],
  )

  const [updating, setUpdating] = useState(false)

  const updatePart = useCallback(
    async (stem: StemType, change: PartChange) => {
      if (!job) return
      setUpdating(true)
      try {
        setJob(await gateway.updatePart(job.id, stem, change))
      } catch (e) {
        setError(message(e))
      } finally {
        setUpdating(false)
      }
    },
    [gateway, job],
  )

  const reset = useCallback(() => {
    abortRef.current?.abort()
    setJob(null)
    setError(null)
    setBusy(false)
  }, [])

  return { job, error, busy, updating, submit, open, reprocess, updatePart, reset }
}

/** 解析済みの曲の一覧（新しい順）。reload で取り直す。 */
export function useJobList() {
  const gateway = useGateway()
  const [jobs, setJobs] = useState<Job[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  const reload = useCallback(() => {
    gateway.list().then(
      (list) => {
        setJobs(list)
        setError(null)
      },
      (e) => setError(message(e)),
    )
  }, [gateway])

  useEffect(reload, [reload])

  return { jobs, error, reload }
}
