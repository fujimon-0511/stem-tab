"""HTTP の入出力の形（pydantic）。ドメインのオブジェクトとはここで相互変換する。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from stem_tab.domain.job import Job, JobStatus, Part, StemType
from stem_tab.domain.music import Instrument, Sensitivity, Tuning, midi_to_name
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


class NoteOut(BaseModel):
    pitch: int
    start: float
    duration: float


class PartOut(BaseModel):
    stem: StemType
    instrument: Instrument | None = Field(description="タブ譜にする楽器。None は音の一覧だけ")
    sensitivity: Sensitivity
    tuning: TuningOut | None
    note_count: int
    notes: list[NoteOut] | None = Field(description="タブ譜にしないパートの音（一覧表示用）")
    tablature: TablatureOut | None

    @classmethod
    def of(cls, part: Part, include_detail: bool = True) -> PartOut:
        return cls(
            stem=part.stem,
            instrument=part.instrument,
            sensitivity=part.sensitivity,
            tuning=TuningOut.of(part.tuning) if part.tuning else None,
            note_count=len(part.notes),
            notes=[NoteOut(pitch=n.pitch, start=n.start, duration=n.duration) for n in part.notes]
            if include_detail and not part.has_tab else None,
            tablature=TablatureOut.of(part.tablature) if include_detail and part.tablature else None,
        )


class PartIn(BaseModel):
    """パートの設定変更。指定した項目だけ変える。"""

    preset: str | None = Field(None, description="チューニングのプリセット名。例: bass-4-standard")
    strings: list[str] | None = Field(None, description="1 弦から順の音名。例: ['G2','D2','A1','E1','B0']")
    max_fret: int = 22
    sensitivity: Sensitivity | None = None


class AnalysisOut(BaseModel):
    tempo_bpm: float | None
    key: str | None


class JobOut(BaseModel):
    id: str
    source_filename: str
    instrument: Instrument
    status: JobStatus
    stems: list[StemType]
    analysis: AnalysisOut | None
    main_part: StemType | None = Field(description="最初に表示するパート")
    parts: list[PartOut]
    error: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def of(cls, job: Job, include_detail: bool = True) -> JobOut:
        return cls(
            id=job.id,
            source_filename=job.source_filename,
            instrument=job.instrument,
            status=job.status,
            stems=list(job.stems),
            analysis=AnalysisOut(tempo_bpm=job.analysis.tempo_bpm, key=job.analysis.key)
            if job.analysis else None,
            main_part=job.main_stem,
            parts=[PartOut.of(p, include_detail) for p in job.parts.values()],
            error=job.error,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )


class CapabilitiesOut(BaseModel):
    separator: str
    transcriber: str
    analyzer: str
    instruments: list[Instrument]
    sensitivities: list[Sensitivity]
    tuning_presets: dict[str, TuningOut]
