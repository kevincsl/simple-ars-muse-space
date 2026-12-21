# 建立 Simple-ARS on Muse Space（繁體中文版）

把下面整段貼到你的 Muse 對話裡即可：

---

```text
請幫我建立「Simple-ARS on Muse Space」：把 simple-ars 即時投票系統完整架在 Muse space 裡，讓我能在 space 裡出題、用 AI 產生題目組、一鍵開課讓聽眾用手機投票，並在結束後自動收到結案報告。

建置文件在 simple-ars repo 裡（文件是英文的，這沒問題）：
https://github.com/samsonchen/simple-ars/tree/main/docs/muse-space

請先完整閱讀該目錄下的 README.md、architecture.md、specification.md、build-procedure.md，以及 reference/ 裡的參考程式碼，然後依照 build-procedure.md 的階段一步步建置，每個階段都做完該階段的驗證清單再繼續。reference/ 是已驗證可行的基準實作，請以它為基礎複製與調整；如果 Muse 平台現在已有更好的原生做法（例如檔案下載、tunnel、hook 機制有變化），請依 build-procedure.md 的 future-proofing 原則改用原生做法，但保持 specification.md 的介面契約，並告訴我你改了什麼。

語言要求：
- space 的介面（UI）全部使用繁體中文（台灣用語），包含按鈕、面板、提示與錯誤訊息。
- 跟我溝通也請用繁體中文。
- 題目組預設語言 zh-TW、具名模式；不要預建範例題目組——交接時留 0 組題目組，讓詢問是否加入範例的歡迎卡成為老師第一眼看到的畫面。

其他要求：
- 執行 clone 下來的 simple-ars 引擎與 tunnel（包含端到端測試開課）是我要求的建置內容的一部分。建置期間可能出現核准卡片——請把需要權限的步驟集中在開頭的一小段時間內，我只需要在那段時間在場；整個系統建好並自行測試完，最後最多請我用手機測一次；如果卡片逾時，請告訴我哪一項測試未驗證，不要宣稱已通過。
- AI 文字雲分組、姓名與文字答案的 AI 審核、結案報告摘要都用 Muse 自己的 AI（文件裡的 bridge 做法），不要要求我提供任何外部 API key。
- 不要把任何密碼、token 或金鑰要求我貼在對話裡；真的需要時請用安全輸入方式。
- 只有真的需要我做選擇時才問我，其他用文件裡的預設值，並告訴我你選了什麼。
- 使用 simple-ars 2.0.0（選擇題複選與文字題每人多則：`multiple: true`，適用時加清單 answer；文字答案列表：`word_cloud: false`；不限時作答 `time_limit: [0, 0]`／`[R, 0]`；資訊頁：type page，text 與 image 二選一；題數不計排行榜與資訊頁；一律稱聽眾，不稱 guest／學生——連結標籤「聽眾連結」；無題目組時顯示歡迎卡，詢問是否加入範例題目組——加入範例／暫時不要／不要再問，依 specification.md）（simple-ars 不在 PyPI 上；一律從 git clone 安裝，不要 `pip install simple-ars`）。題目組只用 simple-ars 原生格式匯入／匯出（不要 JSON 匯入／匯出）：沒有圖片／logo 時是純 YAML，有圖片／logo 時是完全依照上游版式的 zip bundle（根目錄 `<stem>.yaml` + `figures/<stem>/...` + `logos/...`，不要加 Muse manifest）。匯入接受 `.yaml` 或 `.zip`；純 YAML 參照到缺少的圖片時，必須清楚報錯並列出缺少的檔案。space 主頁即時顯示 relay 回報的 simple-ars 核心版本（GET /version，不要寫死）。space 需要 AI 審核核取方塊（`aiModeration` → YAML `ai_moderation`，同時審核姓名與文字答案；學校老師預設關閉，simple-ars 預設開啟；匯入時 YAML 未寫 `ai_moderation` 視為 true 保留，舊 YAML 遷移並顯示警告，匯出只明確寫新欄位）、`multiple` 與 `wordCloud` 題目控制、不限時作答控制、數學模式開關（`math: true` LaTeX 題目組）、題目／選項圖片上傳（含縮圖）與主題 logo。結案報告一律傳到我的主聊天室，space 按鈕請寫「傳到主聊天室」（題目組傳到主聊天室時，依情況附 YAML 或 ZIP）。
- 發布講者／聽眾連結之前，tunnel 啟動程式必須先透過公開 tunnel URL 執行連結把關（link gate），使用引擎的固定 self-test 合約（simple-ars docs/for-ai-agents.md）：GET /api/healthz → 200 {"ok": true, "version": ...}，且 POST /api/echo 帶每次新產生的隨機 nonce → 回傳相同 nonce；不要抓取／解析聽眾頁面 HTML。重試／重建 tunnel 最多 3 次、90 秒內；診斷模式 ok／no_post（GET 通、POST echo 失敗）／none；舊版引擎（≤1.5.0）退回純文字 GET /healthz "ok"（POST 未驗證）。通過才發布連結，失敗則在 space 顯示錯誤與 link gate 診斷、且不顯示任何連結。Pinggy Pro HTTPS 也要做同樣的驗證（沒有 token 時無法實測，請誠實標示為未驗證）。建置時不要假設或詢問老師有 Cloudflare named tunnel（或 Pinggy Pro）——從零開始的老師兩者都沒有，先用免費 Pinggy。只有老師日後自己設定好 named tunnel 並提供設定與憑證時，才接上（固定 HTTPS 網址、之後不再跳權限卡；VM 所需的銜接程式在 reference/cf_tunnel.py，已實測可用）。relay 會回報 tunnel_mode（pinggy／pinggy-pro／cloudflare）與 tunnel_hostname；space 依模式切換 starting 面板權限提示與 running 面板 http/https 提示（固定網址：授權一次選『一律允許』後不再跳卡）——中英文文案同步，依 specification.md。給 Muse 的提醒：一開始沒有 named tunnel，網址是免費 Pinggy 的 http；老師日後提供 named tunnel 後，所有顯示的網址與文案都要切換成固定 https 網址，不要留下 http 文案。屆時：建議使用 Muse 專用 tunnel、只索取憑證 JSON（絕不要 cert.pem）、把 credentials-file 改指 Muse 內的 ~/.cloudflared/<id>.json，並把 cloudflared（github.com/cloudflare/cloudflared releases 的 linux-amd64）裝到 ~/.local/bin。
- 上課中面板請顯示已進行時間，不要顯示到期倒數，因為 Pinggy Pro 沒有固定場次到期時間。
- RWD 版面：手機／平板直式用上方固定分頁「開課／AI 出題／題目組／更多」，一次一個工作區，可點選或左右滑，並顯示進行中標記與底部狀態摘要；平板橫式用左側選單；筆電／桌機維持一整面儀表板。切換分頁不得遺失輸入、選取、產生中的提案或進行中的場次。開課啟動／結束與 AI 產生提案的等待畫面必須顯示大字每秒計時、工作／偵測狀態、最後成功更新時間、階段／輪次與分級逾時提示（開課約 30／90 秒；AI 約 60／180／300 秒，不自動捨棄），並使用固定高度骨架與等寬數字，不得有殘影、重疊、換行或卡片高度跳動。請驗證手機、平板直式、平板橫式與筆電寬度。
- 開課後，space 不得顯示聽眾 QR code 或加入碼，但仍應顯示可點選的講者、講者手機 QR（1.7.1，用手機掃描開啟講者畫面）與聽眾 URL 供分享；必須引導我開啟原版講者畫面，由其第一頁顯示加入資訊，並在具名模式即時顯示加入的聽眾（匿名模式只顯示 QR 與加入碼）。
- AI 新建題目組與修改現有題目組都要支援 prompt 加圖片／PDF 上傳，並先給我提案預覽、由我在 space 接受或不接受；我接受前不得建立或更動任何題目組；我選的新建／修改模式與目標題目組必須保持到最終接受為止，且我可以一輪一輪繼續下 prompt（含附件）修訂提案。AI 提案必須支援數學公式（LaTeX 規則，`--check` 要能抓出錯誤的 LaTeX）與圖片（附件先當作來源素材，只有我要求或圖明顯就是題目圖時才嵌入；提案要附 assets 對應表；預覽要顯示縮圖與數學標記；修訂時未更動的圖片要保留）。
- 最後請實際跑完整個端到端測試（開課且 tunnel link gate 通過、模擬 link gate 失敗時顯示錯誤與診斷且不顯示連結、開啟講者畫面、用手機掃該頁 QR 投票、開啟講者手機 QR 連結並掃描確認手機開啟講者畫面、AI 分組、結束、報告與壓縮檔送達主聊天室、重傳按鈕、無投票的空場次、數學題目組匯出／匯入往返與公式顯示、圖片 zip 匯入／匯出版式與圖片題目開課、AI 新建提案含 PDF 上傳並測試不接受與接受、AI 數學提案、AI 修改暫時題目組提案、AI 圖片修改提案），並誠實回報每一項的結果，不要只說「應該可以」。
- 講者存取：`GET /present` 無金鑰只顯示金鑰輸入框；`/present/qr`、`/present/page-pic/...` 與 `/api/presenter/*` 無金鑰回 403；金鑰錯誤暫停回 429 與 `Retry-After: 60`。relay 不得代理 presenter traffic（Cloudflare 直接連 engine）；若未來改為代理，必須傳 `CF-Connecting-IP` 並原樣保留 429／`Retry-After`。launcher 設定的 `SIMPLE_ARS_PRESENTER_KEY` 必須是 4–200 個可列印 ASCII 鍵盤字元且無空格。支援 engine 的 `/present?q=<question id>` 與 iframe embed；space 不得顯示或儲存講者金鑰。run folder 含 `questions/` 與 `run.lock`，同秒資料夾可能以 `-2` 結尾；結果遞迴打包並排除 `.ars-reported`，由 `simple-ars-report` 收尾未正常停止的 run。不得快取或改寫 engine `/static/*` 的 `Cache-Control: no-cache`／ETag。
- Launcher：公開網址事先已知時（Cloudflare named tunnel 固定網址；Pinggy Pro 平行啟動尚未實作），引擎與 tunnel 平行啟動；免費 Pinggy 的網址要 tunnel 啟動後才知道，維持先 tunnel 後引擎。不論哪種 tunnel，一律停用引擎版本檢查（`SIMPLE_ARS_NO_UPDATE_CHECK=1`）——它抓 raw.githubusercontent.com 會在每次開課跳出只有任務範圍的權限卡。
```
