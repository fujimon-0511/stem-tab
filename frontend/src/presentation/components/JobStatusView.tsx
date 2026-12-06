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
