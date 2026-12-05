"""GuitarSet で採譜と運指の精度を測る。

GuitarSet (https://guitarset.weebly.com, CC BY 4.0) は実際のギター演奏と、
弦ごとのノート（＝弦・フレットまで分かる正解）を含むデータセット。

使い方（WSL の backend/ で）:
    uv sync --extra ai --group eval
    uv run python scripts/eval_guitarset.py --data ~/datasets/guitarset --limit 60
    uv run python scripts/eval_guitarset.py --data ~/datasets/guitarset --grid   # しきい値の探索

測るもの:
- 採譜: 音高と発音タイミング（±50ms）が合っているノートの適合率・再現率・F 値
- 運指: 正解のノートを入力したとき、正解と同じ弦・フレットを選べた割合
"""

from __future__ import annotations

import argparse
import itertools
import json
import random
import statistics
from dataclasses import dataclass
from pathlib import Path

import mir_eval
import numpy as np

from stem_tab.domain.music import Instrument, Note, Tuning
from stem_tab.domain.services.fingering import FingeringService
from stem_tab.domain.services.note_cleanup import NoteCleanup
from stem_tab.infrastructure.transcription import BasicPitchTranscriber

GUITAR = Tuning.standard(Instrument.GUITAR)


@dataclass(frozen=True)
class RefNote:
    note: Note
    string: int  # 1 = 1 弦（高音側）

    @property
    def fret(self) -> int:
        return self.note.pitch - GUITAR.strings[self.string - 1]


def load_reference(jams_path: Path) -> list[RefNote]:
    """JAMS の note_midi 注釈（弦ごと）を読む。data_source 0 が 6 弦。"""
    doc = json.loads(jams_path.read_text())
    refs: list[RefNote] = []
    for ann in doc["annotations"]:
        if ann["namespace"] != "note_midi":
            continue
        string = 6 - int(ann["annotation_metadata"]["data_source"])
        for obs in ann["data"]:
            refs.append(RefNote(Note(pitch=int(round(obs["value"])), start=float(obs["time"]),
                                     duration=float(obs["duration"])), string))
    return sorted(refs, key=lambda r: (r.note.start, r.note.pitch))


def tracks(data: Path) -> list[tuple[str, Path, Path]]:
    result = []
    for jams in sorted((data / "annotation").rglob("*.jams")):
        wavs = list((data / "audio_mono-mic").rglob(f"{jams.stem}_mic.wav"))
        if wavs:
            result.append((jams.stem, jams, wavs[0]))
    return result


def to_mir(notes: list[Note]) -> tuple[np.ndarray, np.ndarray]:
    if not notes:
        return np.zeros((0, 2)), np.zeros(0)
    intervals = np.array([[n.start, max(n.end, n.start + 1e-3)] for n in notes])
    pitches = np.array([440.0 * 2 ** ((n.pitch - 69) / 12) for n in notes])
    return intervals, pitches


def transcription_scores(ref: list[Note], est: list[Note]) -> tuple[float, float, float]:
    ri, rp = to_mir(ref)
    ei, ep = to_mir(est)
    if len(ri) == 0 or len(ei) == 0:
        return 0.0, 0.0, 0.0
    p, r, f, _ = mir_eval.transcription.precision_recall_f1_overlap(ri, rp, ei, ep, offset_ratio=None)
    return p, r, f


def fingering_accuracy(refs: list[RefNote], service: FingeringService) -> tuple[int, int]:
    tab = service.arrange([r.note for r in refs], GUITAR)
    chosen = {(round(t.start, 4), t.pitch): t.string for t in tab.notes}
    hits = sum(1 for r in refs if chosen.get((round(r.note.start, 4), r.note.pitch)) == r.string)
    return hits, len(refs)


class CachedModel:
    """Basic Pitch のモデル出力を保存し、しきい値違いを何度も試せるようにする。"""

    def __init__(self, cache_dir: Path) -> None:
        self.cache_dir = cache_dir
        cache_dir.mkdir(parents=True, exist_ok=True)

    def output(self, track_id: str, wav: Path) -> dict[str, np.ndarray]:
        path = self.cache_dir / f"{track_id}.npz"
        if path.exists():
            return dict(np.load(path))
        from basic_pitch import ICASSP_2022_MODEL_PATH
        from basic_pitch.inference import Model, run_inference

        if not hasattr(self, "_model"):
            self._model = Model(ICASSP_2022_MODEL_PATH)
        out = run_inference(wav, self._model)
        np.savez_compressed(path, **out)
        return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--limit", type=int, default=60, help="使う曲数（偏らないよう乱数で選ぶ）")
    ap.add_argument("--skip", type=int, default=0, help="乱数で並べた曲の先頭から飛ばす数")
    ap.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "stem-tab-eval")
    ap.add_argument("--grid", action="store_true", help="しきい値を探索する")
    ap.add_argument("--ghost", type=float, default=0.0, help="探索時の倍音除去の割合（0 で無効）")
    ap.add_argument("--merge-gap", type=float, default=0.0, help="探索時の途切れ結合の秒数（0 で無効）")
    ap.add_argument("--fingering-only", action="store_true", help="運指だけを全曲で評価する（音声不要）")
    args = ap.parse_args()

    if args.fingering_only:
        jams_files = sorted((args.data / "annotation").rglob("*.jams"))
        hits = total = 0
        for j in jams_files:
            h, t = fingering_accuracy(load_reference(j), FingeringService())
            hits, total = hits + h, total + t
        print(f"運指: {len(jams_files)} 曲 / {total} 音で、正解と同じ弦を選んだ割合 {hits / total:.1%}")
        return

    all_tracks = tracks(args.data)
    random.Random(0).shuffle(all_tracks)
    # --skip 60 とすると、探索に使った最初の 60 曲を除いた曲で確かめられる
    selected = all_tracks[args.skip: args.skip + args.limit]
    print(f"{len(selected)} / {len(all_tracks)} 曲で評価")

    refs = {tid: load_reference(j) for tid, j, _ in selected}

    # --- 運指 -------------------------------------------------------------
    service = FingeringService()
    hits = total = 0
    for tid in refs:
        h, t = fingering_accuracy(refs[tid], service)
        hits, total = hits + h, total + t
    print(f"運指: 正解と同じ弦を選んだ割合 {hits / total:.1%}（{total} 音）")

    # --- 採譜 -------------------------------------------------------------
    model = CachedModel(args.cache)
    outputs = {tid: model.output(tid, wav) for tid, _, wav in selected}

    def evaluate(transcriber: BasicPitchTranscriber) -> tuple[float, float, float]:
        scores = [transcription_scores([r.note for r in refs[tid]],
                                       transcriber.notes_from_model_output(outputs[tid]))
                  for tid in refs]
        return tuple(statistics.mean(s[i] for s in scores) for i in range(3))  # type: ignore[return-value]

    guitar_range = (GUITAR.lowest, GUITAR.highest)
    old = {"onset_threshold": 0.5, "frame_threshold": 0.3, "min_note_ms": 80}
    variants = {
        "以前の設定": BasicPitchTranscriber(**old, cleanup=None),
        "+ 音域制限": BasicPitchTranscriber(**old, pitch_range=guitar_range, cleanup=None),
        "+ 音域 + 途切れ結合": BasicPitchTranscriber(**old, pitch_range=guitar_range,
                                               cleanup=NoteCleanup(merge_gap=0.03, ghost_ratio=0)),
        "+ 音域 + 倍音除去(0.8)": BasicPitchTranscriber(**old, pitch_range=guitar_range,
                                               cleanup=NoteCleanup(merge_gap=0, ghost_ratio=0.8)),
        "現在の既定値": BasicPitchTranscriber(pitch_range=guitar_range),
    }
    for label, t in variants.items():
        p, r, f = evaluate(t)
        print(f"採譜 {label:<24}: 適合率 {p:.3f} / 再現率 {r:.3f} / F 値 {f:.3f}")

    if args.grid:
        cleanup = NoteCleanup(merge_gap=args.merge_gap, ghost_ratio=args.ghost)
        results = []
        for onset, frame, min_ms in itertools.product((0.4, 0.5, 0.6, 0.7), (0.3, 0.4, 0.5, 0.6),
                                                      (50, 80, 120)):
            t = BasicPitchTranscriber(onset_threshold=onset, frame_threshold=frame, min_note_ms=min_ms,
                                      pitch_range=guitar_range, cleanup=cleanup)
            results.append((evaluate(t), onset, frame, min_ms))
        results.sort(key=lambda x: -x[0][2])
        for (p, r, f), onset, frame, min_ms in results[:8]:
            print(f"  onset={onset} frame={frame} min_ms={min_ms}: P {p:.3f} R {r:.3f} F {f:.3f}")


if __name__ == "__main__":
    main()
