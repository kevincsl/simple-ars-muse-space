# Simple-ARS 主控台：快速入門

主控台讓你在瀏覽器的頁面上製作題組、帶領上課。聽眾用手機作答。

## 1. 下載

1. 打開 GitHub 上的 [simple-ars 發行頁面（Releases）](https://github.com/samsonchen/simple-ars/releases)。
2. 找到最新一個名為「Simple-ARS Console」的版本，下載適合你電腦的 zip 檔（X.Y.Z 是版本號碼）：
   - Mac：`simple-ars-console-X.Y.Z-mac.zip`
   - Windows：`simple-ars-console-X.Y.Z-windows.zip`

## 2. 解壓縮

- Windows：在 zip 檔上按右鍵，選「解壓縮全部」（Extract All），再按「解壓縮」。請先解壓縮，不要直接在 zip 檔裡面點兩下開檔案。
- Windows：解壓縮出來的資料夾裡有一個名為 `simple-ars-console` 的資料夾。請把它移到 OneDrive 不會同步的地方，例如 `C:\simple-ars-console`。
- macOS：Safari 會自動解壓縮下載的檔案。用其他瀏覽器的話，在「下載項目」資料夾裡的 zip 檔上點兩下（或在瀏覽器的下載清單裡點它）。「下載項目」裡會出現一個名為 `simple-ars-console` 的資料夾。把它移到你想放的地方，例如「文件」資料夾。

Windows 的 `simple-ars-console` 資料夾裡有啟動檔、快速入門（英文和中文），以及一個名為 `app` 的資料夾。Mac 的資料夾裡有「Simple-ARS Console」和快速入門。

## 3. 啟動主控台

Windows：

1. 在「Start Simple-ARS Console.bat」上點兩下。
2. 第一次可能會出現 SmartScreen 的「Windows 已保護您的電腦」。按「其他資訊」，再按「仍要執行」。

macOS：

1. 在資料夾裡的「Simple-ARS Console」上點兩下。
2. 第一次，macOS 會問你要不要打開從網路下載的 App。按「打開」。
3. 請保留 `simple-ars-console` 資料夾：每次都用裡面的 App 來啟動主控台。zip 檔可以刪掉。

會出現一個顯示文字的視窗。第一次啟動會為你的使用者帳號安裝 uv、Python 和套件，需要連上網路，大約要幾分鐘。之後每次啟動只要幾秒鐘。

準備好後，瀏覽器會打開主控台的頁面。如果你關掉了瀏覽器分頁，再啟動一次 App（或啟動檔），就會打開正在執行的主控台頁面。

第一次啟動時，主控台會問你要用哪種語言（「English」或「中文」），接著問要不要加入該語言的範例題組。按「加入範例」就會加入，放在「範例題組」資料夾裡。只要沒有任何題組，就會看到這個問題。之後想換語言，用左側欄底部的語言選單（地球圖示）。

上課時請保持這個視窗開啟。想看正在用的題組是怎麼設定的，可以在「上課」按「查看題組」：只能查看，不能修改。要結束主控台，請先在「上課」按「結束上課」，再關閉視窗。在 Windows 上，上課中直接關閉視窗，這堂課的結果檔和報告不會寫好（之後可在「結果」按「產生報告」補上）。

想用手機操作課程，請在左側欄打開「上課」，按「用手機操作課程」，用手機掃描 QR code，並把手機轉成橫向。

## 4. 透過網路加入

聽眾透過 Cloudflare 的 `cloudflared` 加入。主控台第一次啟動時會自己下載它（視窗會顯示「正在下載 cloudflared」）。如果下載失敗，例如網路擋住了 GitHub，「上課」頁面會出現「下載 cloudflared」按鈕，按一下再試一次。也可以自己安裝：

- Windows（PowerShell）：`winget install --id Cloudflare.cloudflared -e`
- macOS（終端機，需要 [Homebrew](https://brew.sh/)）：`brew install cloudflared`

預設的「Quick Tunnel（網路）」任何網路都可以用，適合 100 人左右；人更多時請用你的 Cloudflare 具名 tunnel。

到「設定」→「聽眾如何加入」也可以改選其他方式（選了某個方式，才會顯示它自己的欄位）：

- 「我的 Cloudflare 具名 tunnel」：你自己的 Cloudflare tunnel 的固定網址。按「選擇檔案…」，在檔案對話框選這個 tunnel 的設定檔；主控台會顯示它找到的網址，或說明這個檔案為什麼不能用。如果你拿到的是 tunnel 的 zip 檔，按「匯入 tunnel 檔案（.zip）…」並選擇它；主控台會把裡面的檔案放進 `.cloudflared` 資料夾（沒有這個資料夾就會建立），並選好設定檔。再次匯入時，如果有不同的檔案要被取代，會先問你。主控台會在課程開始時啟動這個 tunnel，課程結束時停止它。設定方法請看 [tunnel 說明](https://github.com/samsonchen/simple-ars/blob/main/docs/tunnel-setup.md)。在 Mac 上，於檔案對話框按 ⌘⇧. 可以顯示隱藏的資料夾，例如 `.cloudflared`。
- 「我自己的網址」：你自己執行的 tunnel 的固定網址。填入網址和「這台電腦的連接埠」（預設 8000）。上課時讓你的 tunnel 保持執行，並指向 `http://127.0.0.1` 和這個連接埠。
- 「只限相同 Wi-Fi」：聽眾和你的電腦在同一個 Wi-Fi 時使用。

到「設定」→「簡報畫面」可以設定「講者金鑰」（至少 4 個字元，只能用標準鍵盤上的英文字母、數字和符號，不可有空格；留空則每堂課使用新的隨機金鑰）和「連接埠」（1024 到 65535，預設 8000）。金鑰欄位裡的眼睛圖示可以顯示或隱藏金鑰；已儲存金鑰時，按「每堂課使用隨機金鑰」會清空金鑰欄位，再按「儲存」才會保存（按「取消」則恢復原來的金鑰）。金鑰和連接埠固定不變，簡報畫面的網址每堂課都一樣，簡報檔裡嵌入的簡報畫面就能一直使用。連接埠只用於 Quick Tunnel 或只限相同 Wi-Fi 的課堂；選「我自己的網址」或「我的 Cloudflare 具名 tunnel」時，使用那個選項自己的連接埠，這一節會說明是哪一個。如果連接埠被其他程式占用，課堂不會開始，「上課」頁面會指出是哪個連接埠。

**從 PowerPoint 簡報。**simple-ars 的 PowerPoint 增益集會在投影片裡顯示簡報畫面。在 Windows 上，到「設定」→「PowerPoint」按「把 simple-ars 加到 PowerPoint」（先結束 PowerPoint，或之後重新啟動它）；按「從 PowerPoint 移除」就會拿掉。在 Mac 上，按「如何把 simple-ars 加到 PowerPoint」會在瀏覽器中打開步驟。上課時，要貼到 simple-ars 投影片的連結是「上課」頁面上的「簡報者頁面（其他裝置）」。增益集的其他說明請看 [simple-ars for PowerPoint](https://samsonchen.github.io/simple-ars/powerpoint/zh-tw/)。

## 5. AI（選用）

有 AI 的話，主控台可以幫你寫題組、把文字雲的答案分組，以及檢查聽眾的名字。安裝下面其中一個並登入一次：

- [Claude Code](https://claude.com/product/claude-code)（建議）。出題時也能讀圖片和 PDF。
- 透過 Google 的 [Antigravity](https://antigravity.google) 使用 Gemini。
- 透過 OpenAI 的 [Codex](https://github.com/openai/codex) 使用 ChatGPT。ChatGPT 帳號就可以，免費的也行。用 npm 安裝需要 [Node.js](https://nodejs.org)；在 macOS 用 `brew install codex` 則不需要。
- Anthropic 或相容 OpenAI 的服務的 API 金鑰。

安裝並登入：Windows 從「開始」選單打開 **PowerShell**；macOS 打開**終端機**（在「應用程式」→「工具程式」裡）。貼上你要的 AI 那幾行，按 Enter，照畫面的說明做。主控台會使用這個登入，不會要你輸入密碼。

Claude Code：

```
# Windows（PowerShell）
irm https://claude.ai/install.ps1 | iex
# macOS（終端機）
curl -fsSL https://claude.ai/install.sh | bash

#（Windows：先關掉 PowerShell，再開一個新的）
claude    # 登入後離開
```

Gemini（Antigravity）：

```
# Windows（PowerShell）
irm https://antigravity.google/cli/install.ps1 | iex
# macOS（終端機）
curl -fsSL https://antigravity.google/cli/install.sh | bash

#（Windows：先關掉 PowerShell，再開一個新的）
agy       # 選 Google OAuth，登入後離開
```

ChatGPT（Codex）：

```
npm install -g @openai/codex
# macOS 用 Homebrew 的話改用：brew install codex

#（Windows：先關掉 PowerShell，再開一個新的）
codex login    # 用 ChatGPT 帳號登入
```

接著打開「設定」→「AI」，選擇要用的 AI（使用 API 金鑰時也要填好欄位），再按「儲存」。還沒選擇之前，主控台會先用可以使用的 Claude Code，再來是 Gemini，然後是 ChatGPT（Codex），最後是 API 金鑰。安裝好後按「重新檢查」。

想把手上現有的考卷變成題組：打開「AI 出題」，把考卷以 PDF 或照片附加上去（PNG、JPEG、HEIC 等圖片，最多 4 個檔案），再寫「把這份考卷轉成題組。」AI 會打出每一題和選項，並把題目需要的圖（電路圖、圖表、照片）一張張剪下來。按「接受」之前，請在預覽裡看過每一張圖；有哪張剪得不好，就在預覽下方的欄位說明（例如「第 2 題的圖把電池剪掉了」），不用再附加一次考卷。Word 和 PowerPoint 檔請先另存成 PDF。這個功能需要 Claude Code，或是模型能讀取圖片的相容 OpenAI 服務。

沒有 AI，其他功能都能用：自己製作和編輯題組、匯入題目檔、帶領上課。文字雲會照聽眾輸入的樣子顯示答案，聽眾名字也照輸入的樣子顯示。

## 6. 你的題組和結果

題組、結果和設定都存在你的使用者資料夾，不在主控台的資料夾裡：

- Windows：`%APPDATA%\simple-ars-console`
- macOS：`~/Library/Application Support/simple-ars-console`

每個題組是題組資料夾裡的一個 `.yaml` 檔，一開始是資料資料夾裡的 `sets` 資料夾。想把題組放在 Dropbox、Google 雲端硬碟或 iCloud：打開「設定」→「題組資料夾」，按「選擇資料夾…」選好資料夾，再按「把我的題組移過去」或「直接使用這個資料夾」。「開啟資料夾」會在電腦上打開這個資料夾；「使用預設資料夾」會改回主控台自己的資料夾。

**資料夾。**清單上方有一行顯示目前開啟的資料夾（最上一層叫「最上層」）。按資料夾就會打開它，按那一行的某一段就回到那一層。「新資料夾」、「匯入題組」和「新增題組」在頁面右上角。「新資料夾」會在目前的資料夾裡建立資料夾，「新增題組」、「匯入題組」和「AI 出題」的新題組也會放在這裡。每個題組那一列有「拿去上課」和「編輯」，以及一個「⋯」選單，裡面有「用 AI 修改」、「匯出」、「複製」、「重新命名檔案」和「刪除」。資料夾那一列有「⋯」選單，裡面有「重新命名」和「刪除」。勾選題組和資料夾後，按「移到…」或「刪除」；刪除的項目會移到垃圾桶（Windows 是資源回收筒）。刪除的題組，它的圖片也會移到那裡，是分開的檔案：要放回時，請把圖片和題組一起放回。題組移動時，它的圖片會一起移動。正在上課使用的題組會顯示「上課中」；按「編輯」可以打開來查看，但不能修改。這些資料夾就是題組資料夾裡真正的資料夾：你自己放進去的 `.yaml` 題目檔也會出現在清單裡。

過去的課程列在「結果」，最新的在最上面。每一列有「開啟資料夾」和一個主要按鈕「開啟報告」（還沒有報告時是「產生報告」），「⋯」選單裡有「重新產生報告」和「刪除」。如果某堂課顯示「沒有正常結束」，例如上課時電腦關機了，請按「產生報告」：主控台會先把這堂課收尾，再產生報告。「刪除」（在「⋯」選單裡）會把這堂課移到垃圾桶（Windows 是資源回收筒），要找回來就從那裡放回。

**搜尋。**每個搜尋都不分大小寫，邊打字邊顯示結果。

- 「題組」：資料夾那一行旁邊的搜尋欄會搜尋所有資料夾：找出名稱、檔名、資料夾名稱或題組裡的題目和選項含有你輸入的每一個詞（順序不拘）的題組，以及名稱含有這些詞的資料夾。每個結果都會顯示它在哪個資料夾。最多顯示 200 個結果：多輸入幾個詞可以縮小範圍。按 Esc 或清空搜尋欄，就回到目前的資料夾。
- 「上課」：在「題組」選擇器上方的欄位輸入文字，就能用名稱、檔名或資料夾名稱找到任何資料夾裡的題組。這裡要照你輸入的文字整段相符。
- 「結果」：清單上方的搜尋欄會留下名稱、題目檔名、列上顯示的日期時間（例如「12月18日 上午9:28」）或資料夾名稱（例如 `20261218-092812`）含有你輸入文字的課程，要整段相符。它不會搜尋題目或聽眾的回答。按 Esc 或 × 清除。

## 7. 更新

有新版本時，主控台會告訴你。更新的方法：

1. 結束主控台（關閉它的視窗）。
2. 從發行頁面下載新版的 zip 檔並解壓縮。
3. 刪掉舊的 `simple-ars-console` 資料夾，把新的放在原來的位置。

你的題組和結果都會保留。新版本第一次啟動會稍微久一點。

## 8. 移除主控台

要把主控台放到電腦上的東西全部移除：

1. 想保留題組或結果的話，請先複製出來：打開「設定」→「其他」→「開啟主控台資料夾」，把 `sets` 和 `runs` 兩個資料夾複製到別的地方。如果你在「設定」選了別的題組資料夾，題組就在那個資料夾裡。
2. 結束主控台（關閉它的視窗）。
3. 刪掉你解壓縮出來的 `simple-ars-console` 資料夾，以及下載的 zip 檔。
4. 刪掉資料資料夾（你的題組、結果和設定）：Windows 是 `%APPDATA%\simple-ars-console`，macOS 是 `~/Library/Application Support/simple-ars-console`。
5. 移除 uv 和它安裝的 Python。如果你還有其他程式在用 uv，或你的使用者資料夾裡沒有 `.local/bin/uv`（Windows：`.local\bin\uv.exe`），就跳過這一步：那表示 uv 不是主控台安裝的。打開「終端機」（macOS）或 PowerShell（Windows），貼上你的電腦那幾行，按 Enter：

```
# macOS (Terminal)
~/.local/bin/uv cache clean
rm -rf "$(~/.local/bin/uv python dir)" "$(~/.local/bin/uv tool dir)"
rm ~/.local/bin/uv ~/.local/bin/uvx

# Windows (PowerShell)
$uv = "$HOME\.local\bin\uv.exe"
& $uv cache clean
Remove-Item -Recurse -Force (& $uv python dir), (& $uv tool dir)
Remove-Item "$HOME\.local\bin\uv.exe", "$HOME\.local\bin\uvx.exe", "$HOME\.local\bin\uvw.exe"
```

請保留 `.local/bin` 資料夾和它在 PATH 裡的設定：其他程式（例如 Claude Code）可能會用到。

Claude Code、Antigravity、Codex，以及用 Homebrew 或 winget 安裝的 `cloudflared` 是另外的程式；不再需要的話，請照它們自己的說明移除。

## 如果出了問題

打開「設定」，在「其他」按「儲存問題回報記錄」。主控台會產生一個 zip 檔並告訴你它在哪裡；按「開啟資料夾」就能找到。請求協助時把這個檔案寄過來，例如在 [simple-ars 的 Issues 頁面](https://github.com/samsonchen/simple-ars/issues) 開一個新的 issue。檔案裡沒有 API 金鑰、題組或聽眾的答案。

## 更多說明

- [simple-ars 網站](https://samsonchen.github.io/simple-ars/zh-tw/)：simple-ars 能做什麼，附畫面。
- [網站上的主控台介紹](https://samsonchen.github.io/simple-ars/zh-tw/console.html)和[網站上的這份快速入門](https://samsonchen.github.io/simple-ars/zh-tw/console-quick-start.html)。
- [使用手冊](https://github.com/samsonchen/simple-ars/blob/main/docs/user-manual.zh-TW.md)：每一種題目、簡報畫面、講者金鑰，以及把簡報畫面放進投影片。
- [題組檔說明](https://samsonchen.github.io/simple-ars/zh-tw/question-file.html)：題組可以設定的每一個項目。
- [通道設定指南（英文）](https://github.com/samsonchen/simple-ars/blob/main/docs/tunnel-setup.md)：用 Cloudflare 建立自己的固定網址。
- [主控台更新紀錄（英文）](https://github.com/samsonchen/simple-ars/blob/main/console/CHANGELOG.md)和 [simple-ars 更新紀錄（英文）](https://github.com/samsonchen/simple-ars/blob/main/CHANGELOG.md)。
- [下載（Releases 頁面）](https://github.com/samsonchen/simple-ars/releases)和[問題回報（Issues 頁面）](https://github.com/samsonchen/simple-ars/issues)。
