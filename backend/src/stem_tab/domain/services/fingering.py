"""ノート列を弦・フレットに割り当てる（運指推定）。

同じ音でも弾ける場所は複数あるため、
「各音の弾きやすさ」と「前の音からの手の移動量」の合計が最小になる並びを
動的計画法（ビタビアルゴリズム）で選ぶ。
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass

from stem_tab.domain.music import Note, Tuning
from stem_tab.domain.tablature import Tablature, TabNote


@dataclass(frozen=True)
class FingeringWeights:
    """コストの重み。値を変えると運指の好みが変わる。

    既定値は GuitarSet（実際の演奏者 6 人の弦・フレット付き正解データ）で探索した値。
    演奏者 4 人分で探索し、残り 2 人分で確かめている（scripts/eval_guitarset.py）。
    """

    chord_window: float = 0.03  # この秒数以内に鳴り始めた音は同時（和音）とみなす
    max_span: int = 5  # 1 つのポジションで押さえられるフレット幅
    fret_height: float = 0.005  # 高いフレットほど少し不利
    high_position: float = 0.2  # 12 フレットより上の追加ペナルティ
    open_string: float = 0.3  # 開放弦を使うコスト（ポジションを保ったまま押さえる方を好む）
    span: float = 0.4  # 指を広げる量
    hand_move: float = 0.5  # ポジション移動
    string_move: float = 0.3  # 弦をまたぐ移動
    max_candidates: int = 64  # 1 イベントあたりに残す候補数


# 1 つの和音（または単音）の押さえ方: (弦インデックス, フレット) のタプル
Shape = tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class _Candidate:
    shape: Shape
    cost: float
    center: float | None  # 押さえている手の位置（開放弦だけなら None）
    string_center: float


class FingeringService:
    def __init__(self, weights: FingeringWeights | None = None) -> None:
        self.w = weights or FingeringWeights()

    def arrange(self, notes: list[Note] | tuple[Note, ...], tuning: Tuning,
                tempo_bpm: float | None = None) -> Tablature:
        events, unplayable = self._group_events(sorted(notes, key=lambda n: (n.start, n.pitch)),
                                                tuning)
        candidate_lists = [self._candidates(ev, tuning) for ev in events]

        # 候補が作れなかったイベント（押さえられない和音）は外す
        kept = [(ev, c) for ev, c in zip(events, candidate_lists) if c]
        for ev, c in zip(events, candidate_lists):
            if not c:
                unplayable.extend(ev)

        shapes = self._viterbi([c for _, c in kept])
        tab_notes: list[TabNote] = []
        for (event, _), shape in zip(kept, shapes):
            by_pitch = sorted(event, key=lambda n: n.pitch, reverse=True)
            # shape は音高の高い順に並んでいる
            for note, (string_idx, fret) in zip(by_pitch, shape):
                tab_notes.append(TabNote(string=string_idx + 1, fret=fret, start=note.start,
                                         duration=note.duration, pitch=note.pitch))
        return Tablature(tuning=tuning, notes=tuple(tab_notes), tempo_bpm=tempo_bpm,
                         unplayable=tuple(sorted(unplayable, key=lambda n: n.start)))

    # --- 内部処理 ---------------------------------------------------------

    def _group_events(self, notes: list[Note], tuning: Tuning) -> tuple[list[list[Note]], list[Note]]:
        events: list[list[Note]] = []
        unplayable: list[Note] = []
        for note in notes:
            if not tuning.can_play(note.pitch):
                unplayable.append(note)
                continue
            if events and note.start - events[-1][0].start <= self.w.chord_window:
                if any(n.pitch == note.pitch for n in events[-1]):
                    continue  # 同じ音の重複は無視
                events[-1].append(note)
            else:
                events.append([note])

        # 弦の数より多い同時発音は、高い音から弦の数だけ残す
        n_strings = len(tuning.strings)
        for ev in events:
            if len(ev) > n_strings:
                ev.sort(key=lambda n: n.pitch, reverse=True)
                unplayable.extend(ev[n_strings:])
                del ev[n_strings:]
        return events, unplayable

    def _positions(self, pitch: int, tuning: Tuning) -> list[tuple[int, int]]:
        return [(i, pitch - open_) for i, open_ in enumerate(tuning.strings)
                if 0 <= pitch - open_ <= tuning.max_fret]

    def _candidates(self, event: list[Note], tuning: Tuning) -> list[_Candidate]:
        pitches = sorted({n.pitch for n in event}, reverse=True)
        options = [self._positions(p, tuning) for p in pitches]
        result: list[_Candidate] = []
        for combo in itertools.product(*options):
            strings = [s for s, _ in combo]
            if len(set(strings)) != len(strings):
                continue  # 1 本の弦で 2 音は弾けない
            # 高い音ほど高い弦（小さいインデックス）に来るのが自然な並び
            if strings != sorted(strings):
                continue
            fretted = [f for _, f in combo if f > 0]
            span = (max(fretted) - min(fretted)) if fretted else 0
            if span > self.w.max_span:
                continue
            cost = sum(self.w.fret_height * f + self.w.high_position * max(0, f - 12)
                       + (self.w.open_string if f == 0 else 0.0)
                       for _, f in combo) + self.w.span * span
            center = sum(fretted) / len(fretted) if fretted else None
            result.append(_Candidate(tuple(combo), cost, center,
                                     sum(strings) / len(strings)))
        result.sort(key=lambda c: c.cost)
        return result[: self.w.max_candidates]

    def _transition(self, a: _Candidate, hand: float | None, b: _Candidate) -> float:
        """a（手の位置 hand）から b への移動コスト。"""
        move = 0.0 if hand is None or b.center is None else abs(hand - b.center)
        return self.w.hand_move * move + self.w.string_move * abs(a.string_center - b.string_center)

    def _viterbi(self, candidate_lists: list[list[_Candidate]]) -> list[Shape]:
        if not candidate_lists:
            return []
        costs = [c.cost for c in candidate_lists[0]]
        # 開放弦だけを弾いている間も手はその場に残るので、直前の手の位置を引き継ぐ
        hands = [c.center for c in candidate_lists[0]]
        back: list[list[int]] = []
        for prev, cur in zip(candidate_lists, candidate_lists[1:]):
            new_costs, new_hands, pointers = [], [], []
            for c in cur:
                totals = [costs[i] + self._transition(prev[i], hands[i], c) for i in range(len(prev))]
                best_i = min(range(len(prev)), key=totals.__getitem__)
                new_costs.append(totals[best_i] + c.cost)
                new_hands.append(c.center if c.center is not None else hands[best_i])
                pointers.append(best_i)
            costs, hands, back = new_costs, new_hands, back + [pointers]

        idx = min(range(len(costs)), key=costs.__getitem__)
        path = [idx]
        for pointers in reversed(back):
            idx = pointers[idx]
            path.append(idx)
        path.reverse()
        return [candidate_lists[t][i].shape for t, i in enumerate(path)]
