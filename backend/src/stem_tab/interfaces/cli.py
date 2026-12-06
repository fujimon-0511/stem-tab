"""コマンドライン: stem-tab process song.wav --instrument guitar"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

from stem_tab.config import Settings
from stem_tab.container import ANALYZERS, SEPARATORS, TRANSCRIBERS, build_container
from stem_tab.domain.job import JobStatus
from stem_tab.domain.music import PRESET_TUNINGS, Instrument, Sensitivity
from stem_tab.domain.services.tab_renderer import render_ascii
from stem_tab.infrastructure.task_runners import InlineTaskRunner


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="stem-tab")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("process", help="音源を解析してタブ譜を表示する")
    p.add_argument("audio", type=Path)
    p.add_argument("--instrument", choices=[i.value for i in Instrument], default="guitar")
    p.add_argument("--tuning", choices=list(PRESET_TUNINGS))
    p.add_argument("--sensitivity", choices=[s.value for s in Sensitivity], default="normal",
                   help="strict: 余計な音が少ない / sensitive: 抜けが少ない")
    p.add_argument("--separator", choices=list(SEPARATORS))
    p.add_argument("--transcriber", choices=list(TRANSCRIBERS))
    p.add_argument("--analyzer", choices=list(ANALYZERS))
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    settings = replace(settings, **{k: getattr(args, k) for k in ("separator", "transcriber", "analyzer")
                                    if getattr(args, k)})
    c = build_container(settings, runner=InlineTaskRunner())

    with args.audio.open("rb") as f:
        job = c.submit_job.execute(args.audio.name, f, Instrument(args.instrument),
                                   PRESET_TUNINGS.get(args.tuning) if args.tuning else None,
                                   Sensitivity(args.sensitivity))
    job = c.get_job.execute(job.id)

    if job.status == JobStatus.FAILED:
        print(f"失敗しました: {job.error}", file=sys.stderr)
        return 1
    if job.analysis and (job.analysis.tempo_bpm or job.analysis.key):
        print(f"テンポ: {job.analysis.tempo_bpm} BPM / キー: {job.analysis.key}")
    print(f"ステム: {', '.join(s.value for s in job.stems)}\n")
    for part in job.parts.values():
        if part.tablature is None:
            print(f"[{part.stem.value}] {len(part.notes)} 音（タブ譜なし）\n")
            continue
        print(f"[{part.stem.value}] {len(part.notes)} 音 / チューニング: {part.tuning.name}")
        print(render_ascii(part.tablature, job.analysis))
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
