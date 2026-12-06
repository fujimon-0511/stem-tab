"""解析結果の保存（再起動しても残る）と再解析。"""

import io

import pytest
from conftest import FakeAnalyzer, FakeSeparator, FakeTranscriber, write_sine_wav
from fastapi.testclient import TestClient

from stem_tab.application.use_cases import RecoverInterruptedJobs
from stem_tab.domain.analysis import AnalysisResult, ChordSpan, LyricWord
from stem_tab.domain.errors import InvalidStateTransition
from stem_tab.domain.job import JobStatus, StemType
from stem_tab.domain.music import Instrument, Note
from stem_tab.infrastructure.job_codec import job_from_dict, job_to_dict
from stem_tab.interfaces.api.app import create_app


class RichAnalyzer:
    name = "rich"

    def analyze(self, audio, stems=None):
        return AnalysisResult(tempo_bpm=161.5, key="F major", duration=3.0, beats=(0.5, 0.87, 1.24),
                              downbeats=(0,), chords=(ChordSpan(0.5, 1.2, "B♭"),),
                              lyrics=(LyricWord(0.6, 0.9, "届かせて"),))


def _finished_job(c, tmp_path):
    wav = write_sine_wav(tmp_path / "s.wav", [110.0])
    job = c.submit_job.execute("曲.wav", io.BytesIO(wav.read_bytes()), Instrument.BASS)
    return c.get_job.execute(job.id)


def test_job_survives_restart(make_container, tmp_path):
    stems = [StemType.GUITAR, StemType.BASS, StemType.VOCALS]
    kw = dict(separator=FakeSeparator(stems), analyzer=RichAnalyzer(),
              transcriber=FakeTranscriber([Note(40, 0.5, 0.25), Note(45, 0.75, 0.5, velocity=90)]))
    before = _finished_job(make_container(**kw), tmp_path)
    assert before.status == JobStatus.COMPLETED

    # 新しいサーバー（別のコンテナ）で同じ保存先を読む
    after = make_container(**kw).get_job.execute(before.id)
    assert after == before
    assert after.analysis.chords[0].label == "B♭"
    assert after.parts[StemType.BASS].tablature.notes == before.parts[StemType.BASS].tablature.notes


def test_codec_round_trip_keeps_every_field(make_container, tmp_path):
    job = _finished_job(make_container(analyzer=RichAnalyzer(),
                                       transcriber=FakeTranscriber([Note(40, 0, 0.5)])), tmp_path)
    assert job_from_dict(job_to_dict(job)) == job


def test_memory_repository_forgets(make_container, tmp_path):
    from stem_tab.config import Settings
    from stem_tab.container import build_container
    from stem_tab.infrastructure.task_runners import InlineTaskRunner

    settings = Settings(data_dir=tmp_path / "mem", repository="memory")
    job = _finished_job(build_container(settings, runner=InlineTaskRunner()), tmp_path)
    assert build_container(settings, runner=InlineTaskRunner()).repo.get(job.id) is None


def test_reprocess_runs_the_pipeline_again(make_container, tmp_path):
    transcriber = FakeTranscriber([Note(40, 0, 0.5)])
    c = make_container(transcriber=transcriber, analyzer=FakeAnalyzer())
    job = _finished_job(c, tmp_path)
    calls = len(transcriber.calls)

    again = c.reprocess_job.execute(job.id)  # InlineTaskRunner なのでその場で終わる
    assert again.status == JobStatus.PENDING  # 受け付けた時点の状態を返す
    done = c.get_job.execute(job.id)
    assert done.status == JobStatus.COMPLETED
    assert len(transcriber.calls) > calls
    assert done.created_at == job.created_at


def test_failed_job_can_be_reprocessed(make_container, tmp_path):
    class FlakyTranscriber(FakeTranscriber):
        fail = True

        def transcribe(self, *args, **kwargs):
            if self.fail:
                raise RuntimeError("一時的な失敗")
            return super().transcribe(*args, **kwargs)

    t = FlakyTranscriber([Note(40, 0, 0.5)])
    c = make_container(transcriber=t, analyzer=FakeAnalyzer())
    job = _finished_job(c, tmp_path)
    assert job.status == JobStatus.FAILED

    t.fail = False
    c.reprocess_job.execute(job.id)
    job = c.get_job.execute(job.id)
    assert job.status == JobStatus.COMPLETED and job.error is None


def test_running_job_cannot_be_reprocessed(make_container):
    c = make_container()
    from stem_tab.domain.job import Job

    job = Job.create("x.wav", Instrument.GUITAR)
    job.source = "jobs/x/source.wav"
    job.advance_to(JobStatus.SEPARATING)
    c.repo.save(job)
    with pytest.raises(InvalidStateTransition):
        c.reprocess_job.execute(job.id)


def test_interrupted_job_is_marked_failed_on_startup(make_container):
    from stem_tab.domain.job import Job

    c = make_container()
    job = Job.create("x.wav", Instrument.GUITAR)
    job.source = "jobs/x/source.wav"
    job.advance_to(JobStatus.SEPARATING)
    c.repo.save(job)

    create_app(make_container())  # 再起動
    restarted = make_container().get_job.execute(job.id)
    assert restarted.status == JobStatus.FAILED
    assert restarted.error == RecoverInterruptedJobs.MESSAGE


def test_songs_from_before_saving_existed_can_be_reprocessed(make_container, tmp_path):
    # 保存機能ができる前の曲: 元音源とパートの音声だけが残っている
    old = tmp_path / "data" / "jobs" / "1301bfc5f5044b3aa56ad2baedc3883a"
    old.mkdir(parents=True)
    write_sine_wav(old / "source.wav", [110.0])

    c = make_container(transcriber=FakeTranscriber([Note(40, 0, 0.5)]), analyzer=FakeAnalyzer())
    job = c.get_job.execute(old.name)
    assert job.status == JobStatus.FAILED and "再解析" in job.error

    c.reprocess_job.execute(job.id)
    assert c.get_job.execute(job.id).status == JobStatus.COMPLETED


def test_reprocess_api(make_container, tmp_path):
    api = TestClient(create_app(make_container(transcriber=FakeTranscriber([Note(40, 0, 0.5)]),
                                               analyzer=FakeAnalyzer())))
    wav = write_sine_wav(tmp_path / "s.wav", [110.0])
    job_id = api.post("/api/jobs", files={"file": ("s.wav", wav.read_bytes(), "audio/wav")},
                      data={"instrument": "guitar"}).json()["id"]
    listed = api.get("/api/jobs").json()
    assert listed[0]["id"] == job_id and listed[0]["can_reprocess"] is True
    assert listed[0]["analysis"] is None  # 一覧は軽くする

    res = api.post(f"/api/jobs/{job_id}/reprocess")
    assert res.status_code == 202
    assert api.get(f"/api/jobs/{job_id}").json()["status"] == "completed"
    assert api.post("/api/jobs/nothing/reprocess").status_code == 404
