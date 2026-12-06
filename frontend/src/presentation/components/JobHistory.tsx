import { STATUS_LABELS, type Job } from '../../domain/job'

const dateFormat = new Intl.DateTimeFormat('ja-JP', { dateStyle: 'medium', timeStyle: 'short' })

interface Props {
  jobs: Job[] | null
  error: string | null
  onOpen: (id: string) => void
}

/** これまでに解析した曲の一覧。クリックすると、解析し直さずにすぐ表示する。 */
export function JobHistory({ jobs, error, onOpen }: Props) {
  if (error) return <p className="error">解析済みの曲を読み込めません: {error}</p>
  if (!jobs || jobs.length === 0) return null
  return (
    <section className="card">
      <h2>解析済みの曲</h2>
      <p className="note">クリックすると、解析し直さずにすぐ開きます。</p>
      <ul className="history">
        {jobs.map((job) => (
          <li key={job.id}>
            <button className="history-item" onClick={() => onOpen(job.id)}>
              <span className="history-name">{job.sourceFilename}</span>
              <small className="history-date">{dateFormat.format(job.createdAt)}</small>
              <span className={`badge ${job.status}`}>{STATUS_LABELS[job.status]}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
