from __future__ import annotations

import copy
import shutil
import threading
from pathlib import Path
from typing import BinaryIO

from stem_tab.domain.job import Job


class InMemoryJobRepository:
    """メモリ上の保存。サーバーを再起動すると消える。

    取り出したオブジェクトを書き換えても保存しない限り反映されないよう、
    DB と同じ振る舞いになるようにコピーを返す。
    """

    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def save(self, job: Job) -> None:
        with self._lock:
            self._jobs[job.id] = copy.deepcopy(job)

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return copy.deepcopy(job) if job else None

    def list(self) -> list[Job]:
        with self._lock:
            return [copy.deepcopy(j) for j in self._jobs.values()]


class LocalFileStorage:
    """ローカルディスクに保存する。キーは base_dir からの相対パス。"""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir.resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def work_dir(self, job_id: str) -> Path:
        path = self.base_dir / "jobs" / job_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def save_upload(self, job_id: str, filename: str, data: BinaryIO) -> str:
        # 利用者が付けたファイル名はパスに使わない（拡張子だけ使う）
        target = self.work_dir(job_id) / f"source{Path(filename).suffix.lower()}"
        with target.open("wb") as f:
            shutil.copyfileobj(data, f)
        return self.key_of(target)

    def path_of(self, key: str) -> Path:
        path = (self.base_dir / key).resolve()
        if not path.is_relative_to(self.base_dir):
            raise ValueError(f"不正なキーです: {key}")
        return path

    def key_of(self, path: Path) -> str:
        return path.resolve().relative_to(self.base_dir).as_posix()
