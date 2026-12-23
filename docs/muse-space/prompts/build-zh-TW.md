# 建置提示詞 — ARS 即時投票（中文介面）

把下面文字框整段複製（可用文字框右上角的複製按鈕），貼到你的
Muse 主聊天室。它會請 Muse 為你建置 ARS 即時投票 space：把
Simple-ARS 主控台以 hosted mode 放進 Muse，建好就能上第一堂課。

```text
請依照 Simple-ARS 的 Muse 建置程序，從零開始為我建置 ARS
即時投票 space。

1. 把 `https://github.com/samsonchen/simple-ars` clone 到
   `~/workspace/ars-muse-space/simple-ars`。
2. 閱讀 clone 裡的 `docs/muse-space/build-procedure.md` 並逐步
   照做；同時閱讀 `docs/for-ai-agents.md` 裡「The console for
   agents」與「Hosted mode」兩節——那份文件是主控台行為的規格，
   建置程序負責 Muse 這邊的選擇。參考程式從
   `docs/muse-space/reference/` 複製，不要自己重寫一份。
   （這兩份文件是英文的，請照英文原文執行；但所有給我看的
   介面與訊息都要是中文，見下。）

我的選擇：

- **介面語言：繁體中文（台灣用語）。** `settings.json` 種子
  `ui_language: "zh-TW"`，space 名稱「ARS 即時投票」。主控台
  介面、host 端訊息（toast、覆蓋提示、權限提醒）、以及你給我
  的報告，全部只用繁體中文一種語言，不要中英並列。角色用語
  用「講者／聽眾」（講者頁、聽眾加入），不要用「演講者／
  觀眾」等其他說法。
- **Tunnel：先用 Pinggy Free。** 不需要帳號、不需要權杖。我知道
  免費 tunnel 開課時可能出現 Muse 權限卡，而且在手機上可能
  靜默等待；交接時請提醒我第一次真的開課才是 live 測試，
  也不要保證權限卡不會再出現。Pinggy Pro 或 named tunnel 等我開口再說。
- **AI：就用 Muse 本身**，透過本機 AI bridge。不用外部 AI
  服務，也不需要我提供 API key。永遠不要叫我把密碼、權杖或
  金鑰貼到聊天室。

程序裡我特別要求守住的約束：

- core 與 console 都要**從 clone 以 editable 方式安裝**
  （`pip install -e ./simple-ars ./simple-ars/console`），
  絕不要從 PyPI `pip install simple-ars`。範例題組與 AI 出題
  規則都靠這個。
- 在主控台第一次啟動**之前**先種好 `settings.json` 與 `.env`，
  內容照程序規定（agent mode 開啟、AI 指向 bridge、allowed
  tunnels 為 `named`/`pinggy`/`pinggy-pro`、不下載
  cloudflared、不檢查更新；`.env` 權限 0600，只放 AI bridge
  的鍵——不放外部金鑰、不放 Pinggy 權杖）。
- **主控台只能用 `start_console.sh` 由 agent 啟動，絕不能用
  systemd**——它必須繼承 VM 的 egress proxy，並使用程序規定
  的乾淨 `NO_PROXY` 與絕對路徑 `--data-dir`。systemd 只給
  shim（8100）與 AI bridge（8200）。
- 建立四個 hooks（health 60 秒、wake 5 秒、AI bridge 5 秒、
  send-files 5 秒），讓 space 在閒置一週或 VM 被換掉後能
  自我修復，檔案也能送到這個主聊天室。
- space 顯示的是**主控台自己的頁面，bundle 逐位元組相同**，
  外加參考程式的 `host.js` 與兩個 actions。不要重做主控台
  畫面，也不要修改 bundle 檔案。
- **建置期間不要做任何連線測試**——目標是零張權限卡。不要
  開課、不要啟動 tunnel、不要跑 gate／公開連結檢查，也不要
  探測 Pinggy、Cloudflare 或任何公開網址。AI 也不要做外部
  連線測試；AI 檢查只限本機 bridge。唯一可能出現的權限卡是
  無可避免的安裝／系統類（clone/安裝、systemd units、hooks、
  建 space）——每一張出現前先告訴我，並提醒我核准提供的
  最寬 scope。
- **只做本機驗證**（localhost 三個 healthz、`api_version`
  為 1、`version.json` 相符、hosted Settings 隱藏項目、種子／
  題組／範例狀態、本機 AI bridge 檢查、saveFile 把本機檔案
  送到這個聊天室、space audit）。我第一次真的開課才是 live
  測試：開課 gate、公開連結投票、手機講者頁提示、權限提醒、
  停止後報告/zip，在那之前都是**未驗證**——交接報告要逐項
  點名，並附上免費 Pinggy 權限卡的提醒。每一項都要誠實
  標示通過／失敗／**未驗證**。
- **乾淨交接**：完成時題組數量為零——清掉你測試用的題組、
  課程紀錄與匯出檔，不要預先加入範例題組（主控台歡迎畫面
  會提供範例卡，我自己加），tunnel 留在 Pinggy Free，
  沒有課程在進行中。

請安裝最新版本（core ≥ 2.2.5、console ≥ 1.9.4），並照程序
驗證版本與 `api_version` 為 1。除此之外用程序的預設值並告訴我
你選了什麼；只有真的需要我做決定時才問我。

最後給我程序規定的交接報告：版本、驗證清單結果（未驗證的
項目要逐項點名）、建置過程出現幾張權限卡（目標：零張）、
以及乾淨交接的確認。報告用繁體中文。
```
