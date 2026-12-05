"""ポート: アプリケーションが外部に求める機能の約束事。

実装は infrastructure 層に置き、container.py で組み合わせる。
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO, Protocol

from stem_tab.domain.analysis import AnalysisResult
from stem_tab.domain.job import Job, StemType
from stem_tab.domain.music import Note, Sensitivity


class StemSeparator(Protocol):
    """音源をパート（ステム）ごとの音声ファイルに分ける。"""

    name: str

    def separate(self, audio: Path, output_dir: Path) -> dict[StemType, Path]: ...


class Transcriber(Protocol):
    """音声ファイルからノート列を取り出す（採譜）。"""

    name: str

    def transcribe(self, audio: Path, pitch_range: tuple[int, int] | None = None,
                   sensitivity: Sensitivity = Sensitivity.NORMAL) -> list[Note]:
        """pitch_range: (最低音, 最高音) の MIDI 番号。楽器の音域外の音を拾わないために使う。

        同じ音声で sensitivity だけ変えて呼び直すことがあるため、
        重い推論の結果は実装側で使い回してよい。
        """
        ...


class AudioAnalyzer(Protocol):
    """テンポ・キーなど楽曲全体の特徴を推定する。"""

    name: str

    def analyze(self, audio: Path) -> AnalysisResult: ...


class JobRepository(Protocol):
    def save(self, job: Job) -> None: ...

    def get(self, job_id: str) -> Job | None: ...

    def list(self) -> list[Job]: ...


class FileStorage(Protocol):
    """ジョブごとのファイル置き場。保存キー ⇔ 実ファイルの対応を管理する。"""

    def save_upload(self, job_id: str, filename: str, data: BinaryIO) -> str: ...

    def path_of(self, key: str) -> Path: ...

    def key_of(self, path: Path) -> str: ...

    def work_dir(self, job_id: str) -> Path: ...


class TaskRunner(Protocol):
    """重い処理を実行する仕組み（スレッド・ジョブキューなど）。"""

    def submit(self, fn: Callable[[], None]) -> None: ...
