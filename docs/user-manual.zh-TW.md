# simple-ars 使用手冊

English: [user-manual.md](user-manual.md)

這份手冊說明怎麼在終端機執行 simple-ars。在 Windows 或 macOS 上不想用終端機，請改用主控台：[主控台快速入門](https://samsonchen.github.io/simple-ars/zh-tw/console-quick-start.html)。

simple-ars 可以在演講時進行即時投票和文字雲，適合大約 100 人以內的場合。它在你的筆電上執行。聽眾用手機掃 QR code 就能加入，不用安裝任何東西，也不用註冊。

- **選擇題投票**：投影畫面上即時顯示長條圖。
- **開放式文字題**：顯示文字雲。意思相同的回答會由 Claude 分成一組，英文或中文都可以。
- **可複選題**：每個人勾選所有符合的選項。
- **聽眾提問**：一個會自己開放的回答清單，每個人可以送好幾個問題，投影畫面隨時列出新收到的問題。
- **資訊頁**：在題目之間，於投影畫面上顯示休息時間、段落標題或一張投影片。

結果只顯示在投影畫面上，手機上永遠看不到。唯一的例外是測驗題（有 `answer:` 的選擇題）：停止投票後，每支手機只顯示自己的結果，不會顯示票數或別人的回答。

**挑一個範例**來複製、修改。每個範例都有繁體中文版（檔名在 `.yaml` 前面加上 `.zh-TW`）；拿掉 `.zh-TW` 就是英文版：

| 用途 | 檔案 | 內容 |
|---|---|---|
| 演講或課堂 | `questions/sample.zh-TW.yaml` | 匿名投票和文字雲，有 AI 分組和排序過的回答，兩個段落之間有一個休息頁，最後是聽眾提問。 |
| 派對遊戲（婚禮、團隊聚會） | `questions/sample-party.zh-TW.yaml` | 聽眾輸入名字；每題結束後公布最快的聽眾，排行榜會倒數揭曉。選擇題有正確答案。 |
| 課堂或訓練的小測驗 | `questions/sample-quiz.zh-TW.yaml` | 匿名。每個選擇題都有正確答案，其中一題是可複選題；停止投票後，每支手機顯示自己的結果。 |
| 你認識的班級 | `questions/sample-classroom.zh-TW.yaml` | 具名，加上 `ai_moderation: false`：名字不經 AI 檢查，馬上顯示。有測驗題、文字雲和排行榜。 |
| 快節奏的益智之夜 | `questions/sample-pop-culture.zh-TW.yaml` | 具名。1995 到 2005 年的流行文化，每一題都是快問快答或搶答。中文版的內容是台灣。 |

---

<a id="1-install-once"></a>
## 1. 安裝（只需一次）

你需要一台 Mac、Windows 或 Linux 筆電，並安裝這些工具：

| 工具 | 用途 |
|---|---|
| [uv](https://docs.astral.sh/uv/) | 執行程式（會幫你安裝 Python） |
| cloudflared | 讓手機能透過公開網址連到你的筆電 |
| [Claude Code](https://claude.com/claude-code) | 把文字回答分組；投票不需要它。也可以改用 Google 的 Antigravity CLI、OpenAI 的 Codex CLI，或 AI API，例如架在自己伺服器上的模型（都在下方） |
| git | 下載程式碼 |

**macOS**（使用 [Homebrew](https://brew.sh/)）：

```bash
brew install uv cloudflared git
curl -fsSL https://claude.ai/install.sh | bash      # Claude Code
```

**Windows 10/11**（PowerShell；Windows 內建 `winget`）：

```powershell
winget install --id astral-sh.uv -e
winget install --id Cloudflare.cloudflared -e
winget install --id Git.Git -e
irm https://claude.ai/install.ps1 | iex             # Claude Code
```

關掉 PowerShell 再開一個新的，它才找得到新指令。接著檢查：`uv --version`、`cloudflared --version`、`claude --version`。

**Linux**（終端機；以 Ubuntu/Debian 為例，Fedora 請把 `apt` 換成 `dnf`）：

```bash
sudo apt install git curl
curl -LsSf https://astral.sh/uv/install.sh | sh     # uv
curl -fsSL https://claude.ai/install.sh | bash      # Claude Code

# cloudflared：一個檔案，放在 ~/.local/bin（如果 `uname -m` 顯示 aarch64，請改用 cloudflared-linux-arm64）
mkdir -p ~/.local/bin
curl -fL -o ~/.local/bin/cloudflared \
  https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64
chmod +x ~/.local/bin/cloudflared
```

關掉終端機再開一個新的，它才找得到新指令。接著檢查：`uv --version`、`cloudflared --version`、`claude --version`。如果找不到 `cloudflared`，請把 `~/.local/bin` 加進 `PATH`。安裝 cloudflared 的其他方法（apt/dnf 套件庫、`.deb`、`.rpm`）：[Cloudflare downloads](https://developers.cloudflare.com/tunnel/downloads/)。

Linux 已經用 Quick Tunnel 和 Claude Code 測試過（在一台 ARM64 電腦上）；在 Linux 上，PDF 報告需要 Chromium（第 6 節），否則會得到 HTML。Windows 有支援，但測試得比 macOS 少。不管用哪一種，都請在你要上台用的那台電腦上完整演練一次（第 8 節）。在 Linux 上，simple-ars 不會讓筆電保持喚醒：演講前請在系統設定裡關掉自動睡眠和螢幕關閉。

<a id="claude-code-login"></a>
### Claude Code 登入

文字題會在講者的筆電上執行 `claude -p`。它必須已經登入：

1. 在終端機執行 `claude`。如果它要你登入，照著步驟做（或輸入 `/login`）。然後輸入 `/exit` 離開。
2. 確認它不開互動畫面也能回答：

   ```bash
   claude -p "Reply with the word OK."
   ```

   應該會印出 `OK`。如果顯示「Not logged in」，請重做步驟 1。

不需要在 Claude Code 裡信任 simple-ars 資料夾。

simple-ars 啟動時會檢查一次。成功時終端機顯示 `AI grouping ready`，失敗時會顯示警告和 Claude 自己的訊息。每次演講前也請做一次上面的檢查。

<a id="or-google-antigravity-cli-instead-of-claude"></a>
### 或者：用 Google Antigravity CLI 取代 Claude

如果你有 Google 帳號（例如 Google AI 方案）但沒有 Claude，可以讓 Google 的 Antigravity CLI（`agy`）來分組文字回答。預設仍是 Claude；要用 Antigravity 請加上 `--ai antigravity`。

1. 安裝：
   - macOS / Linux：`curl -fsSL https://antigravity.google/cli/install.sh | bash`
   - Windows（PowerShell）：`irm https://antigravity.google/cli/install.ps1 | iex`，然後開一個新的 PowerShell 視窗。
2. 執行一次 `agy`，選 **Google OAuth**，在瀏覽器裡登入，然後離開。
3. 檢查：`agy -p "Reply with the word OK."` 會印出 `OK`。
4. 啟動 simple-ars 時加上 `--ai antigravity`：

   ```bash
   uv run simple-ars questions/sample.zh-TW.yaml --ai antigravity
   ```

分組的預設模型是 `gemini-4-hydrogen-low`（速度快），`sort_answers` 用 `gemini-4-hydrogen-medium`。`agy models` 會列出你的帳號能用的模型；用 `--ai-model <name>` 選別的模型，兩者都會改用它。

simple-ars 執行 `agy` 時一律鎖住它的工具，並在啟動時測試這個鎖。一切正常時終端機會顯示 `tools locked`；如果測試失敗，就不會使用 Antigravity，文字題只顯示一般的文字雲。每次呼叫的 `agy` 對話紀錄，呼叫完立刻刪除。

這兩種 CLI，simple-ars 都不會要你提供 API key；它只使用 CLI 已經有的登入。

<a id="or-openai-codex-cli-instead-of-claude"></a>
### 或者：用 OpenAI Codex CLI 取代 Claude

如果你有 ChatGPT 帳號（免費的也可以）但沒有 Claude，可以讓 OpenAI 的 Codex CLI（`codex`）來分組文字回答。預設仍是 Claude；要用 Codex 請加上 `--ai codex`。免費帳號的用量上限比付費帳號低。

1. 安裝：`npm install -g @openai/codex`（這需要 Node.js），在 macOS 也可以用 `brew install codex`。
2. 執行 `codex login`，用你的 ChatGPT 帳號登入。登入後，`codex login status` 會印出 `Logged in using ChatGPT`。
3. 啟動 simple-ars 時加上 `--ai codex`：

   ```bash
   uv run simple-ars questions/sample.zh-TW.yaml --ai codex
   ```

Codex 使用你帳號的預設模型；要換成別的，加上 `--ai-model <名稱>`，分組和 `sort_answers` 都會用它。分組和名字檢查用低推理強度；排序和報告摘要用中等推理強度。

simple-ars 執行 `codex` 時一律關閉它的工具、唯讀、在空的暫存資料夾裡執行，提示內容從 stdin 送入，而且不留下任何紀錄（`--ephemeral`）。啟動時會測試 `codex` 是否無法讀取或寫入檔案。一切正常時終端機會顯示 `tools locked`；如果測試失敗，就不會使用 Codex，文字題只顯示一般的文字雲。

simple-ars 從不要求 CLI 的 API key；它只使用 CLI 已經有的登入。

<a id="or-an-ai-api-openai-compatible-or-anthropic"></a>
### 或者：用 AI API（OpenAI 相容或 Anthropic）

如果執行 simple-ars 的電腦沒有登入 Claude Code 或 Antigravity（例如 VM），或你想用架在自己伺服器上的模型，可以改用 AI API 來分組文字回答：

- `--ai openai`：任何使用 OpenAI chat completions 格式的 API。包括 OpenAI、Gemini 的 OpenAI 相容端點、OpenRouter，以及 Ollama、vLLM 這類本機伺服器。
- `--ai anthropic`：Anthropic API。

用環境變數設定：

| 變數 | 說明 |
|---|---|
| `SIMPLE_ARS_AI_BASE_URL` | API 的位址，例如 Ollama 是 `http://localhost:11434/v1`，vLLM 是 `http://192.168.1.20:8000/v1`。`openai` 的預設值：`https://api.openai.com/v1`。`anthropic` 的預設值：Anthropic API。 |
| `SIMPLE_ARS_AI_API_KEY` | 伺服器需要的話，填 API key。本機的 Ollama 或 vLLM 通常不需要。使用 `anthropic` 又沒有設定 key 時，Anthropic SDK 也會去找 `ANTHROPIC_API_KEY` 或 `ant auth login` 的登入。 |
| `SIMPLE_ARS_AI_MODEL` | 模型。`openai` 一定要設定。`anthropic` 的預設值：`claude-haiku-5-5`。`--ai-model` 會取代它。 |
| `SIMPLE_ARS_AI_SORT_MODEL` | 選填：`sort_answers` 和報告摘要用的模型。預設：上面的模型（`anthropic` 沒有設定模型時：`claude-sonnet-5-5`）。 |
| `SIMPLE_ARS_AI_TIMEOUT` | 選填：一次呼叫至少可以花多少秒（預設 60）。本機模型比較慢時請調高。 |
| `SIMPLE_ARS_AI_REASONING_EFFORT` | 選填，只用於 `openai`：`low`、`medium` 或 `high`，給支援這個設定的推理模型，例如 vLLM 上的 `gpt-oss`。`low` 會讓分組快很多。 |

最簡單的方法是用 `.env` 檔。`simple-ars` 資料夾裡有一個範例 `.env.example`，裡面說明了每個設定：

1. 把它複製成同一個資料夾裡的 `.env`：`cp .env.example .env`（Windows PowerShell：`Copy-Item .env.example .env`）。
2. 填入你需要的設定，例如本機的 vLLM 伺服器：

   ```bash
   SIMPLE_ARS_AI_BASE_URL=http://192.168.1.20:8000/v1
   SIMPLE_ARS_AI_MODEL=gpt-oss-120b
   SIMPLE_ARS_AI_REASONING_EFFORT=low
   ```

3. 在那個資料夾裡啟動 simple-ars：`uv run simple-ars questions/sample.zh-TW.yaml --ai openai`。終端機會先說它讀到了哪些設定，例如 `Read SIMPLE_ARS_AI_BASE_URL, SIMPLE_ARS_AI_MODEL, SIMPLE_ARS_AI_REASONING_EFFORT from .env`。

simple-ars 從你執行指令的資料夾讀取 `.env`，而且只讀 `SIMPLE_ARS_*` 開頭的設定。`.env` 不會加進 git；不要傳給任何人。`simple-ars-report` 也讀同一個檔案。

也可以直接在終端機設定這些變數，它們會優先於 `.env`。macOS / Linux：`export SIMPLE_ARS_AI_MODEL=gpt-oss-120b`；Windows PowerShell：`$env:SIMPLE_ARS_AI_MODEL = "gpt-oss-120b"`。

啟動檢查成功時，終端機會顯示 `AI grouping ready (OpenAI-compatible API (…) answered)`。

注意事項：

- **聽眾的回答會送到那個 API。** 用雲端的 API 時，回答會離開你的電腦，並適用服務商的條款。用本機伺服器時，回答留在你的網路裡。
- 本機模型可能很慢：一台伺服器上的 120B 模型，每次分組大約要 20 秒。第一次分組結果出來之前，文字雲顯示原始回答。

接著下載程式碼：

```bash
git clone https://github.com/samsonchen/simple-ars.git
cd simple-ars
```

---

<a id="2-write-your-question-file"></a>
## 2. 寫你的題目檔

**最簡單的方法：請 Claude 幫你寫。** `/make-ars-questions` skill 會和你一起寫題目檔。用幾句話描述你的演講、派對遊戲或測驗（或給它你的投影片或筆記），它會擬好整個檔案；也可以一步一步來，一次一題。如果你帶了自己的題目，它會問你要一字不改，還是讓它建議修改。它絕不會自己編造關於真人的正確答案。存檔前，它會用純文字列出題目讓你確認，然後檢查檔案。

- **Claude Code，或 Claude Desktop 的 Code 分頁：** `git clone` 時就已經有這個 skill。打開 `simple-ars` 資料夾，輸入 `/make-ars-questions`，或直接說，例如「幫我的婚禮遊戲出題」。它會存成 `questions/<name>.yaml` 並檢查。
- **Claude Desktop 的對話、claude.ai 或 Cowork：** 下載 [make-ars-questions.zip](https://samsonchen.github.io/simple-ars/downloads/make-ars-questions.zip)。在 Claude 裡打開 Settings > Capabilities > Code execution and file creation（新版叫「Create and edit files」），然後到 Customize > Skills，按 +、Create skill、Upload a skill，選這個 zip；確認它的開關是打開的。Team 或 Enterprise 方案可能要先由擁有者允許使用 skill。在對話裡，Claude 會給你檔案下載：請把它放進 simple-ars 的 `questions/` 資料夾。在 Cowork 裡打開 simple-ars 資料夾時，Claude 會直接幫你存到 `questions/`。（步驟取自 Claude 說明頁面 [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude)。）
- **在另一台沒有 simple-ars 的電腦上出題**（例如在家出題，到教室的電腦上執行）：用同一個 zip 安裝 skill。Claude Desktop、claude.ai 或 Cowork 照上面的步驟上傳。Claude Code 則把它解壓縮到你的 skills 資料夾：`unzip make-ars-questions.zip -d ~/.claude/skills/`（Windows 是 `%USERPROFILE%\.claude\skills\`）。Claude 會把 `questions/<名稱>.yaml` 存在你工作的資料夾裡；如果題目組有圖片或 logo，也會做一個 `questions/<名稱>.zip`。把檔案或 zip 帶到執行 simple-ars 的電腦，放進（或解壓縮到）那裡的 `questions/` 資料夾，上課前先執行一次 `uv run simple-ars --check questions/<名稱>.yaml`。

**檢查檔案。** 不管是手寫還是用任何工具寫好或改過檔案，都可以不啟動就先檢查：

```bash
uv run simple-ars --check questions/my-talk.yaml
```

```
OK: questions/my-talk.yaml: 7 questions (talk), language en
```

數量只計算選擇題和文字題；排行榜和資訊頁另外列在後面，例如 `8 questions, 2 scoreboards, 3 info pages`。括號裡的類型是 `talk`，或 `party` 和／或 `quiz`。如果有警告，會接在後面縮排的 `warning:` 行。無法載入的檔案會印出和啟動時一樣的錯誤，並以代碼 2 結束。

**自己動手寫：** 複製合適的範例（見開頭的「挑一個範例」）再修改：

```bash
cp questions/sample.zh-TW.yaml questions/my-talk.yaml
```

你放在 `questions/` 的檔案不會被 commit 到 git。

最精簡的檔案：

```yaml
title: "我的演講"                  # 必填，顯示在標題頁
subtitle: "某個地方 · 2026-12-04"  # 選填
code: "1810"                      # 場次代碼，4 位數字，要加引號
language: zh-TW                   # en | zh-TW | bilingual

questions:
  - id: warm-up
    type: choice
    title: "你用過 AI 寫程式的工具嗎？"
    options: ["每天都用", "偶爾", "從來沒有"]

  - id: one-word
    type: text
    title: "用一個詞形容 AI 在你工作中的角色？"
    hide_results: true

  - id: ideas
    type: text
    title: "AI 可以怎麼幫助你的團隊？"
    sort_answers: "選出最有創意的 3 個回答"
```

**每個設定的說明。** 網站上的[題目檔說明](https://samsonchen.github.io/simple-ars/zh-tw/question-file.html)列出每個設定：它的作用、可以填哪些值，以及出錯時 `--check` 會說什麼。可以從這幾個開始看：

- 代碼要加引號（`code: "0123"`）：沒有引號的話，YAML 會把 `0123` 當成數字。題目本身沒有代碼。
- 最上層：[`title`](https://samsonchen.github.io/simple-ars/zh-tw/question-file.html#title)、[`code`](https://samsonchen.github.io/simple-ars/zh-tw/question-file.html#code)、[`language`](https://samsonchen.github.io/simple-ars/zh-tw/question-file.html#language)、[`audience`](https://samsonchen.github.io/simple-ars/zh-tw/question-file.html#audience)、[`ai_moderation`](https://samsonchen.github.io/simple-ars/zh-tw/question-file.html#ai_moderation)。
- 自訂顏色、字型風格和 logo：[`theme`](https://samsonchen.github.io/simple-ars/zh-tw/question-file.html#theme)。最簡單的方法是請 Claude 幫忙：`/make-ars-questions` 最後會問你要不要自己的外觀，並挑選容易閱讀的顏色。說「用我上次演講的主題外觀」，它就會從那個檔案複製整段設定。難以閱讀的顏色只會產生警告，程式照樣啟動。
- 標題和選項裡的數學式：[`math`](https://samsonchen.github.io/simple-ars/zh-tw/question-file.html#math)。
- 每一題：[`id`](https://samsonchen.github.io/simple-ars/zh-tw/question-file.html#id)、[`type`](https://samsonchen.github.io/simple-ars/zh-tw/question-file.html#type)、[`options`](https://samsonchen.github.io/simple-ars/zh-tw/question-file.html#options)、[`answer`](https://samsonchen.github.io/simple-ars/zh-tw/question-file.html#answer)、[`time_limit`](https://samsonchen.github.io/simple-ars/zh-tw/question-file.html#time-limit)、[`multiple`](https://samsonchen.github.io/simple-ars/zh-tw/question-file.html#multiple)、[`word_cloud`](https://samsonchen.github.io/simple-ars/zh-tw/question-file.html#word_cloud)、[`sort_answers`](https://samsonchen.github.io/simple-ars/zh-tw/question-file.html#sort-answers)。

這些設定在上台時怎麼運作，請看第 4 節的「派對遊戲：具名模式」、「限時題」、「快問快答題」、「測驗題」、「文字題」和「聽眾提問」。每個範例檔的開頭也都有連到說明頁。

如果檔案有錯，程式會印出哪裡錯、在第幾行，並且不會啟動。你自己放在 `questions/` 裡的題目檔不會加進 git；只有範例檔（`questions/sample*.yaml`）會。

---

<a id="3-start"></a>
## 3. 啟動

```bash
uv run simple-ars questions/my-talk.yaml
```

使用 Quick Tunnel（預設）時，simple-ars 會先等新的 tunnel 真的能用：`Waiting for the tunnel to be ready (try 1 of 5); a new tunnel usually needs about 30 s…`。不能用的 tunnel 會換一個新的：`Tunnel failed its test; starting a new one in 3 s (try 2 of 5)`。網址和 QR code 要等到這之後才會出現。用你自己的網址（`--cloudflare-tunnel-config`、`--public-url`、`--no-tunnel`）時，不需要等這一段。

準備好時（用 Quick Tunnel 通常在一分鐘內）會印出：

```
simple-ars 0.2.0 (2026-12-03) ready
Presenter:        http://localhost:8000/present?key=Xa9…
Presenter Remote: https://some-random-words.trycloudflare.com/present?key=Xa9…
Presenter Remote QR: http://localhost:8000/present/qr?key=Xa9…
Audience:         https://some-random-words.trycloudflare.com/join?code=1810
Code:             1810
Results:          runs/20261204-140512/

Press Ctrl-C to stop. Results are saved when it stops.
```

`Audience` 網址就是 QR code 的網址，裡面帶有場次代碼，也可以直接貼到聊天群組。

並在瀏覽器裡打開講者畫面。把這個頁面全螢幕投影出來。在 macOS 和 Windows 上，程式執行期間筆電會保持喚醒。

**在另一台電腦上執行。** 不一定要在會場執行 simple-ars。每支手機的流量都會經過執行它的那台電腦，所以那台電腦應該用你能找到最快的網路，而會場的 Wi-Fi 常常很慢或無法預期。你可以在網路比較好的電腦上執行，例如家裡或辦公室的電腦，只把連結帶去會場：

1. 在那台電腦上照常啟動 simple-ars，並加上 `--no-browser`，例如 `uv run simple-ars questions/my-talk.yaml --no-browser`。
2. 從它的終端機複製 `Presenter Remote` 和 `Audience` 連結。出門前，在另一個裝置上打開 `Presenter Remote`，並用手機送出一票測試。
3. 到了會場，在接投影機的筆電上打開 `Presenter Remote`，切成全螢幕。畫面上的 QR code 指向另一台電腦，所以手機照常加入。也可以把 `Audience` 連結或它的 QR code 放進投影片。

這樣手機連的是另一台電腦，會場的筆電只負責講者畫面，需要的頻寬很少。請記得：

- 到了會場，你多半沒辦法在另一台電腦上重新啟動 simple-ars。請讓它能一直執行下去：插著電、用穩定的網路、終端機開著，也沒有人去用它或關機。simple-ars 會自己讓 macOS 和 Windows 保持喚醒。
- 可以的話，安排演講時能操作那台電腦的方式：現場有人，或遠端連線。如果程式停了，必須在那台電腦上重新啟動（重新啟動是新的一次執行，聽眾要掃新的 QR code）。如果 tunnel 重新啟動，Quick Tunnel 的網址會改變，新的 `Presenter Remote` 連結只會印在那台電腦的終端機裡。
- 拿到 `Presenter Remote` 連結的人都能控制畫面。請私下傳送。
- 想在手機上打開 `Presenter Remote` 又不想打字，可以在執行 simple-ars 的電腦上打開終端機裡的 `Presenter Remote QR` 連結，用手機掃描上面的 QR code。不要把這個頁面投影出來。
- 講者畫面也能在橫拿的手機上使用：按鈕會移到畫面兩側。直拿時會顯示目前題目的標題，並請你把手機轉成橫向。
- 那台電腦上的 Claude Code 必須已經登入，結果也會存在那台電腦上。

選項：

| 選項 | 用途 |
|---|---|
| `--port 8000` | 本機的連接埠。 |
| `--no-tunnel` | 只限同一個 Wi-Fi（`http://<筆電 IP>:8000`）。在家測試用。 |
| `--cloudflare-tunnel-config FILE` | 你的 Cloudflare named tunnel，從它的設定檔讀取（例如 `~/.cloudflared/my-ars-tunnel.yml`）。固定網址，實測比 Quick Tunnel 快很多；simple-ars 會啟動、重新啟動和停止 `cloudflared`。見 [tunnel-setup.md](tunnel-setup.md)（英文）§2。 |
| `--public-url URL` | 你自己執行連到 `http://127.0.0.1:<port>` 的 tunnel；見 [tunnel-setup.md](tunnel-setup.md)（英文）。 |
| `--pinggy free\|pro` | 透過電腦本身的 `ssh` 使用 Pinggy tunnel，給不能用 Cloudflare 的地方用。`free`：不需要帳號，網址是未加密的 `http`，每次啟動和每 60 分鐘都會改變。`pro`：固定的 `https` 網址，需要 `SIMPLE_ARS_PINGGY_TOKEN`。見下面的 [Pinggy Pro](#pinggy-pro) 和 [tunnel-setup.md](tunnel-setup.md)（英文）§3。 |
| `--no-browser` | 不打開講者畫面。 |
| `--no-update-check` | 啟動時不檢查有沒有新版 simple-ars（也可以設 `SIMPLE_ARS_NO_UPDATE_CHECK=1`）。平常 simple-ars 會到 GitHub 看一次，有新版時會印出 `simple-ars 1.6.0 is available (you have 1.5.1)` 和更新方法（在 simple-ars 資料夾執行 `git pull`）。它不會自己更新；連不到 GitHub 時什麼都不顯示。 |
| `--runs-dir DIR` | 結果存放的位置（預設 `runs/`，在你執行指令的資料夾裡）。 |
| `--presenter-key KEY` | 自己決定的講者金鑰，4 到 200 個字元，不能有空白（也可以在 `.env` 設 `SIMPLE_ARS_PRESENTER_KEY`）。沒設的話，每次執行都是隨機的 key。見 §4 的「simple-ars embed」。 |
| `--ai claude\|antigravity\|codex\|openai\|anthropic\|none` | 由哪個 AI 分組文字回答、檢查名字和排序（預設 `claude`），見 §1。`none` 完全不用 AI：一般文字雲、名字照輸入顯示、不排序、不呼叫 AI，也不顯示 AI 警告。 |
| `--ai-model NAME` | `--ai antigravity`、`codex`、`openai` 或 `anthropic` 用的模型，分組和 `sort_answers` 都用它，見 §1。和 `--ai none` 一起用會出錯。 |

要結束：在終端機按 Ctrl-C。結果會在結束時存檔。

**如果不小心停掉了**，再執行一次同樣的指令。每次啟動都是新的一次執行，放在新的資料夾，場次也是新的；手機會自己重新連上，但停掉的那次執行的票數不會帶過來。用 Quick Tunnel 的話，網址是新的，聽眾要掃新的 QR code。要取得停掉的那次執行的結果，執行 `uv run simple-ars-report runs/<資料夾>`，它會寫出 CSV 檔和報告。

講者網址裡有一把 key。拿到這個網址的人都能控制畫面，所以不要分享。每次新的執行都會產生新的 key，除非你用 `--presenter-key` 或 `SIMPLE_ARS_PRESENTER_KEY` 自己設定；開始新的執行後，請打開終端機裡新的 Presenter 網址。講者頁面沒有 key，或 key 是舊的，就會顯示輸入 key 的欄位。

<a id="pinggy-pro"></a>
### Pinggy Pro

**請使用 Cloudflare。** 讓手機連到 simple-ars，建議用 Cloudflare Quick Tunnel（預設）或你自己的 Cloudflare 具名 tunnel。simple-ars 支援 Pinggy 只有一個原因：它只需要電腦本身的 `ssh`，所以在不能用 Cloudflare 的地方也能用，例如擋掉 Quick Tunnel 的網路或 AI 代理程式的虛擬機。只有在 ssh 是唯一能連出去的方式時，才選 Pinggy。simple-ars 透過電腦本身的 `ssh` 執行它，不需要另外安裝任何東西。細節：[tunnel-setup.md §3](tunnel-setup.md#3-pinggy---pinggy-free-or---pinggy-pro)（英文）。

**1. Pro 比 Free 多了什麼。** Pinggy Free（`--pinggy free`，或主控台的 Pinggy Free）不需要帳號。它的網址是未加密的 `http`，裡面含有你電腦的公開 IP 位址，每次啟動都會改變，而且一個 tunnel 只能用 60 分鐘：時間到了 simple-ars 會用新網址重新連線，手機要重新掃描新的 QR code。Pinggy Pro 讓每個存取權杖有一個固定的 `https` 網址（像 `https://<name>.a.pinggy.link`），每堂課都一樣。Pinggy 的文件沒有寫 Pro 的時間限制。只有在非用 Pinggy 不可、又想要固定的 https 網址時，才買 Pro。

**2. 訂閱。** 在 pinggy.io 訂閱 Pinggy Pro，然後到 dashboard.pinggy.io 登入控制台。

**3. 找到存取權杖。** 在 **Configure Tunnel** 頁面，權杖在 **Access token** 欄位裡，旁邊有顯示和複製的按鈕。同一頁的指令裡也有它，就是 `@pro.pinggy.io` 前面的那段代碼：

```
ssh -p 443 -R0:localhost:8000 … <your-token>@pro.pinggy.io
```

你所有的權杖都列在 **Manage Tokens** 底下。

**4. 記下網址。** 控制台會顯示這個權杖的固定網址。聽眾用的就是這個網址；simple-ars 會把它放進 QR code。

**5. 把權杖交給 simple-ars。**

- 在主控台：「設定」→「聽眾如何加入」→ 選 **Pinggy Pro**，把權杖貼到「Pinggy Pro 存取權杖」欄位。貼上控制台裡的整行指令也可以：simple-ars 只會留下權杖。
- 在終端機：把下面這行寫進你執行 simple-ars 的資料夾裡的 `.env`（從 `.env.example` 複製），或設成環境變數，再用 `--pinggy pro` 啟動：

  ```
  SIMPLE_ARS_PINGGY_TOKEN=<your-token>
  ```

- 在沒有螢幕的電腦上，或由 AI 代理執行 simple-ars 時：同一行寫進主控台資料夾裡的 `.env`，或設成環境變數。見 [for-ai-agents.md](for-ai-agents.md)（英文）。

**6. 不要讓別人拿到權杖。** 拿到權杖的人就能用你的 Pinggy Pro 方案。不要讓它出現在截圖或聊天裡，也不要放進程式碼庫。`.env` 只讓自己能讀（macOS 和 Linux：`chmod 600 .env`）。如果權杖外流了，到 Pinggy 控制台重新產生權杖，再把新的輸入 simple-ars。舊的權杖在所有用到它的地方都會失效。

**7. 如果不能用。**

| 訊息 | 怎麼做 |
|---|---|
| Pinggy Pro 需要存取權杖（`token_missing`） | 還沒設定權杖。在主控台輸入，或設定 `SIMPLE_ARS_PINGGY_TOKEN`（第 5 步）。 |
| Pinggy 不接受這個存取權杖，或這不是 Pinggy Pro 存取權杖（`token_invalid`） | 權杖不對、已經重新產生過，或沒有複製完整。到 **Configure Tunnel** 或 **Manage Tokens** 重新複製。 |
| 無法連上 Pinggy（`connection_blocked`） | 網路擋掉了連接埠 443 的 ssh。換一個網路試試，例如手機的熱點。如果要經過 proxy，檢查 `https_proxy`。在 AI 代理的虛擬機器裡，確認代理允許這個連線（可能有網路權限正在等待核准）。 |
| 找不到 ssh 用戶端（`ssh_missing`） | Windows 10 和 11：開啟選用功能「OpenSSH 用戶端」。Linux：安裝 `openssh-client`。macOS 本來就有 ssh。 |

在終端機裡，這些訊息是英文的：`Pinggy Pro needs an access token`、`Pinggy did not accept the access token`、`Could not connect to Pinggy with ssh on port 443`、`No ssh client found`。

---

<a id="4-present"></a>
## 4. 上台

<a id="title-page"></a>
### 標題頁

一開始是標題頁：你的標題、網址、場次代碼和一個大 QR code。大家進場時就讓它顯示著。掃 QR code 和輸入場次代碼的效果一樣：手機會顯示「你已加入」並等待。代碼下方會顯示已經加入的手機數（「12 位聽眾」）；手機關掉螢幕後仍然算在內。有聽眾名字的檔案則改為列出名字。

標題頁只有「**下一題 ▶**」。

<a id="each-question"></a>
### 每一題

每一題有三種狀態。每種狀態只會顯示允許的按鈕。

| 狀態 | 畫面 | 按鈕 |
|---|---|---|
| 待命 | 題目、選項、QR code | 開始投票、◀ 上一題、下一題 ▶ |
| 投票中 | 即時結果（用 `hide_results` 時只顯示人數） | 停止投票 |
| 已停止 | 最終結果 | 清除投票、◀ 上一題、下一題 ▶ |

- 有 `time_limit` 的題目會自己停止；見下方的「限時題」。
- 你切到某一題時，每支開著頁面的手機會在大約 2 秒內自己跟過去，等你按「開始投票」。按下「開始投票」後，手機就能作答。
- 每支手機每一輪只能投一票（有 `multiple: true` 的文字題可以送好幾則）。
- 「**清除投票**」要按兩次：第一次按下後會變成「再按一次清除」。它會在同一題開始新的一輪；每個人都能再投一次。
- 離開某一題再回來，會顯示你離開時那一輪的樣子，票數都還在。只有「清除投票」會開始新的一輪。如果同一題想在演講前後各問一次，請按「清除投票」，或做成兩題、用不同的 id。
- 在第 1 題按「◀ 上一題」會回到標題頁。
- 同樣的 QR code 和場次代碼在每一題、每種狀態都會顯示，晚到的人隨時都能加入。他們會直接進到你目前的那一題。（圖片頁例外，它不顯示這兩項；見「資訊頁」。）
- 上方的「第 n 題，共 m 題」只計算選擇題和文字題。排行榜在那裡顯示「排行榜」；資訊頁上方不顯示這一行。

<a id="keyboard-and-clicker"></a>
### 鍵盤和簡報筆

講者頁面也可以用按鍵操作，所以可以用簡報筆。大多數簡報筆送出的是 Page Down 和 Page Up，有些是 → 和 ←。

| 按鍵 | 作用 |
|---|---|
| → 或 Page Down | 下一題 ▶ |
| ← 或 Page Up | ◀ 上一題 |
| Enter | 待命時是「開始投票」，投票中是「停止投票」，快問快答的閱讀時間內是「立即開始」 |
| ↑ / ↓ | 捲動回答清單或「顯示回答」 |

- 「清除投票」沒有按鍵，請在畫面上按兩次。
- 按鍵只做當下按鈕能做的事：投票中按 → 和 ← 沒有作用。
- 按住不放只算一次。按了一個鍵之後，要等畫面變了（大約一秒）下一個鍵才有作用。
- 同時按著 Ctrl、Cmd 或 Alt 的按鍵交給瀏覽器處理。

### simple-ars embed：把講者畫面放進投影片

如果你的投影片可以存成網頁（HTML），講者畫面就能放在投影片上，不必切換視窗。

1. 設定講者金鑰：在 `.env` 加上 `SIMPLE_ARS_PRESENTER_KEY=1234`，或用 `--presenter-key 1234` 啟動。長度 4 到 200 個字元，只能用標準鍵盤上的英文字母、數字和符號，不能有空白。
2. 在那一題的投影片上，於網頁加一個框架，例如 `<iframe src="http://localhost:8000/present?q=my-question" width="1280" height="720"></iframe>`。`8000` 是你的 port；`my-question` 是題目檔裡那一題的 `id`。不管用哪種 tunnel，都用 `localhost`。要放有 QR code 的標題頁，就用 `?q=title`；顯示這張投影片時會回到標題頁，進行中的投票會先停止。題目檔裡的題目不能用 `title` 當 id。
3. 在執行 simple-ars 的那台電腦上，用瀏覽器播放投影片。第一個框架會顯示一個欄位，貼上講者連結或輸入 key 一次即可（欄位裡的眼睛圖示可以顯示輸入的內容）；同一頁的其他框架不會再問，已經顯示輸入欄位的框架也會立刻用這個 key。

如果每一題都有自己的投影片，可以在網址加上 `&nav=off`，例如 `?q=my-question&nav=off`（需要 simple-ars 2.3.0 以上）：那張投影片上就沒有「上一題」和「下一題」按鈕，對應的按鍵也沒有作用。開始投票、停止投票、清除投票和 Enter 照常可用。每張投影片分開設定，標題頁、資訊頁和排行榜也可以用。不加的話，按鈕照舊顯示。其他畫面（例如手機上的 Presenter Remote）的按鈕不受影響；如果在那裡換到別的題目，投影片會跟著顯示那一題，重新打開這張投影片就會回來。

框架在它的投影片顯示出來時才會切到它的題目，只是載入不會，所以一次載入所有投影片的簡報也沒問題。重新載入投影片不會停掉投票。換到另一題的投影片，會停止進行中的投票並前往那一題，就像按「下一題」。如果 id 不在題目檔裡，框架會告訴你。投影片應該把其他投影片藏起來（多數簡報播放器都會）；如果簡報只是讓投影片淡出、但仍疊在原位，可能會切到錯的題目。同一位訪客輸入錯誤的 key 8 次（或全部加起來 40 次），輸入欄位會暫停一分鐘。

<a id="present-from-a-claude-slides-deck"></a>
### 用 Claude Slides 簡報

`/make-ars-in-html-slides` 這個 skill 會把 Claude Slides 簡報和你的題目檔做成一個 HTML 檔：就是你的簡報，題目投影片上則是講者畫面。用 Chrome 打開它，整場演講都在這個分頁裡進行。這個檔案不是 artifact。需要 simple-ars 2.1.0 以上。Claude Code 從 repo 就能用；Claude Desktop 聊天、claude.ai、Cowork 請從網站下載 `make-ars-in-html-slides.zip`，安裝方式和 `/make-ars-questions` 相同。

1. 跟 Claude 說，例如「把我的 simple-ars 題目放進我的 Claude Slides 簡報」，並給它題目檔和簡報。Claude 會提供兩種做法：
   - **用 Slides 自己的匯出檔**：你用 Share › Export › Web page 把簡報匯出，把檔案交給 Claude；Claude 在一份複本（`<名稱> (simple-ars).html`）裡加上 simple-ars。每張投影片都和 Slides 裡一樣。讓複本可以載入框架和網址之前，Claude 會先問你。
   - **用 Claude 自己的播放器**：Claude 直接讀簡報做出檔案，不必匯出。可能和 Slides 看起來不一樣的投影片，Claude 會一一告訴你。
2. Claude 會把投影片對應到題目（依投影片講者備忘稿裡的 `simple-ars: <id>` 這一行，或依題目文字），列出一張對照表給你看。確認，或告訴它要改哪裡。一張投影片有好幾題時，可以拆成一題一張；原本的簡報不會被改動。對照表也會寫出哪些投影片隱藏「上一題」和「下一題」按鈕（需要 simple-ars 2.3.0 以上）；只有一題的投影片，Claude 會建議隱藏。
3. 用你自己的講者金鑰啟動 simple-ars：`uv run simple-ars questions/<演講>.yaml --presenter-key <你的金鑰>`（或在 `.env` 設定 `SIMPLE_ARS_PRESENTER_KEY`）。每次都用同一個金鑰，第 5 步存下的連結就一直有效。
4. 用 Chrome 打開這個 HTML 檔。如果 Chrome 問要不要允許存取區域網路上的裝置，請允許。
5. 到第一張題目投影片時，會跳出一個框要你貼上講者連結。貼上 simple-ars 印出的連結（`…/present?key=…`），按「使用這個連結」。連結只存在這個瀏覽器裡，每張投影片、每份用這個 skill 做的簡報都會用它。勾選「每次簡報都問我（不儲存連結）」就只用在這次簡報；「忘記連結」會把它刪掉。

簡報時：

- 方向鍵、Page Up/Down 和簡報筆會換投影片。用 Claude 自己的播放器做的檔案，F 是全螢幕，B 是黑畫面，S 會打開有計時器的備忘稿視窗。
- 在題目投影片上，右下角的列會顯示網址和遮住的金鑰，還有「重畫」（重新載入講者畫面）和「連結…」（變更或忘記連結）。在任何一張投影片按 L 也會打開連結框。
- 如果 simple-ars 用別的金鑰重新啟動，簡報會請你貼上新的連結一次，之後每張題目投影片都會使用它。
- 如果投影片顯示「simple-ars 沒有回應」，表示那個網址上沒有在執行 simple-ars：啟動它，或用「連結…」貼上新的連結。
- 沒有連結時簡報照樣能用，題目投影片會照原樣顯示。

限制：

- Enter 是給簡報用的，不會傳給 simple-ars：開始和停止投票請點講者畫面上的按鈕。
- 回到題目投影片時，simple-ars 會再切到那一題。
- 簡報要搭配 simple-ars 2.2.3 以上才會發現金鑰換了。較舊的版本會顯示講者畫面自己的金鑰欄位：請用「連結…」或 L。
- 用 Slides 匯出檔做的檔案和匯出檔一樣大（有影片時可能好幾十 MB）；在一般聊天裡可能大到無法上傳，這時請改用 Claude 自己的播放器。
- 用 Claude 自己的播放器做的檔案，有圖形、圖示、連接線、動畫或即時嵌入內容的投影片可能看起來不一樣（Claude 會告訴你是哪幾張），嵌入的網頁只能看、不能點。
- 有影片的簡報在一般聊天裡可能做不出來；在 Cowork 開啟資料夾就可以。不放影片時，每張影片投影片會顯示影片的靜態畫面。

<a id="present-from-a-powerpoint-deck"></a>
### 用 PowerPoint 簡報

加入 simple-ars 增益集後，講者畫面會顯示在 PowerPoint 投影片上的方塊裡，請見[在 PowerPoint 裡簡報](https://samsonchen.github.io/simple-ars/zh-tw/#powerpoint)。`/make-ars-in-powerpoint` 這個 skill 會幫你把方塊放好：給它你的 `.pptx` 和題目檔，它會給你一份新的簡報。Claude Code 從 repo 就能用；Claude Desktop 聊天、claude.ai、Cowork 請從網站下載 `make-ars-in-powerpoint.zip`，安裝方式和 `/make-ars-questions` 相同。

1. 跟 Claude 說，例如「把我的 simple-ars 題目放進我的 PowerPoint」，並給它簡報和題目檔。
2. Claude 會把投影片對應到題目（依投影片講者備忘稿裡的 `simple-ars: <id>` 這一行，或依題目文字），列出一張對照表給你看。方塊會填滿整張投影片，蓋住上面的內容；題目也可以放在新的空白投影片上。確認，或告訴它要改哪裡。
3. Claude 會存成 `<簡報名稱> (simple-ars).pptx`。原本的簡報不會被改動。
4. 在簡報用的電腦上加入增益集，啟動 simple-ars，從題目投影片開始播放，貼上講者連結一次。演講前先把整份簡報走過一遍。

這個 skill 需要一般的 `.pptx`：`.ppt`、有巨集或有密碼的簡報，請先另存成 `.pptx`。用 Claude Slides 做的簡報，匯出成 PowerPoint 就用這個 skill，匯出成網頁就用 `/make-ars-in-html-slides`。

<a id="timed-questions"></a>
### 限時題

在選擇題或文字題加上 `time_limit`（整數秒，5 到 600），例如 `time_limit: 20`。在排行榜上用是錯誤。

- 按「開始投票」之前，投影畫面的題目下方會寫「限時 20 秒」，每支手機也顯示「限時 20 秒」。
- 按下「開始投票」後，投影畫面題目下方那一行會變成「剩餘時間」、一個大數字和一條縮到零的長條（最後 5 秒兩者都變成琥珀色）。每支手機的題目下方都會顯示一行小字（「還剩 12 秒」，60 秒以上則是「還剩 1:30」），不管聽眾有沒有作答。投票結束後，投影畫面仍顯示「限時 20 秒」。
- 歸零後 1 秒，伺服器會自己停止投票，就和你按「停止投票」完全一樣；最後一刻送出的回答仍然算數。
- 「停止投票」仍然可以提早結束投票。按「清除投票」再按「開始投票」，會重新倒數。
- `events.jsonl` 會記錄是誰停止投票：`by` 是 `presenter` 或 `time`。

<a id="quick-fire-questions"></a>
### 快問快答題

`time_limit` 寫兩個數字，`time_limit: [5, 20]`：先是閱讀的秒數（0 到 60），再來是作答的秒數（5 到 600）。適合要讓大家先讀題目、再快速作答的時候。寫成 `[0, 20]` 就沒有閱讀時間，這一題就是**搶答**：「下一題」按鈕會顯示「下一題：搶答 ▶」；按下去立刻開始投票，標題上方那一行顯示「搶答 · 投票中」。如果是用「◀ 上一題」回到這一題，兩邊畫面都顯示「搶答：作答 20 秒」。手機跟著你換到新題目需要 1 到 3 秒，所以閱讀時間是 0 時，聽眾會少掉這麼多作答時間；作答時間少於 10 秒時，`simple-ars --check` 會發出警告。

作答時間寫 0 就是不限時：投票會自己開始，一直到你按「停止投票」。`time_limit: [0, 0]` 一到這題就開放作答；前面的「下一題」按鈕會顯示「下一題：直接開放作答 ▶」。它不是搶答，也不會倒數。`time_limit: [5, 0]` 會先顯示閱讀倒數，再開放作答，作答不倒數。只寫一個 `time_limit: 0` 是錯誤；請寫 `[0, 0]`。

- 快問快答題前面的「下一題」按鈕會顯示「下一題：快問快答 ▶」（標題頁和排行榜上也是）。
- 按下去會立刻顯示題目。投影畫面顯示「開始作答倒數 5」和一條長條（標題上方的小字寫「快問快答」）；手機上的選項是灰色的，並顯示「5 秒後開始作答」。
- 閱讀時間結束時，投票會自己開始，並照「限時題」所說的方式倒數，然後自己停止。
- 閱讀時間內，按鈕會變成「立即開始」，可以提早開始投票。在投票開始之前，不能按「上一題」和「下一題」。
- 在快問快答題按「清除投票」會重跑一次：票數清除，閱讀倒數立刻開始，就像按「下一題」一樣。
- 回到一題已經停止的快問快答題時，會再顯示它的結果，不會重新開始。
- 如果是用「◀ 上一題」回到快問快答題，不會自己開始（`[0, 0]` 例外：從哪個方向回來都會開放作答）。兩邊畫面都顯示「快問快答：閱讀 5 秒，作答 20 秒」，按「開始投票」會先跑閱讀時間，再跑作答時間。
- `events.jsonl` 會記錄 `reading_started`，而 `voting_started` 和 `voting_stopped` 帶有 `by`：`presenter` 或 `time`。

<a id="text-questions"></a>
### 文字題

- 文字雲一開始顯示原本輸入的回答。Claude 分組完成後（通常 5 到 15 秒），文字雲會換成分組後的詞，右邊的清單會列出主題和數量。Claude 處理中時會顯示一個小小的「分組中…」。
- 詞語保留聽眾自己用的語言。合併了不同語言回答的一組，會在一個圓圈裡每種寫法各佔一行，例如「cooking」上面、「燒飯」下面。
- 點一個詞或圓圈，就能把它從投影畫面上隱藏。文字雲下方會出現「已隱藏：… ✕」標籤；點它就能把那個詞放回來。
- 辱罵、仇恨、色情或針對個人的回答會自動隱藏。要關掉這個功能（連同名字檢查），在檔案最上層寫 `ai_moderation: false`。
- 按「停止投票」後，「**顯示回答**」會列出每一則原本輸入的回答。自動隱藏的回答放在「已隱藏 (n)」底下。這也會顯示在投影畫面上，所以按之前請先確認。

**排序回答（`sort_answers`）。** 給文字題一句指示，按「停止投票」後 AI 就會幫回答排序：

- **挑選：** `sort_answers: "選出最有創意的 3 個回答"`。「顯示回答」會先列出這 3 個選出的回答並加上醒目標示，接著一行「其他回答」和其餘的回答。幾則意思相同的回答算同一個想法，所以選出的 3 個是 3 個不同的想法。
- **排名：** `sort_answers: "最實用的排最前面"`。所有回答依這個順序編號，不加醒目標示。
- 最上面有一行短短的說明，說明這個順序代表什麼（例如「最有創意的前 3 名」），使用題目檔的 `language`。
- 排序在最後一次分組之後立刻執行，通常要 5 到 20 秒（回答清單在作答時也會排序；見下面的「回答清單」）。如果在完成前打開「顯示回答」，清單會顯示「排序中…」，排序結果一到就自己重新排列。如果失敗兩次，清單會顯示「無法排序」，並保持原本的順序。
- AI 只負責排序：它不能新增、刪除或改寫任何回答，自動隱藏的回答也不會送給它。
- 它用的模型比分組強：Claude 用 Sonnet，Antigravity 用 `gemini-4-hydrogen-medium`（或你的 `--ai-model`）。用 AI API 時：有設定 `SIMPLE_ARS_AI_SORT_MODEL` 就用它，否則用和分組相同的模型（`--ai anthropic` 沒有設定模型時：`claude-sonnet-5-5`）。
- 沒有 AI CLI 時，回答維持收到的順序。
- `answers.csv` 的 `rank` 欄會記下這個順序。

**回答清單（`word_cloud: false`）。** 文字題加上 `word_cloud: false`，投影畫面在投票中和停止後都會列出回答，不顯示文字雲。

- 沒有 `sort_answers` 時，最新的回答在最上面，所以回答進來時清單會跟著動。
- 有 `sort_answers` 時，AI 在作答期間就會排序，最多每 20 秒一次，停止後再排一次。上次排序之後才進來的回答放在最上面，最新的在前，等下一次排序。重新排序時，編號和最上面那行說明會保留。
- AI 審核開啟時（預設），回答要等 AI 檢查過才會顯示，通常 5 到 15 秒；等待中的回答，清單會顯示「3 則審核中」。用 `ai_moderation: false`，或 AI 無法使用時，回答會馬上顯示。
- 點一則回答就會隱藏它。它會移到清單最後的「已隱藏 (n)」；在那裡再點一次就放回來。
- 可以用滑鼠滾輪、手指或 ↑ 和 ↓ 捲動。
- 有 `hide_results: true` 時，投票中只顯示人數，停止後才出現清單。

**每個人可以送好幾則（`multiple: true`）。** 文字題加上這個設定，每個人想送幾則都可以。每次送出後文字框會清空，手機顯示「已送出 3 則，可以再送」；送出的回答不能修改或收回。投影畫面會同時顯示回答數和人數，例如「12 則回答 · 8 人」，報告也一樣。文字雲和回答清單都可以用。

<a id="questions-from-the-audience"></a>
### 聽眾提問

演講最後想收聽眾的問題，就在一個文字題放這四個設定（`questions/sample.zh-TW.yaml` 的最後一題）：

```yaml
  - id: your-questions
    type: text
    title: "你的問題"
    time_limit: [0, 0]          # 一到這題就開放作答，不限時
    word_cloud: false           # 列出回答，不顯示文字雲
    multiple: true              # 每個人可以送好幾則
    sort_answers: "最多人問的排前面；問同一件事的放在一起"
```

按「下一題」到這一題，就會立刻開放作答，問題出現在清單裡，你邊捲動邊回答。不寫 `sort_answers` 的話，最新的問題一直在最上面。回答完按「停止投票」。停止後如果不小心按了「◀ 上一題」，再按「下一題」清單就回來了。

<a id="quiz-questions"></a>
### 測驗題

在選擇題加上 `answer:`，它就有正確答案。可以從 `questions/sample-quiz.zh-TW.yaml` 開始（匿名，一個簡短的訓練小測驗），或在派對遊戲檔裡使用 `answer:`。

```yaml
  - id: lift
    type: choice
    title: "發生火災時，你要從哪裡離開？"
    options: ["電梯", "樓梯"]
    answer: 2          # 第二個選項；也可以寫 answer: "樓梯"
```

- **答案。** 數字從 1 開始算。文字必須和某個選項的文字完全相同。在文字題或排行榜上用 `answer:` 是錯誤（「answer is only for choice questions」），數字超出 1 到選項數量的範圍也是錯誤。
- **投票中。** 投影畫面顯示選項（有編號、沒有長條）、回應數量和「停止投票後顯示結果」，和 `hide_results` 一樣。
- **停止投票後。** 正確選項的長條是綠色的，標示「正確」。在具名檔案裡，「最快」面板會變成「最快答對」，只列出答對的聽眾。
- **手機上。** 停止投票後，每支手機只顯示自己的結果：「答對了！3.1 秒」、「可惜答錯了，正確答案是：…」或「這題你沒有作答，正確答案是：…」。在具名檔案裡還會加上「你目前第 2 名 · 3 分」。手機永遠不會顯示票數、長條或其他聽眾的名字。
- **分數。** 只要檔案裡有任何一題有 `answer:`，分數就只算答對的題數。同分時，答對題目的總時間較短者勝，再來是作答題數較多者勝。文字題和沒有 `answer:` 的選擇題永遠不計分。沒有任何 `answer:` 的檔案維持原本的規則：每回答一題得 1 分。排行榜的運作方式見下方的「派對遊戲」，但匿名的測驗檔沒有排行榜；結果顯示在每支手機上，也記在檔案裡。
- **檔案。** `answers.csv` 最後有一欄 `correct`（`yes` 或 `no`；沒有答案的題目留白）。`scores.csv` 在 `answered` 後面有一欄 `correct`。

#### 可複選

選擇題可以讓每個人勾選所有符合的選項。寫不只一個答案，`answer: [1, 3]`（編號或完全相同的選項文字），或寫 `multiple: true`（可以有或沒有 `answer:`；沒有的話就是一般投票）：

```yaml
  - id: keep-clear
    type: choice
    title: "下列哪些地方或設備前面絕對不能堆放雜物？"
    options: ["逃生出口與安全梯", "滅火器", "影印機", "火警警報按鈕"]
    answer: [1, 2, 4]
```

- **手機上。** 選項上方顯示「可複選」。勾選一個或多個選項，再按「送出投票」；送出後就不能再改。停止投票後，自己的結果會列出所有正確答案。
- **投影畫面。** 題目下方也顯示「可複選」。每條長條代表作答的人當中，有多少比例勾選了這個選項，所以加起來可能超過 100%。人數是作答的人數。停止投票後，每一個正確選項都是綠色的。
- **分數。** 必須全部選對（不多不少）才得 1 分；少勾或多勾都不得分。
- **「以上皆非」。** 每個人至少要勾一個選項，所以「都不是」不能用什麼都不勾來回答：請加一個「以上皆非」之類的選項，並把它設為答案。
- **檔案。** 在 `answers.csv` 裡，`answer` 欄是勾選的選項文字，以 `; ` 分隔，`option` 欄是它們的編號，例如 `1;3`。

<a id="pictures"></a>
### 圖片

選擇題或文字題可以附一張圖，選項也可以是圖（`image:`；見[題目檔說明](https://samsonchen.github.io/simple-ars/zh-tw/question-file.html#pictures)和 `questions/sample-pictures.zh-TW.yaml`）。

- **在手機上放大。** 點圖片會在頁面裡全螢幕打開，可以用兩指縮放；點圖片永遠不算投票。點「關閉」回去。要選圖片選項，請點它的代號或圖片周圍的框。
- **手機什麼時候下載圖片。** 手機先下載你目前這一題的圖片，接著馬上下載下一題的圖片，大家還在作答時就開始。在標題頁時下載第 1 題的。下載失敗的圖片大約 2 秒後會再試一次。手機永遠不會下載下一題之後的圖片。
- **下一題已經先到了手機上。** 目前這一題投票時，下一題的圖片已經在手機上了。手機不會顯示它們，但有心的聽眾可以在瀏覽器的開發者工具裡找到。如果是要打成績的考試，請你自己判斷這是否有影響。
- **預先下載計數。** 下一題有圖片時（在標題頁時是第 1 題），狀態列最右邊會顯示一個小小的下載圖示，以及有多少支手機已經下載好全部的圖片。
  - 具名檔案：`37 / 42`：37 支手機已經有這些圖片，總數是最近 30 秒內出現過、有名字的 42 位聽眾。
  - 匿名檔案：`37`：只顯示已經有圖片的手機數。

  第一個數字等於第二個時，每支手機都有下一題的圖片了，就可以按「下一題」。離開的手機（關掉頁面或斷線）30 秒後會從兩個數字裡移除。還在下載的慢手機仍算在總數裡，所以你看得出還有人沒準備好。這個計數只有你看得到，手機上不會顯示，也只在下一題有圖片時才出現。

<a id="info-pages"></a>
### 資訊頁

資訊頁（`type: page`）是投影用的一頁：休息時間、段落標題、一張圖解。它有一個 `title`，加上 `text` 或 `image` 其中一個，不能兩個都有。見[題目檔說明](https://samsonchen.github.io/simple-ars/zh-tw/question-file.html#info-pages)、`questions/sample.zh-TW.yaml`（休息頁）和 `questions/sample-pictures.zh-TW.yaml`（一個圖片頁和一個文字頁）。

```yaml
- id: break
  type: page
  title: "休息一下 · 10:30 回來"
  text: |
    - 咖啡在 204 教室
    - 洗手間在走廊盡頭
- id: diagram
  type: page
  title: "抽水機怎麼運作"
  image: figures/my-talk/pump.png
```

- **文字頁。** 顯示標題、選填的副標題和文字，以及 QR code 和「◀ 上一題」「下一題 ▶」。以 `- ` 開頭的行會顯示成項目符號。只有標題的資訊頁可以當段落標題。
- **圖片頁。** 圖片填滿整個畫面，保持原本的比例。畫面上不會有 QR code、場次代碼、標誌或出處那一行，只有「上一題」「下一題」按鈕、「上一題」下方一個小小的通道狀態框，以及下一題有圖片時「下一題」下方的下載計數。它們在頁面打開時和滑鼠移動時短暫出現，滑鼠停在它們上面時會一直顯示；滑鼠停在別處 0.3 秒後淡出。在觸控螢幕上，點一下會顯示 3 秒；隱藏時點一下只會讓它們出現。標題不會顯示在畫面上；終端機和報告會用到它。晚到的人在圖片頁看不到 QR code，所以還有人在加入時，請切到文字頁或題目再顯示。
- **圖片大小。** 圖片照原樣顯示，不會縮小。請用投影機的尺寸，大約 1920×1080。`--check` 會印出像這樣的一行：`Info-page pictures: 1, 2.1 MB in all (presenter only, not shrunk)`。
- **按鈕。** 只有「◀ 上一題」和「下一題 ▶」。資訊頁不投票，也不計分。
- **手機。** 只顯示等待畫面，不會出現這一頁的任何內容。手機永遠不會下載資訊頁的圖片。具名檔案裡，還沒有名字的聽眾仍然可以輸入名字。
- **報告。** 資訊頁只列出它的標題。

<a id="party-games-named-mode"></a>
### 派對遊戲：具名模式

在檔案最上方（`language` 下面）加上 `audience: named`，就變成派對遊戲。可以從 `questions/sample-party.zh-TW.yaml` 開始：一個簡短的婚禮遊戲，有三個選擇題、一個文字題、一個中場排行榜和一個最終排行榜。

```yaml
audience: named

questions:
  - id: halftime
    type: scoreboard
    title: "中場排行榜"
    subtitle: "目前誰領先？"
```

- **名字。** 手機會先要求輸入名字。名字要 1 到 20 個字。兩位聽眾可以同名；第二位會顯示成「小美 (2)」。你還在標題頁時，聽眾可以在手機上點「修改」換一個名字，各處會同時更新。你一進入題目，名字就固定了。晚到的聽眾仍然要輸入一次名字，名字被退回的聽眾隨時都能再選一個。沒有名字的手機不能作答。
- **名字檢查。** 和文字雲同一個 AI（Claude Code、Antigravity、Codex 或你設定的 AI API）會分批檢查新名字，標準和回答一樣：辱罵、仇恨、色情或針對個人的名字會被拒絕。名字還沒檢查完，或被拒絕時，投影畫面會改顯示「聽眾 7」；被拒絕的聽眾會在手機上看到「請換一個名字」。沒有手動隱藏名字的按鈕。如果 AI 連續失敗三次或沒有安裝，名字會不經檢查直接顯示，狀態列會顯示「名字未經檢查」。
- **不檢查名字。** 預設會檢查名字（`ai_moderation: true`）。在 `audience: named` 下面加上 `ai_moderation: false` 就會跳過檢查：聽眾一輸入，名字就馬上出現在投影畫面，不用等待，也不會有警告。這時 AI 也不會隱藏任何文字回答。適合你認識的班級，想讓名字快點出現、不需要過濾的時候。
- **標題頁。** 列出已經加入的聽眾（「12 位聽眾」，最多 30 個名字，最新的會淡入）。
- **停止投票後。** 「最快」面板顯示最快的 5 位聽眾，從第 5 名到第 1 名，第 1 名比較大；QR code 會變小，但仍然在。時間由伺服器計算，從按「開始投票」到聽眾作答。文字題的「顯示回答」會在每則回答旁顯示名字。
- **排行榜。** `type: scoreboard` 的項目（一個 `title`、一個選填的 `subtitle`，其他都沒有）在你切到它時顯示前 10 名：第 10 到第 4 名一起出現，然後第 3、2、1 名一次揭曉一位，第 1 名比較大。中場放一個，最後放一個。只有 `audience: named` 時才能用排行榜。手機會顯示一段簡短的等待訊息。
- **分數。** 聽眾每回答一題得 1 分（在有 `answer:` 的檔案裡，每答對一題得 1 分；見「測驗題」）。同分時總時間較短者勝。每一題只算一次：算你第一次停止的那一輪。如果你按「清除投票」再跑一次，就改算新的那一輪；沒有按「清除投票」就回到某一題，不會有新的分數。「清除投票」會移除那一題的分數，所以下一次停止的那一輪會算分（如果你沒有停止新的一輪就離開，那一題就沒有人得分）。
- **檔案。** 只存在你筆電上的 `runs/<日期-時間>/` 裡：`answers.csv` 的 `name` 欄是聽眾的名字，`names.csv` 列出每個輸入過的名字和檢查結果，`scores.csv` 是排行榜。手機永遠看不到票數或其他聽眾的名字，只看得到自己的測驗結果。

<a id="status-line"></a>
### 狀態列

講者畫面最下方那一行：左邊是 tunnel 狀態，中間是製作者資訊，下一題有圖片時，右邊是預先下載計數（下載圖示和數字）。

| 文字 | 意思 |
|---|---|
| Public URL ready | 任何地方的手機都連得到你。 |
| 下載圖示 37 / 42（最右邊） | 有多少支手機已經下載好下一題的圖片；見上方的「圖片」。 |
| Tunnel starting… / Tunnel reconnecting… | 請等一下；手機現在可能連不到你。 |
| Public URL not reachable from this laptop yet | 通常是筆電自己查詢網址比較慢；手機通常沒問題。大約一分鐘內會消失。 |
| Public URL may not pass votes — check the tunnel | 你自己的通道或 proxy（`--public-url`、`--cloudflare-tunnel-config`）有回應，但投票可能傳不過去。用手機送一票試試；如果沒收到，檢查通道設定，或改用 Quick Tunnel。 |
| Same Wi-Fi only (--no-tunnel) | 只有同一個網路的手機能加入。 |
| AI grouping unavailable — showing raw answers | 文字題顯示原本輸入的回答。見「疑難排解」。 |
| 名字未經檢查 | 只限具名檔案：AI 名字檢查沒有運作，聽眾名字未經檢查就顯示。 |
| Server not responding… | 程式停了，或筆電負荷太重。 |

如果 tunnel 重新啟動，它的網址會改變。QR code 會自己更新，並出現琥珀色橫幅「通道已重新啟動，聽眾需要重新掃描」。請大家重新掃描。

---

<a id="5-what-the-audience-sees"></a>
## 5. 聽眾看到什麼

1. 他們掃 QR code（或打開網址、輸入場次代碼）。手機會進到你目前的那一題；如果你還在標題頁，就等待。
2. 你已經在某一題、但還沒開始時：顯示題目和「等待講者開放投票」。
3. 投票中：可以點的選項，或一個文字框，然後一個「送出」按鈕。可複選題要勾選所有符合的選項，再按「送出投票」。
4. 送出後：「已收到你的投票，謝謝」。有 `multiple: true` 的文字題則是文字框清空，顯示「已送出 1 則，可以再送」。
5. 你換到另一題時，他們的頁面會跟過去。
6. 在排行榜或資訊頁上：顯示等待畫面。

手機的網路允許時，開始投票和停止投票會立刻出現在手機上；其他手機每 2 秒檢查一次。Quick Tunnel 適合 100 人左右的聽眾；人數更多時，請使用你自己的 Cloudflare named tunnel（`--cloudflare-tunnel-config`，見 [tunnel-setup.md](tunnel-setup.md)（英文）§2）。

手機永遠看不到結果。這個頁面不會開其他分頁、不會要求權限、不會發出聲音，也不會在背景執行。

---

<a id="6-after-the-talk"></a>
## 6. 演講之後

每次執行都有自己的資料夾 `runs/<日期-時間>/`：

| 檔案 | 內容 |
|---|---|
| `sessions.csv` | 每一輪一列，在清除那一輪、換到其他項目或結束執行時寫入：題目、開始和停止時間、總數、結果。可以用 Excel 開啟，中文也沒問題。 |
| `answers.csv` | 每一則回答（選擇和文字），包括分組後的詞、主題、是否被隱藏，以及題目有 `sort_answers` 時的 `rank`。最後幾欄是 `name`（匿名執行時留白）、`seconds`（從按「開始投票」到作答的時間）、`option`（選擇題的選項編號）和 `correct`（有 `answer:` 的題目是 `yes` 或 `no`，其他留白）。 |
| `names.csv` | 具名執行：每個輸入過的名字一列（`device_id`、`guest_number`、`name`、`check`、`reason`、`set_at`、`current`）。 |
| `scores.csv` | 有排行榜的具名執行：`place`、`name`、`device_id`、`points`、`answered`、`correct`、`total_seconds`。顯示排行榜時和執行結束時寫入。 |
| `events.jsonl` | 每個操作和每一票，依先後順序。 |
| `ai_calls.jsonl` | 每次 Claude 呼叫的完整內容：prompt、輸出、時間、費用、錯誤。 |
| `state.json` | 執行進行到哪裡，每次變更後都會儲存。 |
| `questions/` | 題目檔和圖片的副本，是執行開始時的樣子。報告會用這份副本。 |
| `run.lock` | simple-ars 開著這個資料夾時才有。 |
| `ars_report_<日期-時間>.pdf` | PDF 報告，如果你有產生的話（見下方）。 |

**PDF 報告。** 按下 Ctrl-C 時，simple-ars 會問：

```
Make a PDF report of this run with an AI summary? [y/N]
```

直接按 Enter 就是不要。輸入 `y` 會產生一份報告，內容有：

- 題目數和回應數，以及大約有多少支手機作答（simple-ars 只看得到有作答的手機，所以只打開頁面的手機不算在內）；
- AI 寫的整場簡短摘要，以及每一題的摘要，並標示是 AI 寫的；
- 每個投票的結果長條圖，以及每個文字題的主題和每一則回答，依 AI 的順序排列，選出的回答會醒目標示。

在有聽眾名字的執行裡，報告最後每一題都有一個表格：每位聽眾的名字、回答、是否答對（只限測驗題），以及花了幾秒，最快的排最前面。

報告使用題目檔的 `language`：`en` 是英文，`zh-TW` 是繁體中文，`bilingual` 是兩種都有（標題寫成「English / 中文」，句子是英文在上、中文在下）。AI 摘要也照同樣的設定，之後才產生的報告也一樣。

摘要是針對所有回答再多一次 AI 呼叫，用 Sonnet（Antigravity、Codex 和 AI API 用它們的排序模型）。通常要 10 到 30 秒，用 Antigravity 包括安全測試可能要一分鐘；慢的本機模型可能更久。如果失敗，報告就不含摘要。這次呼叫和其他呼叫一樣存在 `ai_calls.jsonl`。如果演講時 AI 分組無法使用，問題會變成 `Make a PDF report of this run?`，報告也不會有摘要。

要之後再產生報告，或重新產生（例如登入 Claude 之後）：

```bash
uv run simple-ars-report runs/20261204-140544             # 用這次執行所用的 AI 寫摘要
uv run simple-ars-report                                  # runs/ 底下最新的一次執行
uv run simple-ars-report runs/20261204-140544 --no-ai     # 只有結果，不呼叫 AI
uv run simple-ars-report runs/20261204-140544 --ai antigravity
uv run simple-ars-report runs/20261204-140544 --ai codex
uv run simple-ars-report runs/20261204-140544 --ai openai      # 或 anthropic；讀同一個 .env
```

如果有一次執行沒有正常結束（例如演講途中電腦關機了），`simple-ars-report` 會先用 `state.json` 把它收尾，不會呼叫 AI，並顯示 `This run did not stop (the computer may have shut down). Finished it from state.json: N questions with answers.`，然後再產生報告。如果演講後修改過題目檔，使某一題的回答對不上，那些回答會照原本記錄的內容寫入，工具也會說明。舊版 simple-ars 的執行資料夾沒有題目檔的複本，工具會說明它用了哪一個檔案。simple-ars 還在這個資料夾上執行時，這個工具會顯示 `This run is still going. Stop simple-ars first, then make the report.`

它會寫出 `runs/20261204-140544/ars_report_20261204-140544.pdf`（用 `--out FILE` 可以存到別的地方）。PDF 由 Chrome、Edge、Chromium 或 Brave 列印，不會開出視窗。如果都沒有安裝，會得到同樣內容的 HTML 檔：用瀏覽器打開，再列印成 PDF。要指定瀏覽器，請把 `SIMPLE_ARS_BROWSER` 設成它的路徑。Linux 通常只有 Firefox，它不能列印這份 PDF：請安裝 Chromium（`sudo apt install chromium-browser` 或 `sudo snap install chromium`）。Google Chrome 沒有 ARM64 Linux 版，所以 ARM 電腦請用 Chromium。

---

<a id="7-ai-grouping-and-cost"></a>
## 7. AI 分組和費用

文字題會用你自己的 Claude 登入，以 Haiku 模型呼叫 `claude -p`（用 `--ai antigravity` 時是 `agy -p`，用 `--ai codex` 時是 `codex exec`，見第 1 節）。回答陸續進來時，最多每 5 秒呼叫一次，按「停止投票」後如果有新回答，再呼叫一次。回答很多的題目會用到幾十次呼叫；每一次都算進你 Claude 方案的用量。

有 `sort_answers` 的題目在按「停止投票」後多一次呼叫，用 Sonnet 而不是 Haiku（Antigravity：`gemini-4-hydrogen-medium`；Codex：中等推理強度）。大約要 5 到 20 秒。回答清單（`word_cloud: false`）在作答期間也會排序，最多每 20 秒一次。

終端機每次呼叫印一行，例如：

```
[14:40:08] AI round 1 [one-word]: grouping 13 answers with claude -p…
[14:40:21] AI round 1: done in 12.7s: 9 terms, 4 themes, 0 hidden
```

用 Antigravity 時，每次呼叫大約 5 到 10 秒，`ai_calls.jsonl` 記錄的是 token 用量而不是費用；用量算進你 Google 方案的額度。用 Codex 時，每次呼叫大約 4 到 6 秒，`ai_calls.jsonl` 記錄的是 token 用量，用量算進你 ChatGPT 方案的額度。

用 AI API（`--ai openai` 或 `--ai anthropic`，見第 1 節）時，`ai_calls.jsonl` 會記錄每次呼叫用了多少 token。雲端 API 會向你的帳號收費；本機模型每次呼叫不用錢，但通常比較慢。Anthropic 的 Haiku 分組要 1 到 3 秒；大型本機模型可能要 20 秒左右，在那之前文字雲顯示原始回答。

如果 AI 沒有安裝、沒有登入、連不上，或同一輪連續失敗 3 次，那一輪就顯示原本輸入的回答。投票不受影響。

---

<a id="8-before-every-talk"></a>
## 8. 每次演講前

預留 10 分鐘：

1. 確認 `claude -p "Reply with the word OK."` 會印出 `OK`（用 `--ai antigravity` 時是 `agy -p "Reply with the word OK."`，用 `--ai codex` 時是 `codex exec --skip-git-repo-check "Reply with the word OK."`；見第 1 節）。用 AI API 時，確認 `.env` 在你啟動程式的資料夾裡，而且本機模型的伺服器正在執行，這台電腦也連得到。
2. 在你要用的電腦和網路上啟動程式：會場的筆電，或你在家裡或辦公室執行時就用那台電腦（見第 3 節的「在另一台電腦上執行」）。
3. 等狀態列出現「Public URL ready」，並確認終端機顯示 `AI grouping ready`（用 Antigravity 時是 `… tools locked`，要 15 到 20 秒；用 Codex 時是 `… tools locked`，約 10 到 15 秒；用 AI API 時會寫出模型和位址）。
4. 關掉你自己手機的 Wi-Fi，用行動網路掃標題頁的 QR code。
5. 切到一題，按「開始投票」，用手機送出一票，確認有出現。
6. 對一個文字題做同樣的事，確認文字雲有出現。
7. 重新啟動程式，讓正式的執行從乾淨的狀態開始，並打開新的 Presenter 網址。

更多關於 tunnel 和會場網路的說明：[tunnel-setup.md](tunnel-setup.md)（英文）。

---

<a id="9-troubleshooting"></a>
## 9. 疑難排解

| 問題 | 解決方法 |
|---|---|
| 「cloudflared not found」 | macOS：`brew install cloudflared`。Windows：`winget install --id Cloudflare.cloudflared -e`，然後開一個新的終端機。Linux：從 https://github.com/cloudflare/cloudflared/releases/latest 下載 `cloudflared-linux-amd64`（如果 `uname -m` 顯示 `aarch64`，就下載 `cloudflared-linux-arm64`）到 `~/.local/bin`，再對它執行 `chmod +x`。或用 `--no-tunnel` 啟動，只限同一個 Wi-Fi。 |
| 關於 `~/.cloudflared/config.yaml` 的錯誤 | 這個檔案存在時，Quick Tunnel 無法啟動。上台期間先把它改名。 |
| 「Tunnel attempt 1 failed (… status 429 …); retrying」 | Cloudflare 會限制同一個網路在短時間內能建立多少個 Quick Tunnel。程式總共最多試 5 個 tunnel。如果還是失敗，請等幾分鐘再啟動，或讓筆電連手機的熱點。演講前避免連續重新啟動程式很多次。 |
| 「Tunnel failed its test; starting a new one in 3 s (try 2 of 5)」 | 不用做什麼；等一下。 |
| 「Tunnel failed: cloudflared could not create a working tunnel after 5 tries」 | 晚一點再試：Cloudflare 可能暫時拒絕從你的網路建立新的 tunnel。或讓筆電連手機的熱點，或用 `--public-url` 搭配你自己的 tunnel，或用 `--no-tunnel`（只限同一個 Wi-Fi）。 |
| Tunnel 一直沒有準備好 | 會場網路可能擋掉了它。讓筆電連手機的熱點，或用你自己的 tunnel（`--cloudflare-tunnel-config` 或 `--public-url`）。 |
| Pinggy 的訊息（`token_missing`、`token_invalid`、`connection_blocked`、`ssh_missing`） | 見 [Pinggy Pro](#pinggy-pro) 第 7 步，以及 [tunnel-setup.md](tunnel-setup.md)（英文）§3。 |
| 講者畫面說 key 不見了或過期了 | 程式以新的執行重新啟動了。打開終端機裡新的 Presenter 網址，或在欄位裡輸入 key。想讓每次執行都用同一個 key，請在 `.env` 設 `SIMPLE_ARS_PRESENTER_KEY`。 |
| 「AI grouping unavailable. claude said: Not logged in」（或關於 `claude setup-token` 的訊息） | 這台筆電上的 Claude Code 沒有登入，或登入已經過期。在終端機執行 `claude` 並登入，確認 `claude -p "hi"` 會回答，然後重新啟動程式。每次失敗呼叫的詳細內容都在 `ai_calls.jsonl`。 |
| 「AI grouping unavailable. agy -p said: … authentication required」 | 在終端機執行 `agy`，用 Google 登入，確認 `agy -p "hi"` 會回答，然後重新啟動。 |
| 「AI grouping unavailable. codex exec said: …」（沒有安裝或沒有登入） | 用 `npm install -g @openai/codex` 安裝 Codex（這需要 Node.js；在 macOS 也可以用 `brew install codex`），執行 `codex login`，確認 `codex login status` 會印出 `Logged in using ChatGPT`，然後重新啟動。 |
| 「… invalid model selection … run `agy models`」 | 你的帳號沒有預設的模型。執行 `agy models`，再用 `--ai-model <name>` 啟動。 |
| 「can't reach http://…」或「can't reach the Anthropic API」（AI API） | `SIMPLE_ARS_AI_BASE_URL` 的位址錯了，或伺服器沒有在執行，或這台電腦連不到。OpenAI 相容的伺服器可以試試 `curl <address>/models`。 |
| 「the server refused the API key」或「the API key was refused」（AI API） | 檢查 `.env` 裡的 `SIMPLE_ARS_AI_API_KEY`，或終端機裡的設定（它優先於 `.env`）。 |
| 「HTTP 404: no such model or address」（AI API） | 檢查 `SIMPLE_ARS_AI_MODEL`，以及大多數 OpenAI 相容伺服器的 `SIMPLE_ARS_AI_BASE_URL` 是否以 `/v1` 結尾。 |
| 提到 NO_PROXY 的「InvalidURL: Invalid port …」（AI API） | HTTP 函式庫讀不懂其中一個 proxy 設定（`NO_PROXY`、`HTTP_PROXY`、`HTTPS_PROXY`）；有些 VM 會在 `NO_PROXY` 裡放 `[::1]`。修正或移除那一項。同一台電腦上的伺服器（`http://127.0.0.1:…` 或 `localhost`）不使用 proxy 設定，不受影響。 |
| 「--ai openai needs a model」 | 在 `.env` 設定 `SIMPLE_ARS_AI_MODEL`，或用 `--ai-model <name>` 啟動。 |
| 分組一直失敗，顯示「timeout after 60s」（AI API） | 模型太慢，超過時間限制。調高 `SIMPLE_ARS_AI_TIMEOUT`，推理模型則可以設定 `SIMPLE_ARS_AI_REASONING_EFFORT=low`。 |
| 「safety test failed」（Antigravity） | 這個版本的 `agy` 在禁止規則下仍放行了某個工具，所以 simple-ars 不會使用它。改用 `--ai claude`，或更新 `agy` 後再試。 |
| 「safety test failed」（Codex） | 這個版本的 `codex` 仍能讀取或寫入檔案，所以 simple-ars 不會使用它。改用 `--ai claude`，或更新 `codex`（`npm install -g @openai/codex`）後再試。 |
| 手機顯示「請允許這個瀏覽器使用 Cookie 才能投票」 | 瀏覽器擋掉了 Cookie（例如某些無痕模式）。請用一般的瀏覽器分頁。 |
| 啟動時題目檔錯誤 | 看錯誤訊息；它會指出是哪一題、哪一行。確認代碼有加引號。 |
| 「Address already in use」 | 已經有另一份在執行，或改用 `--port 8001`。 |

---

<a id="10-current-limits"></a>
## 10. 目前的限制

- 程式執行中修改題目檔還不會生效；請重新啟動程式來載入修改。
- 重新啟動時會拿到新的 Quick Tunnel 網址，也是新的一次執行，所以聽眾必須重新掃描。
- Cloudflare 不保證 Quick Tunnel 的可用時間。如果需要固定網址，請看 [tunnel-setup.md](tunnel-setup.md)（英文）。
- 設計規模是同時大約 100 人。

---

Simple Audience Response System by Samson Chen, https://github.com/samsonchen/simple-ars
