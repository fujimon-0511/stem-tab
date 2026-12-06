# アーキテクチャ

## 方針

- **クリーンアーキテクチャ（ポート＆アダプタ）** を採用し、AI モデル・Web フレームワーク・保存先を
  「差し替え可能な部品」として扱う。
- **DDD の考え方** で、音楽の概念（音高・チューニング・タブ譜・解析ジョブ）をドメイン層に集約する。
  ドメイン層は外部ライブラリに一切依存しない。
- 依存の向きは常に **外側 → 内側**。内側の層は外側の層を知らない。

```
┌───────────────────────────────────────────────┐
│ interfaces      FastAPI / CLI（入出力の変換だけ）   │
│ ┌───────────────────────────────────────────┐ │
│ │ infrastructure  Demucs / Basic Pitch /      │ │
│ │                 librosa / 保存先 / 実行方式   │ │
│ │ ┌───────────────────────────────────────┐ │ │
│ │ │ application  ユースケース + ポート(interface) │ │ │
│ │ │ ┌───────────────────────────────────┐ │ │ │
│ │ │ │ domain  音楽モデル・運指アルゴリズム   │ │ │ │
│ │ │ └───────────────────────────────────┘ │ │ │
│ │ └───────────────────────────────────────┘ │ │
│ └───────────────────────────────────────────┘ │
└───────────────────────────────────────────────┘
```

> 図では infrastructure を interfaces の内側に描いているが、両者は同じ「外側」。
> どちらも application のポートに依存し、互いには依存しない。組み立ては `container.py`（Composition Root）だけが行う。

## 処理パイプライン

```
音源アップロード
  └─▶ AudioConverter  動画・mp3 などから WAV を取り出す (ffmpeg)
  └─▶ StemSeparator   パート分離        (Demucs / Passthrough)
        └─▶ AudioAnalyzer テンポ・拍・小節頭・キー・コード (librosa / なし)
        └─▶ LyricsTranscriber 歌詞と歌う時刻 (Whisper / なし)
        └─▶ Transcriber   音声 → ノート列  (Basic Pitch / ベース専用 mono_bass / 簡易ピッチ検出)
              └─▶ FingeringService  ノート → 弦・フレット（ドメインサービス）
                    └─▶ Tablature + BeatGrid（検出した拍から作る 16 分音符の目盛り）
                          → ASCII / JSON で出力、フロントでコード・歌詞と一緒に描画

※ 分離のあとの解析・歌詞・各パートの採譜は、互いの結果を使わないので ProcessJob が
  スレッドで同時に実行する（既定 3 本）。job への記録はメインのスレッドだけで行う。
```

各矢印の左側は **ポート（Protocol）** で、右側の括弧内が **アダプタ（実装）**。
アダプタは環境変数で切り替える（下表）。

## バックエンド（`backend/`, Python + FastAPI）

```
src/stem_tab/
├── domain/                 # 依存ゼロ。純粋な Python
│   ├── music.py            # Note, Tuning, Instrument
│   ├── tablature.py        # TabNote, Tablature
│   ├── job.py              # Job 集約（状態遷移のルールを持つ）
│   └── services/
│       ├── fingering.py    # 運指推定（動的計画法）
│       ├── beat_grid.py    # 拍の時刻 → タブ譜の目盛り（16 分音符のマス・小節）
│       └── tab_renderer.py # ASCII タブ譜生成
├── application/
│   ├── ports.py            # StemSeparator, Transcriber, ... の Protocol
│   └── use_cases.py        # SubmitJob, ProcessJob, GetJob, UpdatePart（パートのチューニング・感度の変更）
├── infrastructure/         # ポートの実装（AI・保存・実行方式）
├── interfaces/
│   ├── api/                # FastAPI ルーター・スキーマ
│   └── cli.py              # コマンドライン
├── config.py               # 環境変数 → 設定
└── container.py            # どのアダプタを使うかを決める唯一の場所
```

層の依存ルールは `import-linter` で自動チェックする（`uv run lint-imports`）。

### 差し替えポイント

| ポート | 環境変数 | 選択肢 | 既定値 |
|---|---|---|---|
| StemSeparator | `STEM_TAB_SEPARATOR` | `passthrough`（分離しない）, `demucs` | `passthrough` |
| Transcriber | `STEM_TAB_TRANSCRIBER` | `naive`（numpy の単音ピッチ検出）, `basic_pitch` | `naive` |
| AudioAnalyzer | `STEM_TAB_ANALYZER` | `none`, `librosa` | `none` |
| Transcriber（ベースパートだけ） | `STEM_TAB_BASS_TRANSCRIBER` | `same`（上と同じ）, `mono_bass` | `same` |
| LyricsTranscriber | `STEM_TAB_LYRICS` | `none`, `whisper`（モデルは `STEM_TAB_WHISPER_MODEL`、既定 `medium`） | `none` |
| JobRepository | `STEM_TAB_REPOSITORY` | `file`（`{data_dir}/jobs/{id}/job.json` に保存。再起動後も残る）, `memory` | `file` |
| AudioConverter | — | `FfmpegAudioConverter`（動画・mp3 などから WAV を取り出す） | — |
| TaskRunner | — | スレッドプール | — |

既定値は AI ライブラリなしで動く軽量版。`uv sync --extra ai` で AI ライブラリを入れて環境変数を切り替えると本番相当になる。
新しいモデルを試すときは、`infrastructure/` にアダプタを1つ追加して `container.py` に登録するだけでよい。

### 将来の差し替え例

- Web フレームワーク変更（FastAPI → 別のもの）: `interfaces/` だけを書き換える
- ジョブ実行を Celery / RQ に: `TaskRunner` の実装を追加
- 保存先を DB / S3 に: `JobRepository` / `FileStorage` の実装を追加
- 処理の一部を Rust 化: 該当ポートの実装を Rust 拡張で書く

## フロントエンド（`frontend/`, React + TypeScript + Vite）

バックエンドと同じ考え方で層を分ける。

```
src/
├── domain/          # 型と純粋関数（React も fetch も使わない）
├── application/     # ポート（JobGateway）とユースケース
├── infrastructure/  # ポートの実装（HTTP / モック）
├── presentation/    # React コンポーネントとフック
└── di/container.ts  # どの実装を使うかを決める唯一の場所
```

- `VITE_API_MODE=mock` にするとバックエンドなしで画面を確認できる（`MockJobGateway`）。
- 層の依存ルールは ESLint の `no-restricted-imports` でチェックする。
- タブ譜表示は `TabView` コンポーネントに閉じ込めてあり、alphaTab などへの置き換えはここだけで済む。

## 今後の課題

- 運指推定の精度改善（奏法・ポジション移動の好み、カポ）
- ジョブの保存先を SQLite などにする（今は 1 曲 1 つの JSON ファイル。曲数が数千を超えたら検討）
- GPU サーバーでの推論、ジョブキュー化
- 著作権のある楽曲を扱うため、アップロード音源の保存期間・共有の扱いを決める
- 利用するモデル・ライブラリのライセンス確認（Demucs: MIT, Basic Pitch: Apache-2.0）
