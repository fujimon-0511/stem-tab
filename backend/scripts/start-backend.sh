#!/usr/bin/env bash
# stem-tab のバックエンドを起動する（WSL の Ubuntu で実行）
#
#   bash backend/scripts/start-backend.sh        # AI モデルを使う（既定）
#   bash backend/scripts/start-backend.sh light  # AI なしの軽量版（動作確認用）
set -euo pipefail
cd "$(dirname "$0")/.."

UV="$(command -v uv || echo "$HOME/.local/bin/uv")"
if [ ! -x "$UV" ]; then
  echo "uv が見つかりません。先に次を実行してください:"
  echo "  curl -LsSf https://astral.sh/uv/install.sh | sh"
  exit 1
fi

# 仮想環境とデータは WSL 側に置く（Windows 側のフォルダだと遅いため）
export UV_PROJECT_ENVIRONMENT="${UV_PROJECT_ENVIRONMENT:-$HOME/.venvs/stem-tab}"
export STEM_TAB_DATA_DIR="${STEM_TAB_DATA_DIR:-$HOME/stem-tab-data}"

MODE="${1:-ai}"
if [ "$MODE" = "light" ]; then
  # --inexact: 入っている AI ライブラリを消さない
  "$UV" sync --inexact
  export STEM_TAB_SEPARATOR=passthrough STEM_TAB_TRANSCRIBER=naive STEM_TAB_ANALYZER=none
else
  if ! command -v ffmpeg >/dev/null; then
    echo "注意: ffmpeg が入っていないため mp3 / m4a などが読めません（WAV は使えます）"
    echo "      入れるには: sudo apt update && sudo apt install -y ffmpeg"
  fi
  "$UV" sync --extra ai
  export STEM_TAB_SEPARATOR=demucs STEM_TAB_TRANSCRIBER=basic_pitch STEM_TAB_ANALYZER=librosa
  # ベースは単音に強い専用の採譜、歌詞は Whisper で認識する（STEM_TAB_LYRICS=none で無効）
  export STEM_TAB_BASS_TRANSCRIBER="${STEM_TAB_BASS_TRANSCRIBER:-mono_bass}"
  export STEM_TAB_LYRICS="${STEM_TAB_LYRICS:-whisper}"
fi

echo
echo "=== stem-tab バックエンド（$MODE モード）==="
echo "  API:       http://localhost:8000/docs"
echo "  データ保存先: $STEM_TAB_DATA_DIR"
echo "  止めるとき:   Ctrl + C"
echo
exec "$UV" run --no-sync uvicorn stem_tab.interfaces.api.main:app --host 127.0.0.1 --port 8000
