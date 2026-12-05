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

  const submit = useCallback(
    async (file: File, options: SubmitOptions) => {
      abortRef.current?.abort()
      const controller = new AbortController()
      abortRef.current = controller
      setError(null)
      setBusy(true)
      try {
        const created = await gateway.submit(file, options)
        setJob(created)
        await watchJob(gateway, created.id, setJob, { signal: controller.signal })
      } catch (e) {
        setError(message(e))
      } finally {
        if (!controller.signal.aborted) setBusy(false)
      }
    },
    [gateway],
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

  return { job, error, busy, updating, submit, updatePart, reset }
}
