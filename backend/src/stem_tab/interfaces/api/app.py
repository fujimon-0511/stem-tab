from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse

from stem_tab.application.errors import JobNotFound, UnsupportedAudioFormat
from stem_tab.container import Container, build_container
from stem_tab.domain.errors import DomainError, InvalidStateTransition
from stem_tab.domain.job import StemType
from stem_tab.domain.music import PRESET_TUNINGS, Instrument, Sensitivity, Tuning
from stem_tab.domain.services.tab_renderer import render_ascii
from stem_tab.interfaces.api.schemas import CapabilitiesOut, JobOut, PartIn, TuningOut


def _tuning_from(data: PartIn | None, preset: str | None = None) -> Tuning | None:
    key = preset or (data.preset if data else None)
    if key:
        if key not in PRESET_TUNINGS:
            raise HTTPException(422, f"不明なチューニングです: {key}")
        return PRESET_TUNINGS[key]
    if data and data.strings:
        return Tuning.from_names(data.strings, max_fret=data.max_fret)
    return None


def _router(c: Container) -> APIRouter:
    r = APIRouter(prefix="/api")

    @r.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @r.get("/capabilities", response_model=CapabilitiesOut)
    def capabilities() -> CapabilitiesOut:
        return CapabilitiesOut(
            separator=c.separator.name,
            transcriber=c.transcriber.name,
            analyzer=c.analyzer.name,
            bass_transcriber=(c.bass_transcriber or c.transcriber).name,
            lyrics=c.lyrics.name if c.lyrics else "none",
            instruments=list(Instrument),
            sensitivities=list(Sensitivity),
            tuning_presets={k: TuningOut.of(t) for k, t in PRESET_TUNINGS.items()},
        )

    @r.get("/jobs", response_model=list[JobOut])
    def list_jobs() -> list[JobOut]:
        return [JobOut.of(j, include_detail=False) for j in c.list_jobs.execute()]

    @r.post("/jobs", response_model=JobOut, status_code=202)
    def submit_job(
        file: UploadFile = File(...),
        instrument: Instrument = Form(Instrument.GUITAR, description="メインの楽器（最初に表示するパート）"),
        tuning: str | None = Form(None, description="メインの楽器のチューニング（プリセット名）"),
        sensitivity: Sensitivity = Form(Sensitivity.NORMAL),
    ) -> JobOut:
        job = c.submit_job.execute(file.filename or "upload", file.file, instrument,
                                   _tuning_from(None, tuning), sensitivity)
        return JobOut.of(job)

    @r.get("/jobs/{job_id}", response_model=JobOut)
    def get_job(job_id: str) -> JobOut:
        return JobOut.of(c.get_job.execute(job_id))

    @r.post("/jobs/{job_id}/reprocess", response_model=JobOut, status_code=202)
    def reprocess_job(job_id: str) -> JobOut:
        """保存してある元音源から、パート分離からやり直す。"""
        return JobOut.of(c.reprocess_job.execute(job_id))

    @r.put("/jobs/{job_id}/parts/{stem}", response_model=JobOut)
    def update_part(job_id: str, stem: StemType, body: PartIn) -> JobOut:
        tuning = _tuning_from(body)
        if tuning is None and body.sensitivity is None:
            raise HTTPException(422, "preset・strings・sensitivity のどれかを指定してください")
        return JobOut.of(c.update_part.execute(job_id, stem, tuning, body.sensitivity))

    @r.get("/jobs/{job_id}/parts/{stem}/tab.txt", response_class=PlainTextResponse)
    def tab_text(job_id: str, stem: StemType) -> str:
        job = c.get_job.execute(job_id)
        part = job.parts.get(stem)
        if part is None or part.tablature is None:
            raise HTTPException(409, "このパートのタブ譜はありません")
        return render_ascii(part.tablature, job.analysis)

    @r.get("/jobs/{job_id}/stems/{stem}")
    def stem_audio(job_id: str, stem: StemType) -> FileResponse:
        path = c.get_stem_file.execute(job_id, stem)
        return FileResponse(path, filename=f"{stem.value}{path.suffix}")

    return r


def create_app(container: Container | None = None) -> FastAPI:
    c = container or build_container()
    c.recover_interrupted_jobs.execute()  # 前回止まったときに処理中だった曲を「失敗」にする

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        shutdown = getattr(c.runner, "shutdown", None)
        if shutdown:
            shutdown()

    app = FastAPI(title="stem-tab", version="0.1.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=c.settings.cors_origins,
                       allow_methods=["*"], allow_headers=["*"])
    app.include_router(_router(c))

    def handler(status: int):
        async def handle(_: Request, exc: Exception) -> JSONResponse:
            return JSONResponse({"detail": str(exc)}, status_code=status)
        return handle

    app.add_exception_handler(JobNotFound, handler(404))
    app.add_exception_handler(UnsupportedAudioFormat, handler(415))
    app.add_exception_handler(InvalidStateTransition, handler(409))
    app.add_exception_handler(DomainError, handler(422))
    return app
