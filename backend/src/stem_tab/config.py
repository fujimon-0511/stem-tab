from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


@dataclass(frozen=True)
class Settings:
    """環境変数（STEM_TAB_*）から読む設定。"""

    data_dir: Path = Path("./data")
    repository: str = "file"  # file（ディスクに保存し、再起動後も残す） | memory
    separator: str = "passthrough"  # passthrough | demucs
    transcriber: str = "naive"  # naive | basic_pitch
    analyzer: str = "none"  # none | librosa
    bass_transcriber: str = "same"  # same（transcriber と同じ） | mono_bass
    lyrics: str = "none"  # none | whisper
    whisper_model: str = "medium"  # tiny / base / small / medium / large-v3
    demucs_model: str = "htdemucs_6s"
    device: str | None = None  # cpu | cuda（未指定なら Demucs が自動判定）
    workers: int = 1
    cors_origins: list[str] = field(default_factory=lambda: ["http://localhost:5173"])

    @classmethod
    def from_env(cls) -> Settings:
        env = os.environ.get
        return cls(
            data_dir=Path(env("STEM_TAB_DATA_DIR", "./data")),
            repository=env("STEM_TAB_REPOSITORY", "file"),
            separator=env("STEM_TAB_SEPARATOR", "passthrough"),
            transcriber=env("STEM_TAB_TRANSCRIBER", "naive"),
            analyzer=env("STEM_TAB_ANALYZER", "none"),
            bass_transcriber=env("STEM_TAB_BASS_TRANSCRIBER", "same"),
            lyrics=env("STEM_TAB_LYRICS", "none"),
            whisper_model=env("STEM_TAB_WHISPER_MODEL", "medium"),
            demucs_model=env("STEM_TAB_DEMUCS_MODEL", "htdemucs_6s"),
            device=env("STEM_TAB_DEVICE") or None,
            workers=int(env("STEM_TAB_WORKERS", "1")),
            cors_origins=_csv(env("STEM_TAB_CORS_ORIGINS", "http://localhost:5173")),
        )
