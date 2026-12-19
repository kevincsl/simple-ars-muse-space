# ARS 即時投票（Muse Space 版）

這是 [Samson Chen](https://github.com/samsonchen) 的開源專案
[simple-ars](https://github.com/samsonchen/simple-ars) 的 Muse Space 適配版：
老師不用帶筆電，在 Muse Space 裡管理題目組、用 AI 產生題目、一鍵開課；
學生掃 QR code 或開連結，用手機瀏覽器投票，不需要 Muse 帳號。

目前對應 **simple-ars 2.0.0**。

## 現行功能

- 繁體中文（台灣用語）Space 介面；題目組預設 `zh-TW`、具名模式
- 單選、複選（`multiple: true`）、文字題、排行榜、資訊頁
- 文字題可設定每人多則答案，以及文字雲或答案列表（`word_cloud: false`）
- 計時支援手動開始、限時、快速題、速度回合，以及
  「到題即開放、不限時」`time_limit: [0, 0]` / `[R, 0]`
- AI 審核（`ai_moderation`）同時處理姓名與文字答案
- 舊 YAML 的 `name_check`、`select: many` 匯入時自動遷移並顯示警告
- 題目組以 simple-ars YAML／ZIP 匯入匯出，不使用 JSON 題目格式
- AI 出題、文字雲分組、AI 審核與結案摘要使用 Muse 自己的 AI，
  不需要外部 API key
- Cloudflare named tunnel 固定 HTTPS 網址；沒有固定網址時也可使用
  Cloudflare Quick Tunnel
- 結束課堂後產生結案報告與結果壓縮檔；沒有投票紀錄時只送結果檔，
  不產生空白 PDF

## 目錄

- `backend/`：現行後端參考程式
  - `relay.py`：Space 與 simple-ars 之間的本機 relay，負責題目組
    YAML／ZIP 轉換、圖片資產、開課與狀態
  - `tunnel_session.py`、`launch_tunnel.py`：開課、tunnel 連結檢查、
    結束與報告打包
  - `muse_ai_bridge.py`：simple-ars AI 呼叫與 Muse AI 之間的橋接
  - `cf_tunnel.py`、`proxy_connect.py`：Cloudflare named tunnel 與
    Muse VM 網路環境所需的連線輔助
  - `*.service`：systemd 服務範本；使用前把 `/home/USER` 改成實際路徑
- `hooks/`：Muse hooks 腳本與說明，處理開課請求、AI 出題、AI 橋接、
  結案檔案傳送與 relay 健康修復
- `docs/架構說明.md`：現行架構與資料流
- `tests/`：relay 2.0.0 欄位 round-trip 測試

Space 本身的互動介面是在 Muse 裡建立的 web artifact，不在本目錄；
完整建置規格與提示詞在上游的
[`docs/muse-space/`](../docs/muse-space/README.md)。

## 安全與隱私

- 本目錄不含題目組、學生資料、課堂紀錄、tunnel 憑證、API key、
  presenter key 或個人聊天室 ID。
- Cloudflare tunnel 憑證只放在執行環境的 `~/.cloudflared/`，
  不要 commit 到 Git。
- presenter key 由 simple-ars 每場產生或由執行環境設定，
  Space 不顯示也不儲存。
- 固定網址只是門牌；relay、simple-ars 與 `cloudflared` 仍必須在
  Muse VM 中運行，健康檢查與自動修復不可省略。

## 致謝

核心投票引擎、題目格式與 Muse Space 參考架構來自 Samson Chen 的
simple-ars。這個 fork 保留原專案授權與 README，並在 `muse-space/`
記錄繁體中文教學使用情境下的現行適配。
