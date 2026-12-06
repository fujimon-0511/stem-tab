import { STATUS_LABELS, STEM_LABELS, orderedParts, progressOf, type Job } from '../../domain/job'

export function JobStatusView({ job }: { job: Job }) {
  const failed = job.status === 'failed'
  return (
    <section className="card">
      <div className="row spread">
        <strong>{job.sourceFilename}</strong>
        <span className={`badge ${job.status}`}>{STATUS_LABELS[job.status]}</span>
      </div>
      <progress value={progressOf(job.status)} max={1} className={failed ? 'failed' : ''} />
      {failed && <p className="error">{job.error}</p>}
      {job.status === 'completed' && (
        <dl className="facts">
          <dt>テンポ</dt>
          <dd>{job.analysis?.tempoBpm ? `${job.analysis.tempoBpm} BPM` : '不明'}</dd>
          <dt>キー</dt>
          <dd>{job.analysis?.key ?? '不明'}</dd>
          <dt>コード</dt>
          <dd>{job.analysis?.chords.length ? 'タブ譜の上に表示しています' : '推定していません'}</dd>
          <dt>歌詞</dt>
          <dd>
            {job.analysis?.lyrics.length
              ? 'タブ譜の下に表示しています（自動認識のため聞き間違いがあります）'
              : '認識していません（歌のパートがないか、歌詞認識がオフです）'}
          </dd>
          <dt>採譜したパート</dt>
          <dd>
            {orderedParts(job)
              .map((p) => `${STEM_LABELS[p.stem]} ${p.noteCount} 音`)
              .join(' / ') || '-'}
          </dd>
        </dl>
      )}
    </section>
  )
}
