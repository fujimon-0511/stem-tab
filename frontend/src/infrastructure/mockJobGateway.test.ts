import { describe, expect, it } from 'vitest'
import { MockJobGateway } from './mockJobGateway'

const file = new File([new Uint8Array([0])], 'song.wav')

describe('MockJobGateway', () => {
  it('lists finished songs and can reprocess them', async () => {
    const gateway = new MockJobGateway({ stepMs: 0 })
    const job = await gateway.submit(file, { instrument: 'guitar' })
    const done = await gateway.get(job.id)
    expect(done.status).toBe('completed')
    expect(done.canReprocess).toBe(true)
    expect((await gateway.list()).map((j) => j.id)).toEqual([job.id])

    const again = await gateway.reprocess(job.id)
    expect(again.status).toBe('pending')
    expect(again.parts).toEqual([])
    expect((await gateway.get(job.id)).status).toBe('completed')
  })
})
