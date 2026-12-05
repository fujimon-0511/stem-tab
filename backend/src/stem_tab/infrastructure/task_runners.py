from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor


class ThreadPoolTaskRunner:
    """プロセス内のスレッドで実行する。AI 推論は重いので既定は 1 本ずつ。

    複数サーバーで分散したくなったら、Celery / RQ を使う TaskRunner を追加する。
    """

    def __init__(self, max_workers: int = 1) -> None:
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="stem-tab")

    def submit(self, fn: Callable[[], None]) -> None:
        self._executor.submit(fn)

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)


class InlineTaskRunner:
    """その場で実行する（CLI・テスト用）。"""

    def submit(self, fn: Callable[[], None]) -> None:
        fn()
