import { useCallback, useEffect, useState } from 'react'
import { orderedParts, type StemType } from '../domain/job'
import { useGateway } from './gatewayContext'
import { useCapabilities, useJob, useJobList } from './hooks/useJob'
import { JobHistory } from './components/JobHistory'
import { JobStatusView } from './components/JobStatusView'
import { PartTabs } from './components/PartTabs'
import { PartView } from './components/PartView'
import { StemMixer } from './components/StemMixer'
import { UploadForm } from './components/UploadForm'

function setJobParam(id: string | null) {
  const url = new URL(window.location.href)
  if (id) url.searchParams.set('job', id)
  else url.searchParams.delete('job')
  window.history.replaceState(null, '', url)
}

export function App() {
  const gateway = useGateway()
  const { capabilities, error: capError } = useCapabilities()
  const { job, error, busy, updating, submit, open, reprocess, updatePart, reset } = useJob()
  const history = useJobList()
  const [time, setTime] = useState(0)
  const [seekRequest, setSeekRequest] = useState<{ time: number; id: number }>()
  const [selected, setSelected] = useState<StemType | null>(null)
  const [follow, setFollow] = useState(true)

  const onTime = useCallback((t: number) => setTime(t), [])
  const onSeek = useCallback((t: number) => setSeekRequest({ time: t, id: Date.now() }), [])
  // 開いている曲をアドレス（?job=...）に入れておき、ページを再読み込みしても同じ曲を開く
  // （最初に開いたときのアドレスは 1 度だけ読む。消すのは「別の曲を開く」を押したときだけ）
  const [initialJobId] = useState(() => new URLSearchParams(window.location.search).get('job'))
  useEffect(() => {
    if (initialJobId) void open(initialJobId)
  }, [initialJobId, open])
  const jobId = job?.id
  useEffect(() => {
    if (jobId) setJobParam(jobId)
  }, [jobId])

  const clearView = () => {
    setSelected(null)
    setTime(0)
  }
  const backToTop = () => {
    reset()
    setJobParam(null)
    clearView()
    history.reload()
  }
  const startReprocess = () => {
    if (!job) return
    const ok = window.confirm(
      'この曲をパート分離から解析し直します。\n' +
        '4 分の曲で約 4 分かかります。今のタブ譜は、解析し直した結果に置き換わります。よろしいですか？',
    )
    if (!ok) return
    clearView()
    void reprocess(job.id)
  }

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
            分離: {capabilities.separator} / 採譜: {capabilities.transcriber}（ベース: {capabilities.bassTranscriber}）/ 解析:{' '}
            {capabilities.analyzer} / 歌詞: {capabilities.lyrics}
          </small>
        )}
      </header>

      {capError && <p className="error">バックエンドに接続できません: {capError}</p>}

      {!job && <UploadForm capabilities={capabilities} disabled={busy} onSubmit={submit} />}
      {!job && <JobHistory jobs={history.jobs} error={history.error} onOpen={(id) => void open(id)} />}
      {error && <p className="error">{error}</p>}

      {job && (
        <>
          <JobStatusView job={job} />
          {completed && job.stems.length > 0 && (
            <StemMixer
              key={job.id}
              stems={job.stems}
              urlOf={urlOf}
              onTime={onTime}
              seekRequest={seekRequest}
              extra={
                <label title="再生中の位置が画面から外れないように、タブ譜を自動でスクロールします">
                  <input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} />
                  自動スクロール
                </label>
              }
            />
          )}
          {completed && current && (
            <>
              <PartTabs parts={parts} value={current.stem} onChange={setSelected} />
              <PartView
                key={current.stem}
                part={current}
                analysis={job.analysis}
                follow={follow}
                presets={capabilities?.tuningPresets ?? {}}
                sensitivities={capabilities?.sensitivities ?? ['strict', 'normal', 'sensitive']}
                updating={updating}
                currentTime={time}
                onChange={(change) => updatePart(current.stem, change)}
                onSeek={onSeek}
              />
            </>
          )}
          <div className="job-actions">
            <button className="secondary" onClick={backToTop}>
              ← 別の曲・解析済みの曲を開く
            </button>
            {job.canReprocess && (
              <button
                className="secondary"
                onClick={startReprocess}
                title="保存してある元音源から、パート分離・解析・採譜をやり直します（アップロードし直す必要はありません）"
              >
                ↻ 再解析する
              </button>
            )}
          </div>
        </>
      )}
    </main>
  )
}
