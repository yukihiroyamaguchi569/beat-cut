# beat-cut

曲の拍に合わせて画像を切り替える動画を作る、ローカルで動かす Web アプリです。
画面は Vue + Vite + TypeScript、サーバーは Python で作ります。

## いまできること

- 拍の時刻と区間の指定から、どの画像を何フレーム出すかの表（カット表）を計算する（`src/core/cutTable.ts`）

## これから

- 曲の拍の検出（Python のサーバー）
- 画像と区間を指定する画面
- FFmpeg での動画の書き出し

## 必要なもの

- Node.js
- uv（Python のサーバー用。これから）
- FFmpeg（動画の書き出し用。これから）

## 使い方

```bash
npm install
npm run verify   # Prettier のチェック、ESLint、型チェック、テスト
```
