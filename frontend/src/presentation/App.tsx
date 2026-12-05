import { useCallback, useState } from 'react'
import { useGateway } from './gatewayContext'
import { useCapabilities, useJob } from './hooks/useJob'
import { JobStatusView } from './components/JobStatusView'
import { StemMixer } from './components/StemMixer'
import { TabView } from './components/TabView'
import { TuningSelect } from './components/TuningSelect'
import { UploadForm } from './components/UploadForm'

export function App() {
  const gateway = useGateway()
  const { capabilities, error: capError } = useCapabilities()
  const { job, error, busy, submit, changeTuning, reset } = useJob()
  const [time, setTime] = useState(0)
  const [seekRequest, setSeekRequest] = useState<{ time: number; id: number }>()
  const [tuningPreset, setTuningPreset] = useState<string | null>(null)

  const onTime = useCallback((t: number) => setTime(t), [])
  const urlOf = useCallback((stem: Parameters<typeof gateway.stemUrl>[1]) => gateway.stemUrl(job!.id, stem), [gateway, job])

  const completed = job?.status === 'completed'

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
          {completed && job.tablature && (
            <>
              <div className="row">
                <TuningSelect
                  presets={capabilities?.tuningPresets ?? {}}
                  instrument={job.instrument}
                  value={tuningPreset ?? `${job.instrument}-standard`}
                  onChange={(p) => {
                    setTuningPreset(p)
                    changeTuning(p)
                  }}
                />
              </div>
              <TabView
                tab={job.tablature}
                currentTime={time}
                onSeek={(t) => setSeekRequest({ time: t, id: Date.now() })}
              />
            </>
          )}
          <button
            className="secondary"
            onClick={() => {
              reset()
              setTuningPreset(null)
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
