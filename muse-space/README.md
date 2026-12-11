# ARS 即時投票（Muse 空間版）

課堂即時投票系統：講者在 Muse 空間出題、投影，學生掃 QR code 用手機作答，
不用安裝 App、不用註冊帳號，講者也不用帶筆電跑伺服器。

## 來源與致謝（重要）

本專案的構想與功能設計來自 **Samson Chen** 的開源專案
**[simple-ars](https://github.com/samsonchen/simple-ars)**
（官網：https://samsonchen.github.io/simple-ars/zh-tw/ ，MIT 授權）。

simple-ars 原版是在講者筆電上執行、透過 Cloudflare Quick Tunnel 讓學生手機連入。
本專案是受 simple-ars 啟發的**重新實作**，把架構搬到 Muse 空間 + Google Apps Script，
讓講者不必帶筆電。功能對照（選擇題投票、文字雲、測驗題、排行榜、代碼加入、
限時作答、結果 CSV）皆源自 simple-ars 的設計。

- 原作者：Samson Chen（https://github.com/samsonchen）
- 原專案：simple-ars，MIT License，Copyright (c) 2026 Samson Chen
- 原版授權全文見 [LICENSE-simple-ars](LICENSE-simple-ars)

謝謝 Samson 把這麼好用的教學工具開源出來。

## 系統架構

```
講者（Muse 空間）                學生手機（掃 QR）
┌──────────────────┐   推送題目狀態   ┌────────────────────┐
│ ARS 即時投票空間   │ ─────────────▶ │ Google Apps Script  │
│ - 題目組管理       │   POST admin   │ 公開投票頁           │
│ - 講者投影畫面     │ ◀───────────── │ - 輸入姓名作答       │
│ - 統計/排行榜      │   GET results  │ - 正確答案/分數/答對率│
└──────────────────┘                └─────────┬──────────┘
                                              │ 寫入
                                    ┌─────────▼──────────┐
                                    │ Google 試算表       │
                                    │ state / votes 分頁  │
                                    └────────────────────┘
```

為什麼這樣拆：Muse 空間的互動 App 不能公開給外人存取，
所以學生投票入口放在 Google Apps Script 公開網頁程式，
票寫進 Google 試算表，講者畫面每 2.5 秒讀回來合併計算。

## 功能

- 題目組：選擇題、開放式文字題（文字雲）、測驗題（設正確答案）、排行榜題
- 先不公布結果、限時作答、快問快答／搶答
- 講者投影畫面：即時長條圖、各選項百分比、答對率、平均作答時間、排行榜
- 學生頁：掃 QR 加入、輸入姓名、停題後顯示正確答案與個人分數/答對率
- 答案只在停止投票後才送到學生頁，投票中不洩題
- 結果下載 CSV

## 部署步驟

### 1. Google 試算表 + Apps Script 後端
1. 建一個 Google 試算表，記下試算表 ID（網址 /d/ 後面那段）。
2. 到 script.google.com 建新專案，把 `apps-script/Code.gs` 和
   `apps-script/Audience.html` 貼進去。
3. 把 Code.gs 裡的 `SHEET_ID` 改成你的試算表 ID，
   `ADMIN_KEY` 改成你自己的金鑰。
4. 部署 → 新增部署作業 → 網頁應用程式 → 執行身分「我」、存取權「所有人」。
5. 記下部署網址（https://script.google.com/macros/s/.../exec）。

### 2. Muse 空間（講者端）
在 Muse 建立 ARS 空間，請 Muse 把場次狀態推送到上面的部署網址
（POST `{"action":"admin","key":"你的ADMIN_KEY","state":{...}}`），
並從 `?action=results` 讀回公開票合併統計。
首頁與投影畫面放部署網址的 QR code 給學生掃。

## 檔案說明

- `apps-script/Code.gs` — 後端：狀態推送、收票、結果查詢
- `apps-script/Audience.html` — 學生投票頁（姓名、作答、答案揭曉、分數）
- `apps-script/appsscript.json` — Apps Script 專案設定
- `docs/架構說明.md` — 設計筆記與踩過的坑

## 授權

本專案程式碼以 MIT 授權釋出。simple-ars 原專案同為 MIT，
版權屬 Samson Chen，見 LICENSE-simple-ars。
