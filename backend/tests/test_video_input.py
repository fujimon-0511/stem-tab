"""動画（MP4 など）を読み込めるか。ffmpeg が入っていない環境では飛ばす。"""

import io
import shutil
import subprocess
import wave

import pytest
from conftest import FakeAnalyzer, FakeTranscriber

from stem_tab.domain.job import JobStatus
from stem_tab.domain.music import Instrument, Note
from stem_tab.infrastructure.audio_convert import FfmpegAudioConverter

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg が必要")


def make_video(path, with_audio=True):
    """1 秒の動画（映像 + 440Hz の音）を作る。"""
    cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y",
           "-f", "lavfi", "-i", "color=c=black:s=64x64:d=1"]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-c:a", "aac", "-shortest"]
    subprocess.run([*cmd, "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


@needs_ffmpeg
def test_mp4_audio_is_extracted_to_wav(tmp_path):
    wav = FfmpegAudioConverter().to_wav(make_video(tmp_path / "clip.mp4"))
    assert wav.name == "clip.wav"
    with wave.open(str(wav)) as w:
        assert (w.getnchannels(), w.getframerate()) == (2, 44100)
        assert 0.9 < w.getnframes() / 44100 < 1.2
    assert not (tmp_path / "clip.mp4").exists()  # 大きい元の動画は消す


def test_wav_is_used_as_is(tmp_path):
    src = tmp_path / "a.wav"
    src.write_bytes(b"RIFF")
    assert FfmpegAudioConverter().to_wav(src) == src


@needs_ffmpeg
def test_job_from_mp4_completes(make_container, tmp_path):
    video = make_video(tmp_path / "clip.mp4").read_bytes()
    c = make_container(transcriber=FakeTranscriber([Note(40, 0, 0.5)]), analyzer=FakeAnalyzer())
    job = c.submit_job.execute("ライブ映像.MP4", io.BytesIO(video), Instrument.GUITAR)
    job = c.get_job.execute(job.id)
    assert job.status == JobStatus.COMPLETED, job.error
    assert all(key.endswith(".wav") for key in job.stems.values())


@needs_ffmpeg
def test_video_without_audio_fails_with_clear_message(make_container, tmp_path):
    video = make_video(tmp_path / "silent.mp4", with_audio=False).read_bytes()
    c = make_container(transcriber=FakeTranscriber([]), analyzer=FakeAnalyzer())
    job = c.submit_job.execute("silent.mp4", io.BytesIO(video), Instrument.GUITAR)
    job = c.get_job.execute(job.id)
    assert job.status == JobStatus.FAILED
    assert "音声が入っていません" in job.error
