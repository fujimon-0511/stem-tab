from stem_tab.domain.music import Note
from stem_tab.domain.services.note_cleanup import NoteCleanup


def test_merging_is_off_by_default_so_restrikes_survive():
    # Basic Pitch は弾き直しを隙間なしの 2 音で出す。既定では結合しない
    notes = [Note(60, 0.0, 0.2), Note(60, 0.2, 0.3)]
    assert len(NoteCleanup().apply(notes)) == 2


def test_merges_fragmented_note_when_enabled():
    notes = [Note(60, 0.0, 0.2), Note(60, 0.21, 0.3), Note(62, 0.6, 0.2)]
    out = NoteCleanup(merge_gap=0.03).apply(notes)
    assert [(n.pitch, n.start, round(n.duration, 2)) for n in out] == [(60, 0.0, 0.51), (62, 0.6, 0.2)]


def test_keeps_repeated_notes_with_real_gap():
    notes = [Note(60, 0.0, 0.2), Note(60, 0.3, 0.2)]
    assert len(NoteCleanup(merge_gap=0.03).apply(notes)) == 2


def test_drops_weak_octave_ghost():
    notes = [Note(45, 0.0, 0.5, velocity=100), Note(57, 0.01, 0.5, velocity=30),
             Note(52, 0.0, 0.5, velocity=90)]  # 5 度上は倍音扱いしない
    assert len(NoteCleanup(ghost_ratio=0).apply(notes)) == 3
    assert sorted(n.pitch for n in NoteCleanup().apply(notes)) == [45, 52]


def test_keeps_strong_octave():
    notes = [Note(45, 0.0, 0.5, velocity=100), Note(57, 0.0, 0.5, velocity=90)]
    assert len(NoteCleanup().apply(notes)) == 2
