# beat-cut

曲の拍に合わせて画像を切り替える動画を作る、ローカルで動かす Web アプリです。
画面は Vue + Vite + TypeScript、サーバーは Python で作ります。

## いまできること

- 拍の時刻と区間の指定から、どの画像を何フレーム出すかの表（カット表）を計算する（`src/core/cutTable.ts`）
- 曲のファイルから拍の時刻を検出する（`server/`。`POST /api/beats`、[librosa](https://librosa.org/) を使用）

## これから

- 画像と区間を指定する画面
- FFmpeg での動画の書き出し

## 必要なもの

- Node.js
- [uv](https://docs.astral.sh/uv/)（Python のサーバー用。Python 本体は uv が用意する）
- FFmpeg（動画の書き出し用。これから）

## 使い方

```bash
npm install
npm run server   # 拍の検出サーバーを 127.0.0.1:8765 で起動する
npm run verify   # Prettier のチェック、ESLint、型チェック、テスト（画面とサーバーの両方）
```

サーバーは `127.0.0.1` だけで待ち受け、許可した Origin（既定は `http://localhost:5173` と `http://127.0.0.1:5173`）以外のリクエストを 403 で断ります。WAV・MP3 などを読めます（m4a は読めません）。
