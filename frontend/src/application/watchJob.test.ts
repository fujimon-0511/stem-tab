import { describe, expect, it } from 'vitest'
import { MockJobGateway } from '../infrastructure/mockJobGateway'
import { watchJob } from './watchJob'

// application 層のテストでは、実装の1つとしてモックを使う（本体コードからは import しない）
describe('watchJob', () => {
  it('polls until the job finishes', async () => {
    const gateway = new MockJobGateway({ stepMs: 0 })
    const job = await gateway.submit(new File(['x'], 'song.wav'), { instrument: 'guitar' })
    const seen: string[] = []
    const done = await watchJob(gateway, job.id, (j) => seen.push(j.status), {
      sleep: async () => {},
    })
    expect(done?.status).toBe('completed')
    expect(seen.at(-1)).toBe('completed')
    expect(done?.parts.find((p) => p.stem === 'guitar')?.tablature?.notes.length).toBeGreaterThan(0)
    expect(done?.parts.find((p) => p.stem === 'bass')?.tuning?.strings).toHaveLength(5)
  })

  it('stops when aborted', async () => {
    const gateway = new MockJobGateway({ stepMs: 60_000 })
    const job = await gateway.submit(new File(['x'], 'song.wav'), { instrument: 'guitar' })
    const controller = new AbortController()
    controller.abort()
    expect(await watchJob(gateway, job.id, () => {}, { signal: controller.signal })).toBeNull()
  })
})
