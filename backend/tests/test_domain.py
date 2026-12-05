import pytest

from stem_tab.domain.errors import InvalidStateTransition, InvalidTuning
from stem_tab.domain.job import Job, JobStatus, StemType
from stem_tab.domain.music import (
    PRESET_TUNINGS,
    Instrument,
    Note,
    Tuning,
    midi_to_name,
    name_to_midi,
)
from stem_tab.domain.services.fingering import FingeringService
from stem_tab.domain.services.tab_renderer import render_ascii
from stem_tab.domain.tablature import Tablature, TabNote

GUITAR = Tuning.standard(Instrument.GUITAR)
BASS = Tuning.standard(Instrument.BASS)


def test_note_names_round_trip():
    assert midi_to_name(40) == "E2"
    assert name_to_midi("E2") == 40
    assert name_to_midi("C#4") == 61
    assert name_to_midi("Bb3") == 58


def test_tuning_validation():
    with pytest.raises(InvalidTuning):
        Tuning("bad", (40, 45, 50, 55))  # 低い順は不可
    assert Tuning.from_names(["E4", "B3", "G3", "D3", "A2", "E2"]) .strings == GUITAR.strings


def test_every_note_maps_to_its_pitch():
    notes = [Note(p, i * 0.5, 0.4) for i, p in enumerate([40, 45, 50, 55, 59, 64, 76])]
    tab = FingeringService().arrange(notes, GUITAR)
    assert len(tab.notes) == len(notes)
    for n in tab.notes:
        assert GUITAR.strings[n.string - 1] + n.fret == n.pitch
    assert (tab.notes[0].string, tab.notes[0].fret) == (6, 0)  # E2 は 6 弦開放しかない


def test_melody_stays_below_twelfth_fret_when_possible():
    # A4 C5 D5 C5 A4 G4 E4 G4 A4: 1〜2 弦の 3〜10 フレットで弾ける。
    # 以前の重みでは 12〜15 フレットまで跳んでいた
    notes = [Note(p, i * 0.25, 0.2) for i, p in enumerate([69, 72, 74, 72, 69, 67, 64, 67, 69])]
    tab = FingeringService().arrange(notes, GUITAR)
    assert max(n.fret for n in tab.notes) <= 10


def test_scale_stays_in_one_position():
    # A マイナーペンタ（5 フレット付近）: A2 C3 D3 E3 G3 A3
    notes = [Note(p, i * 0.25, 0.2) for i, p in enumerate([57, 60, 62, 64, 67, 69])]
    tab = FingeringService().arrange(notes, GUITAR)
    frets = [n.fret for n in tab.notes]
    assert max(frets) - min(f for f in frets if f > 0) <= 4


def test_chord_uses_distinct_strings():
    # E メジャー（開放）: E2 B2 E3 G#3 B3 E4
    chord = [Note(p, 0.0, 1.0) for p in (40, 47, 52, 56, 59, 64)]
    tab = FingeringService().arrange(chord, GUITAR)
    assert len({n.string for n in tab.notes}) == 6
    for n in tab.notes:
        assert GUITAR.strings[n.string - 1] + n.fret == n.pitch


def test_out_of_range_notes_are_reported():
    tab = FingeringService().arrange([Note(20, 0, 0.5), Note(40, 1, 0.5)], GUITAR)
    assert len(tab.notes) == 1
    assert [n.pitch for n in tab.unplayable] == [20]


def test_bass_and_alternate_tunings():
    tab = FingeringService().arrange([Note(26, 0, 0.5)], PRESET_TUNINGS["bass-drop-d"])
    assert (tab.notes[0].string, tab.notes[0].fret) == (4, 0)
    assert FingeringService().arrange([Note(26, 0, 0.5)], BASS).unplayable


def test_ascii_render_places_notes_on_grid():
    tab = Tablature(GUITAR, (TabNote(6, 0, 0.0, 0.1, 40), TabNote(5, 0, 0.125, 0.1, 45)), tempo_bpm=120)
    text = render_ascii(tab)
    lines = text.splitlines()
    assert lines[0].startswith("e|") and lines[5].startswith("E|")
    assert lines[5].startswith("E|0-")
    assert lines[4].startswith("A|--0-")


def test_job_state_machine():
    job = Job.create("song.wav", Instrument.GUITAR)
    assert job.tuning == GUITAR
    job.advance_to(JobStatus.SEPARATING)
    with pytest.raises(InvalidStateTransition):
        job.advance_to(JobStatus.PENDING)
    job.attach_stems({StemType.GUITAR: "a", StemType.BASS: "b"})
    assert job.stem_for_transcription() == StemType.GUITAR
    job.fail("boom")
    assert job.status == JobStatus.FAILED
    with pytest.raises(InvalidStateTransition):
        job.advance_to(JobStatus.ANALYZING)


def test_stem_preference_falls_back_to_mix():
    job = Job.create("song.wav", Instrument.BASS)
    job.attach_stems({StemType.MIX: "m"})
    assert job.stem_for_transcription() == StemType.MIX
