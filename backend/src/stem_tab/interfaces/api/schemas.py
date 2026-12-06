"""HTTP の入出力の形（pydantic）。ドメインのオブジェクトとはここで相互変換する。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from stem_tab.domain.analysis import AnalysisResult
from stem_tab.domain.job import Job, JobStatus, Part, StemType
from stem_tab.domain.music import Instrument, Sensitivity, Tuning, midi_to_name
from stem_tab.domain.services.beat_grid import BeatGrid
from stem_tab.domain.services.tab_renderer import render_ascii, song_duration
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
    def of(cls, tab: Tablature, analysis: AnalysisResult | None = None) -> TablatureOut:
        return cls(
            tuning=TuningOut.of(tab.tuning),
            tempo_bpm=tab.tempo_bpm,
            notes=[TabNoteOut(string=n.string, fret=n.fret, start=n.start,
                              duration=n.duration, pitch=n.pitch) for n in tab.notes],
            unplayable_count=len(tab.unplayable),
            ascii=render_ascii(tab, analysis),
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
    def of(cls, part: Part, include_detail: bool = True, analysis: AnalysisResult | None = None) -> PartOut:
        return cls(
            stem=part.stem,
            instrument=part.instrument,
            sensitivity=part.sensitivity,
            tuning=TuningOut.of(part.tuning) if part.tuning else None,
            note_count=len(part.notes),
            notes=[NoteOut(pitch=n.pitch, start=n.start, duration=n.duration) for n in part.notes]
            if include_detail and not part.has_tab else None,
            tablature=TablatureOut.of(part.tablature, analysis) if include_detail and part.tablature else None,
        )


class PartIn(BaseModel):
    """パートの設定変更。指定した項目だけ変える。"""

    preset: str | None = Field(None, description="チューニングのプリセット名。例: bass-4-standard")
    strings: list[str] | None = Field(None, description="1 弦から順の音名。例: ['G2','D2','A1','E1','B0']")
    max_fret: int = 22
    sensitivity: Sensitivity | None = None


class ChordOut(BaseModel):
    start: float
    end: float
    label: str


class LyricOut(BaseModel):
    start: float
    end: float
    text: str


class GridOut(BaseModel):
    """タブ譜の目盛り。拍と拍の間を subdivision 等分したものが 1 マス。"""

    beats: list[float] = Field(description="拍の時刻（秒）。最初は 0 秒以前の小節頭、最後は曲の終わり以降")
    bar_starts: list[int] = Field(description="小節頭になる拍の番号")
    subdivision: int

    @classmethod
    def of(cls, grid: BeatGrid) -> GridOut:
        return cls(beats=[round(b, 4) for b in grid.beats], bar_starts=list(grid.bar_starts),
                   subdivision=grid.subdivision)


class AnalysisOut(BaseModel):
    tempo_bpm: float | None
    key: str | None
    grid: GridOut
    chords: list[ChordOut]
    lyrics: list[LyricOut]

    @classmethod
    def of(cls, job: Job) -> AnalysisOut | None:
        a = job.analysis
        if a is None:
            return None
        duration = max([a.duration or 0.0] + [song_duration(p.tablature, a) for p in job.parts.values()
                                               if p.tablature] + [p.notes[-1].end for p in job.parts.values()
                                                                  if p.notes])
        return cls(
            tempo_bpm=a.tempo_bpm,
            key=a.key,
            grid=GridOut.of(BeatGrid.build(a, duration)),
            chords=[ChordOut(start=c.start, end=c.end, label=c.label) for c in a.chords],
            lyrics=[LyricOut(start=w.start, end=w.end, text=w.text) for w in a.lyrics],
        )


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
    can_reprocess: bool = Field(description="元音源が残っていて、再解析できるか")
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
            analysis=AnalysisOut.of(job) if include_detail else None,  # 一覧では重い中身を省く
            main_part=job.main_stem,
            parts=[PartOut.of(p, include_detail, job.analysis) for p in job.parts.values()],
            error=job.error,
            can_reprocess=job.is_finished and job.source is not None,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )


class CapabilitiesOut(BaseModel):
    separator: str
    transcriber: str
    analyzer: str
    bass_transcriber: str
    lyrics: str
    instruments: list[Instrument]
    sensitivities: list[Sensitivity]
    tuning_presets: dict[str, TuningOut]
