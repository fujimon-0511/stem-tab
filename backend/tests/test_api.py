from conftest import FakeAnalyzer, FakeTranscriber, write_sine_wav
from fastapi.testclient import TestClient

from stem_tab.domain.music import Note
from stem_tab.interfaces.api.app import create_app


def client(make_container, **overrides) -> TestClient:
    return TestClient(create_app(make_container(**overrides)))


def test_capabilities(make_container):
    body = client(make_container).get("/api/capabilities").json()
    assert body["separator"] == "passthrough"
    assert "guitar-drop-d" in body["tuning_presets"]
    assert body["tuning_presets"]["bass-standard"]["string_names"] == ["G2", "D2", "A1", "E1", "B0"]
    assert body["sensitivities"] == ["strict", "normal", "sensitive"]


def test_upload_and_fetch(make_container, tmp_path):
    api = client(make_container, transcriber=FakeTranscriber([Note(40, 0, 0.5)]),
                 analyzer=FakeAnalyzer())
    wav = write_sine_wav(tmp_path / "s.wav", [110.0])
    res = api.post("/api/jobs", files={"file": ("s.wav", wav.read_bytes(), "audio/wav")},
                   data={"instrument": "guitar"})
    assert res.status_code == 202
    job_id = res.json()["id"]

    job = api.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "completed"
    assert job["main_part"] == "mix"
    part = job["parts"][0]
    assert part["stem"] == "mix" and part["sensitivity"] == "normal"
    assert part["tablature"]["notes"][0] == {"string": 6, "fret": 0, "start": 0.0,
                                            "duration": 0.5, "pitch": 40}
    assert "E|0" in api.get(f"/api/jobs/{job_id}/parts/mix/tab.txt").text
    assert api.get(f"/api/jobs/{job_id}/stems/mix").status_code == 200
    assert api.get(f"/api/jobs/{job_id}/stems/vocals").status_code == 404

    res = api.put(f"/api/jobs/{job_id}/parts/mix", json={"preset": "guitar-drop-d", "sensitivity": "strict"})
    part = res.json()["parts"][0]
    assert part["tuning"]["name"] == "drop-d" and part["sensitivity"] == "strict"
    assert api.put(f"/api/jobs/{job_id}/parts/mix", json={}).status_code == 422
    assert api.put(f"/api/jobs/{job_id}/parts/vocals", json={"sensitivity": "strict"}).status_code == 409


def test_errors(make_container):
    api = client(make_container)
    assert api.get("/api/jobs/nope").status_code == 404
    res = api.post("/api/jobs", files={"file": ("a.txt", b"x", "text/plain")})
    assert res.status_code == 415
