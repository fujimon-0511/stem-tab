"""アップロードされたファイルから、処理しやすい WAV を取り出す。"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


class FfmpegAudioConverter:
    """ffmpeg で音声だけを取り出し、44.1kHz・ステレオ・16bit の WAV にする。

    MP4 などの動画は映像を捨てて音声だけにする。mp3 や m4a も WAV にそろえておくと、
    あとの部品（パート分離・解析・簡易採譜）がすべて同じ形式を読めばよくなる。
    WAV はそのまま使う。
    """

    name = "ffmpeg"

    def to_wav(self, source: Path) -> Path:
        if source.suffix.lower() == ".wav":
            return source
        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg is None:
            raise RuntimeError(
                f"{source.suffix} を読むには ffmpeg が必要です。"
                "Ubuntu で sudo apt update && sudo apt install -y ffmpeg を実行してください（WAV なら不要です）"
            )
        target = source.with_name(f"{source.stem}.wav")
        # -vn: 映像を使わない / -map 0:a:0: 最初の音声トラックだけ
        cmd = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
               "-vn", "-map", "0:a:0", "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", str(target)]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            target.unlink(missing_ok=True)
            if "matches no streams" in result.stderr:
                raise RuntimeError("このファイルには音声が入っていません")
            raise RuntimeError(f"音声の取り出しに失敗しました:\n{result.stderr[-1000:]}")
        source.unlink()  # 動画などは大きいので、取り出したあとの元ファイルは消す
        return target
