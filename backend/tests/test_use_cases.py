import io

import pytest
from conftest import BrokenTranscriber, FakeAnalyzer, FakeTranscriber, write_sine_wav

from stem_tab.application.errors import UnsupportedAudioFormat
from stem_tab.domain.job import JobStatus, StemType
from stem_tab.domain.music import PRESET_TUNINGS, Instrument, Note


def test_pipeline_with_fakes(make_container):
    # E2 と F2 はどちらも 6 弦でしか弾けない（運指の重みに左右されない）
    c = make_container(transcriber=FakeTranscriber([Note(40, 0, 0.5), Note(41, 0.5, 0.5)]),
                       analyzer=FakeAnalyzer())
    job = c.submit_job.execute("song.wav", io.BytesIO(b"RIFF"), Instrument.GUITAR)
    job = c.get_job.execute(job.id)

    assert job.status == JobStatus.COMPLETED
    assert job.stems.keys() == {StemType.MIX}
    assert job.analysis.tempo_bpm == 120.0
    assert [(n.string, n.fret) for n in job.tablature.notes] == [(6, 0), (6, 1)]


def test_failure_is_recorded(make_container):
    c = make_container(transcriber=BrokenTranscriber())
    job = c.submit_job.execute("song.wav", io.BytesIO(b"RIFF"), Instrument.GUITAR)
    job = c.get_job.execute(job.id)
    assert job.status == JobStatus.FAILED
    assert "model crashed" in job.error


def test_rejects_unknown_format(make_container):
    with pytest.raises(UnsupportedAudioFormat):
        make_container().submit_job.execute("notes.txt", io.BytesIO(b""), Instrument.GUITAR)


def test_rearrange_with_drop_d(make_container):
    c = make_container(transcriber=FakeTranscriber([Note(38, 0, 0.5)]))
    job = c.submit_job.execute("song.wav", io.BytesIO(b"RIFF"), Instrument.GUITAR)
    assert not c.get_job.execute(job.id).tablature.notes  # D2 は標準チューニングでは出ない

    job = c.rearrange_tab.execute(job.id, PRESET_TUNINGS["guitar-drop-d"])
    assert [(n.string, n.fret) for n in job.tablature.notes] == [(6, 0)]


def test_naive_transcriber_end_to_end(make_container, tmp_path):
    # A2(110Hz) → E3(164.81Hz) → A3(220Hz)
    wav = write_sine_wav(tmp_path / "in.wav", [110.0, 164.81, 220.0])
    c = make_container()
    with wav.open("rb") as f:
        job = c.submit_job.execute("in.wav", f, Instrument.GUITAR)
    job = c.get_job.execute(job.id)

    assert job.status == JobStatus.COMPLETED, job.error
    # 音の切り替わり目に出る短いノイズは除いて比べる
    assert [n.pitch for n in job.notes if n.duration > 0.2] == [45, 52, 57]
