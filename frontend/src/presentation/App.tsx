import { useCallback, useState } from 'react'
import { orderedParts, type StemType } from '../domain/job'
import { useGateway } from './gatewayContext'
import { useCapabilities, useJob } from './hooks/useJob'
import { JobStatusView } from './components/JobStatusView'
import { PartTabs } from './components/PartTabs'
import { PartView } from './components/PartView'
import { StemMixer } from './components/StemMixer'
import { UploadForm } from './components/UploadForm'

export function App() {
  const gateway = useGateway()
  const { capabilities, error: capError } = useCapabilities()
  const { job, error, busy, updating, submit, updatePart, reset } = useJob()
  const [time, setTime] = useState(0)
  const [seekRequest, setSeekRequest] = useState<{ time: number; id: number }>()
  const [selected, setSelected] = useState<StemType | null>(null)

  const onTime = useCallback((t: number) => setTime(t), [])
  const onSeek = useCallback((t: number) => setSeekRequest({ time: t, id: Date.now() }), [])
  const urlOf = useCallback((stem: StemType) => gateway.stemUrl(job!.id, stem), [gateway, job])

  const completed = job?.status === 'completed'
  const parts = job ? orderedParts(job) : []
  const current = parts.find((p) => p.stem === (selected ?? job?.mainPart)) ?? parts[0]

  return (
    <main>
      <header className="row spread">
        <h1>stem-tab</h1>
        {capabilities && (
          <small className="mono">
            分離: {capabilities.separator} / 採譜: {capabilities.transcriber} / 解析: {capabilities.analyzer}
          </small>
        )}
      </header>

      {capError && <p className="error">バックエンドに接続できません: {capError}</p>}

      {!job && <UploadForm capabilities={capabilities} disabled={busy} onSubmit={submit} />}
      {error && <p className="error">{error}</p>}

      {job && (
        <>
          <JobStatusView job={job} />
          {completed && job.stems.length > 0 && (
            <StemMixer key={job.id} stems={job.stems} urlOf={urlOf} onTime={onTime} seekRequest={seekRequest} />
          )}
          {completed && current && (
            <>
              <PartTabs parts={parts} value={current.stem} onChange={setSelected} />
              <PartView
                key={current.stem}
                part={current}
                presets={capabilities?.tuningPresets ?? {}}
                sensitivities={capabilities?.sensitivities ?? ['strict', 'normal', 'sensitive']}
                updating={updating}
                currentTime={time}
                onChange={(change) => updatePart(current.stem, change)}
                onSeek={onSeek}
              />
            </>
          )}
          <button
            className="secondary"
            onClick={() => {
              reset()
              setSelected(null)
              setTime(0)
            }}
          >
            別の曲を解析する
          </button>
        </>
      )}
    </main>
  )
}
