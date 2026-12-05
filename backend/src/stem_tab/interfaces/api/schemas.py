"""HTTP の入出力の形（pydantic）。ドメインのオブジェクトとはここで相互変換する。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from stem_tab.domain.job import Job, JobStatus, StemType
from stem_tab.domain.music import Instrument, Tuning, midi_to_name
from stem_tab.domain.services.tab_renderer import render_ascii
from stem_tab.domain.tablature import Tablature


class TuningOut(BaseModel):
    name: str
    strings: list[int] = Field(description="1 弦から順の開放弦の MIDI 番号")
    string_names: list[str] = Field(description="例: ['E4','B3','G3','D3','A2','E2']")
    max_fret: int

    @classmethod
    def of(cls, t: Tuning) -> TuningOut:
        return cls(name=t.name, strings=list(t.strings),
                   string_names=[midi_to_name(s) for s in t.strings], max_fret=t.max_fret)


class TuningIn(BaseModel):
    preset: str | None = Field(None, description="例: guitar-drop-d")
    strings: list[str] | None = Field(None, description="1 弦から順の音名。例: ['D4','A3','F3','C3','G2','C2']")
    max_fret: int = 22


class TabNoteOut(BaseModel):
    string: int
    fret: int
    start: float
    duration: float
    pitch: int


class TablatureOut(BaseModel):
    tuning: TuningOut
    tempo_bpm: float | None
    notes: list[TabNoteOut]
    unplayable_count: int
    ascii: str

    @classmethod
    def of(cls, tab: Tablature) -> TablatureOut:
        return cls(
            tuning=TuningOut.of(tab.tuning),
            tempo_bpm=tab.tempo_bpm,
            notes=[TabNoteOut(string=n.string, fret=n.fret, start=n.start,
                              duration=n.duration, pitch=n.pitch) for n in tab.notes],
            unplayable_count=len(tab.unplayable),
            ascii=render_ascii(tab),
        )


class AnalysisOut(BaseModel):
    tempo_bpm: float | None
    key: str | None


class JobOut(BaseModel):
    id: str
    source_filename: str
    instrument: Instrument
    status: JobStatus
    tuning: TuningOut
    stems: list[StemType]
    analysis: AnalysisOut | None
    transcribed_stem: StemType | None
    note_count: int
    tablature: TablatureOut | None
    error: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def of(cls, job: Job, include_tab: bool = True) -> JobOut:
        return cls(
            id=job.id,
            source_filename=job.source_filename,
            instrument=job.instrument,
            status=job.status,
            tuning=TuningOut.of(job.tuning),
            stems=list(job.stems),
            analysis=AnalysisOut(tempo_bpm=job.analysis.tempo_bpm, key=job.analysis.key)
            if job.analysis else None,
            transcribed_stem=job.transcribed_stem,
            note_count=len(job.notes),
            tablature=TablatureOut.of(job.tablature) if include_tab and job.tablature else None,
            error=job.error,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )


class CapabilitiesOut(BaseModel):
    separator: str
    transcriber: str
    analyzer: str
    instruments: list[Instrument]
    tuning_presets: dict[str, TuningOut]
