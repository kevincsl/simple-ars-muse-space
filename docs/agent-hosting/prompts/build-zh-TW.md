# 建置提示詞（中文）

用下方文字框右上角的複製按鈕複製全文，貼到您的 AI 代理人的聊天室。

```text
請在您的 VM 上幫我建置 simple-ars，包含核心程式（core）和主控台（console）。
我要在您的 App 裡直接使用主控台原本的頁面，在課堂上進行即時投票。
我的電腦不安裝任何東西。

1. 在您的 VM 上 clone https://github.com/samsonchen/simple-ars 。
2. 閱讀其中的 docs/agent-hosting/build-procedure.md，並依步驟進行。
   如果 docs/agent-hosting/platforms/ 裡有您這個 App 的資料夾，
   也請依照裡面的 README.md。
3. 請使用 clone 下來的程式和主控台頁面，不要自己另外寫一套。

我的選擇：
- 語言：繁體中文（台灣）。主控台和您給我的訊息都用繁體中文。
- AI：由您擔任，透過本機的 bridge。不使用其他 AI 服務，也不需要 API 金鑰。
- 通道（tunnel）：免費、不需要帳號的。請用 Cloudflare Quick Tunnel；如果您已經
  知道您的 VM 會擋 Cloudflare 通道，就用 Pinggy Free。不要實際連線試試看。

另外請注意：
- 需要我核准的步驟，請先告訴我，並說明用途。
- 不要請我在聊天室貼上密碼、token 或金鑰。
- 只有課堂投票本身可以有公開網址，主控台不可以。
- 不要測試通道連線：不要啟動通道、不要開課，也不要連到任何公開網址。
  我會在第一次開課時自己測試連線。

完成後請告訴我：主控台在哪裡開啟、怎麼開第一堂課來測試連線、檔案會送到哪裡，
以及哪些檢查通過、失敗或沒有測試。
```
