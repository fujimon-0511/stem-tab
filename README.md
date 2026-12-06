# stem-tab

AI で楽曲を解析・パート分離し、最終的にギター／ベースのタブ譜へ変換するアプリケーション。

> **使い方は [操作マニュアル（docs/USER_GUIDE.md）](docs/USER_GUIDE.md) を見てください。**
> 起動は `start.cmd` をダブルクリックするだけです。できること・できないこと、Q&A もまとめています。

## 目標機能

| フェーズ | 機能 | 内容 |
|---|---|---|
| 1 | 音源アップロード | mp3 / wav / flac などのほか、mp4 などの動画も読み込み（音声だけを取り出す） |
| 2 | ステム分離 | ボーカル・ドラム・ベース・ギター・その他に分離 |
| 3 | 楽曲解析 | テンポ（BPM）、拍、キー、コード進行の推定 |
| 4 | 採譜 | 分離したパートから音高・発音タイミングを推定し MIDI 化 |
| 5 | タブ譜変換 | MIDI の音を弦・フレットに割り当て、タブ譜として表示・書き出し |
| 6 | 練習機能 | パートごとのミュート／ソロ、テンポ変更、キー変更、ループ再生 |

## 構成

```
stem-tab/
├── backend/    # Python + FastAPI — 音声処理・AI 推論（クリーンアーキテクチャ）
├── frontend/   # React + TypeScript + Vite — 再生ミキサー、タブ譜表示
└── docs/       # 設計ドキュメント
```

設計の考え方と差し替え方法は [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) を参照。

## 開発環境の準備

バックエンドは WSL (Ubuntu) で、フロントエンドは Windows / WSL どちらの Node.js でも動きます。

### バックエンド（WSL）

```bash
# 初回のみ: uv（Python とパッケージの管理ツール）を入れる
curl -LsSf https://astral.sh/uv/install.sh | sh

cd backend   # リポジトリを置いたフォルダの backend（例: cd "$(wslpath 'C:\path\to\stem-tab')/backend"）
# 仮想環境は WSL 側に置く（/mnt/c 上だと遅いため）
export UV_PROJECT_ENVIRONMENT=~/.venvs/stem-tab
uv sync                      # 軽量版（AI ライブラリなし）
uv run pytest                # テスト
uv run lint-imports          # 層の依存ルールのチェック
uv run uvicorn stem_tab.interfaces.api.main:app --reload --port 8000
```

AI モデルを使う場合（PyTorch は CPU 版、Basic Pitch は ONNX Runtime で動かす設定。
参考: GPU なし・16 コア CPU のパソコンで 3 分半の曲が約 2 分、30 秒の曲が約 20 秒。性能により変わります）:

```bash
sudo apt install ffmpeg      # mp3・mp4 などの読み込みに必要
uv sync --extra ai
export STEM_TAB_SEPARATOR=demucs STEM_TAB_TRANSCRIBER=basic_pitch STEM_TAB_ANALYZER=librosa
export STEM_TAB_BASS_TRANSCRIBER=mono_bass STEM_TAB_LYRICS=whisper
uv run uvicorn stem_tab.interfaces.api.main:app --port 8000
```

CLI でも試せます: `uv run stem-tab process song.wav --instrument guitar`

### フロントエンド

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173 （/api はバックエンドの 8000 番へ転送）
npm run dev:mock   # バックエンドなしで画面だけ確認
npm test           # テスト
npm run lint       # 層の依存ルールを含むチェック
```

## 現在の状況（MVP）

- [x] アップロード → パート分離 → テンポ・キー推定 → 採譜 → タブ譜、の一連の流れ
- [x] 運指推定（手の移動が少なくなる弦・フレットを自動選択）、チューニング変更
- [x] パートごとの採譜（ギター・5 弦ベースはタブ譜、歌・ピアノなどはピアノロール）、感度の切り替え
- [x] パートごとのミュート／ソロ／音量、再生速度変更、タブ譜クリックで頭出し
- [x] GuitarSet での精度評価と調整（採譜 F 値 0.77 → 0.81、運指 68.6% → 73.5%。[詳細](docs/USER_GUIDE.md#7-精度の目安)）
- [x] ジョブの永続化（解析結果を JSON で保存し、再起動後も一覧から開ける。再解析ボタン付き）
- [x] 拍・小節頭・コード進行の推定、歌詞の自動認識（タブ譜の上にコード、下に歌詞を同じ拍で表示）
- [x] ベース専用の採譜（単音の音程追跡 + 弾き直し検出。合成ベースで F 値 0.69〜0.77 → 0.92〜0.97）
- [ ] ループ再生、キー変更
- [ ] Guitar Pro / MusicXML への書き出し
