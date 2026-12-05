import io

import pytest
from conftest import BrokenTranscriber, FakeAnalyzer, FakeSeparator, FakeTranscriber, write_sine_wav

from stem_tab.application.errors import UnsupportedAudioFormat
from stem_tab.domain.errors import InvalidStateTransition
from stem_tab.domain.job import JobStatus, StemType
from stem_tab.domain.music import PRESET_TUNINGS, Instrument, Note, Sensitivity


def test_pipeline_with_fakes(make_container):
    # E2 と F2 はどちらも 6 弦でしか弾けない（運指の重みに左右されない）
    c = make_container(transcriber=FakeTranscriber([Note(40, 0, 0.5), Note(41, 0.5, 0.5)]),
                       analyzer=FakeAnalyzer())
    job = c.submit_job.execute("song.wav", io.BytesIO(b"RIFF"), Instrument.GUITAR)
    job = c.get_job.execute(job.id)

    assert job.status == JobStatus.COMPLETED
    assert job.stems.keys() == {StemType.MIX}
    assert job.analysis.tempo_bpm == 120.0
    # 分離しないときは、元音源をメインの楽器としてタブ譜にする
    assert job.main_stem == StemType.MIX
    tab = job.parts[StemType.MIX].tablature
    assert [(n.string, n.fret) for n in tab.notes] == [(6, 0), (6, 1)]


def test_every_separated_part_is_transcribed(make_container):
    stems = [StemType.GUITAR, StemType.BASS, StemType.VOCALS, StemType.DRUMS, StemType.PIANO]
    transcriber = FakeTranscriber([], notes_by_file={
        "guitar": [Note(64, 0, 0.5)],
        "bass": [Note(23, 0, 0.5), Note(24, 0.5, 0.5)],  # B0 と C1 は 5 弦ベースの 5 弦でしか出ない
        "vocals": [Note(69, 0, 0.5), Note(30, 0.5, 0.5)],  # 30 は歌の音域外
        "piano": [Note(21, 0, 0.5), Note(108, 0.5, 0.5)],
    })
    c = make_container(separator=FakeSeparator(stems), transcriber=transcriber)
    job = c.submit_job.execute("song.wav", io.BytesIO(b"RIFF"), Instrument.GUITAR)
    job = c.get_job.execute(job.id)

    assert job.status == JobStatus.COMPLETED, job.error
    assert set(job.parts) == {StemType.GUITAR, StemType.BASS, StemType.VOCALS, StemType.PIANO}  # ドラムは除く
    assert job.main_stem == StemType.GUITAR

    bass = job.parts[StemType.BASS]
    assert len(bass.tuning.strings) == 5
    assert [(n.string, n.fret) for n in bass.tablature.notes] == [(5, 0), (5, 1)]

    assert job.parts[StemType.GUITAR].tablature.notes[0].pitch == 64
    assert job.parts[StemType.VOCALS].tablature is None
    assert [n.pitch for n in job.parts[StemType.VOCALS].notes] == [69]
    assert [n.pitch for n in job.parts[StemType.PIANO].notes] == [21, 108]


def test_main_instrument_bass_uses_requested_tuning(make_container):
    c = make_container(separator=FakeSeparator([StemType.GUITAR, StemType.BASS]),
                       transcriber=FakeTranscriber([Note(40, 0, 0.5)]))
    job = c.submit_job.execute("song.wav", io.BytesIO(b"RIFF"), Instrument.BASS,
                               PRESET_TUNINGS["bass-4-standard"])
    job = c.get_job.execute(job.id)
    assert job.main_stem == StemType.BASS
    assert len(job.parts[StemType.BASS].tuning.strings) == 4
    assert len(job.parts[StemType.GUITAR].tuning.strings) == 6


def test_sensitivity_is_passed_and_can_be_changed(make_container):
    transcriber = FakeTranscriber([Note(45, 0, 0.5)])
    c = make_container(separator=FakeSeparator([StemType.GUITAR, StemType.VOCALS]), transcriber=transcriber)
    job = c.submit_job.execute("song.wav", io.BytesIO(b"RIFF"), Instrument.GUITAR,
                               sensitivity=Sensitivity.STRICT)
    assert {s for _, _, s in transcriber.calls} == {Sensitivity.STRICT}

    transcriber.calls.clear()
    job = c.update_part.execute(job.id, StemType.VOCALS, sensitivity=Sensitivity.SENSITIVE)
    assert [(f, s) for f, _, s in transcriber.calls] == [("vocals.wav", Sensitivity.SENSITIVE)]
    assert job.parts[StemType.VOCALS].sensitivity == Sensitivity.SENSITIVE
    assert job.parts[StemType.GUITAR].sensitivity == Sensitivity.STRICT

    with pytest.raises(InvalidStateTransition):  # 歌はタブ譜にしない
        c.update_part.execute(job.id, StemType.VOCALS, tuning=PRESET_TUNINGS["guitar-drop-d"])


def test_failure_is_recorded(make_container):
    c = make_container(transcriber=BrokenTranscriber())
    job = c.submit_job.execute("song.wav", io.BytesIO(b"RIFF"), Instrument.GUITAR)
    job = c.get_job.execute(job.id)
    assert job.status == JobStatus.FAILED
    assert "model crashed" in job.error


def test_rejects_unknown_format(make_container):
    with pytest.raises(UnsupportedAudioFormat):
        make_container().submit_job.execute("notes.txt", io.BytesIO(b""), Instrument.GUITAR)


def test_change_to_drop_d_picks_up_low_d(make_container):
    c = make_container(transcriber=FakeTranscriber([Note(38, 0, 0.5)]))
    job = c.submit_job.execute("song.wav", io.BytesIO(b"RIFF"), Instrument.GUITAR)
    assert not c.get_job.execute(job.id).parts[StemType.MIX].tablature.notes  # D2 は標準では音域外

    # 音域が広がるので採譜からやり直し、D2 が入る
    job = c.update_part.execute(job.id, StemType.MIX, tuning=PRESET_TUNINGS["guitar-drop-d"])
    assert [(n.string, n.fret) for n in job.parts[StemType.MIX].tablature.notes] == [(6, 0)]


def test_naive_transcriber_end_to_end(make_container, tmp_path):
    # A2(110Hz) → E3(164.81Hz) → A3(220Hz)
    wav = write_sine_wav(tmp_path / "in.wav", [110.0, 164.81, 220.0])
    c = make_container()
    with wav.open("rb") as f:
        job = c.submit_job.execute("in.wav", f, Instrument.GUITAR)
    job = c.get_job.execute(job.id)

    assert job.status == JobStatus.COMPLETED, job.error
    # 音の切り替わり目に出る短いノイズは除いて比べる
    assert [n.pitch for n in job.parts[StemType.MIX].notes if n.duration > 0.2] == [45, 52, 57]
