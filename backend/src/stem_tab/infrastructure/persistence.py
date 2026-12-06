from __future__ import annotations

import copy
import json
import logging
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO

from stem_tab.domain.job import Job
from stem_tab.domain.music import Instrument, Tuning
from stem_tab.infrastructure.job_codec import job_from_dict, job_to_dict

logger = logging.getLogger(__name__)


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


class FileJobRepository(InMemoryJobRepository):
    """ジョブを {base_dir}/jobs/{id}/job.json に保存する。サーバーを再起動しても残る。

    読み書きの速さのため、メモリにも同じものを持つ。起動時にディスクから読み込む。
    """

    FILE = "job.json"

    def __init__(self, base_dir: Path) -> None:
        super().__init__()
        self.jobs_dir = base_dir.resolve() / "jobs"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        for path in sorted(self.jobs_dir.glob(f"*/{self.FILE}")):
            try:
                job = job_from_dict(json.loads(path.read_text(encoding="utf-8")))
            except Exception:  # 壊れた 1 件のせいで起動できなくならないようにする
                logger.exception("ジョブを読み込めませんでした: %s", path)
                continue
            self._jobs[job.id] = job
        self._import_legacy()

    def save(self, job: Job) -> None:
        with self._lock:
            self._jobs[job.id] = copy.deepcopy(job)
            target = self.jobs_dir / job.id / self.FILE
            target.parent.mkdir(parents=True, exist_ok=True)
            # 書きかけのファイルが残らないよう、別名で書いてから置き換える
            tmp = target.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(job_to_dict(job), ensure_ascii=False), encoding="utf-8")
            tmp.replace(target)

    def _import_legacy(self) -> None:
        """保存機能ができる前に解析した曲（元音源だけ残っている）を一覧に出す。

        曲名や設定は残っていないので、「再解析」で作り直してもらう。
        """
        for job_dir in self.jobs_dir.iterdir():
            if not job_dir.is_dir() or job_dir.name in self._jobs or (job_dir / self.FILE).exists():
                continue
            sources = [p for p in job_dir.glob("source.*") if p.is_file()]
            if not sources:
                continue
            source = sources[0]
            job = Job(id=job_dir.name, source_filename=f"（曲名不明）{source.name}",
                      instrument=Instrument.GUITAR, tuning=Tuning.standard(Instrument.GUITAR),
                      source=source.relative_to(self.jobs_dir.parent).as_posix(),
                      created_at=datetime.fromtimestamp(source.stat().st_mtime, timezone.utc))
            job.fail("以前のバージョンで解析した曲です。「再解析」を押すと表示できます")
            self.save(job)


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
