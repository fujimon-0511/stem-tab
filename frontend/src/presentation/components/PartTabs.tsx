import { STEM_LABELS, type Part, type StemType } from '../../domain/job'

interface Props {
  parts: Part[]
  value: StemType
  onChange: (stem: StemType) => void
}

export function PartTabs({ parts, value, onChange }: Props) {
  return (
    <div className="part-tabs" role="tablist">
      {parts.map((p) => (
        <button
          key={p.stem}
          role="tab"
          aria-selected={p.stem === value}
          className={p.stem === value ? 'on' : ''}
          onClick={() => onChange(p.stem)}
        >
          {STEM_LABELS[p.stem]}
          <small>{p.tablature ? 'タブ譜' : '音の一覧'}</small>
        </button>
      ))}
    </div>
  )
}
