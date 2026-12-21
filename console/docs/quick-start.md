# Simple-ARS Console: quick start

The console lets you make question sets and run classes from a page in your browser. The audience answers on their phones.

## 1. Download

1. Open the [simple-ars Releases page](https://github.com/samsonchen/simple-ars/releases) on GitHub.
2. Find the newest release named "Simple-ARS Console" and download the zip for your computer (X.Y.Z is the version):
   - Mac: `simple-ars-console-X.Y.Z-mac.zip`
   - Windows: `simple-ars-console-X.Y.Z-windows.zip`

## 2. Unzip it

- Windows: right-click the zip, choose **Extract All**, then **Extract**. Don't double-click files inside the zip without extracting first.
- Windows: inside the extracted folder is a folder named `simple-ars-console`. Move it somewhere that is not synced by OneDrive, for example `C:\simple-ars-console`.
- macOS: Safari unzips the download by itself. With another browser, double-click the zip in the Downloads folder (or click it in the browser's download list). A folder named `simple-ars-console` appears in Downloads. Move it wherever you want to keep it, for example your Documents folder.

On Windows, the `simple-ars-console` folder has the start file, the quick starts and a folder named `app`. On a Mac, it has **Simple-ARS Console** and the quick starts.

## 3. Start the console

Windows:

1. Double-click **Start Simple-ARS Console.bat**.
2. The first time, Windows may show "Windows protected your PC". Click **More info**, then **Run anyway**.

macOS:

1. Double-click **Simple-ARS Console** in the folder.
2. The first time, macOS asks whether you want to open an app downloaded from the internet. Click **Open**.
3. Keep the `simple-ars-console` folder: the app in it starts the console each time. The zip can be deleted.

A window with text opens. The first start installs uv, Python and the packages for your user account. This needs the internet and takes a few minutes. Later starts take a few seconds.

When it is ready, the console page opens in your browser. If you close the browser tab, start the app (or the start file) again: it opens the page of the console that is already running.

The first time, the console asks which language you want (**English** or **中文**), then offers to add the sample question sets in that language. Press **Add the samples** to get them, in a folder named **Samples**. The offer is there whenever you have no question sets. The language menu (globe icon) at the bottom of the sidebar changes the language later.

Keep the window open during class. To see how the running set is made, press **Look at the set** on **Class**: you can look at it, not change it. To quit the console, press **Stop class** on **Class** first, then close the window. On Windows, closing the window during a class leaves the class without its results files and report (press **Make report** in **Results** to finish it later).

To run the class from your phone, open **Class** in the sidebar, click **Run the class from my phone**, scan the QR code with your phone, and hold the phone sideways.

## 4. Joining over the internet

The audience joins through Cloudflare's `cloudflared`. The console downloads it by itself at the first start (the window shows "Downloading cloudflared"). If that download fails, for example on a network that blocks GitHub, the **Class** page shows a **Download cloudflared** button: click it to try again. You can also install it yourself:

- Windows (PowerShell): `winget install --id Cloudflare.cloudflared -e`
- macOS (Terminal, with [Homebrew](https://brew.sh/)): `brew install cloudflared`

The default, **Quick Tunnel (internet)**, works on any network and is for up to about 100 people; for more, use your Cloudflare named tunnel.

Under **Settings** → **How the audience joins** you can choose another way instead (an option's own fields show once you choose it):

- **My Cloudflare named tunnel**: a fixed address from your own Cloudflare tunnel. Press **Choose file…** and pick the tunnel's config file in the file dialog; the console shows the address it found, or says why the file can't be used. If you were given a tunnel zip, press **Import tunnel file (.zip)…** and choose it; the console puts its files in the `.cloudflared` folder (it makes the folder if needed) and chooses the config file. Importing again asks before replacing a different file. The console starts the tunnel when a class starts and stops it when the class ends. To set one up, see the [tunnel guide](https://github.com/samsonchen/simple-ars/blob/main/docs/tunnel-setup.md). On a Mac, press ⌘⇧. in the file dialog to show hidden folders such as `.cloudflared`.
- **My own address**: a fixed address from a tunnel you run yourself. Enter the address and the **Port on this computer** (default 8000). Keep your tunnel running during class and point it at `http://127.0.0.1` and that port.
- **Same Wi-Fi only**: for an audience on the same Wi-Fi as your computer.

Under **Settings** → **Presenter screen** you can set a **Presenter key** (at least 4 characters: letters, digits and symbols on a standard keyboard, no spaces; leave it empty for a new random key each class) and a **Port** (1024 to 65535, default 8000). The eye icon in the key field shows or hides the key. With a key saved, **Use a random key for each class** empties the key field; press **Save** to keep that (**Cancel** brings the key back). With a key and a port that stay the same, the address of the presenter screen is the same in every class, so a slide that shows it keeps working. The port is used for classes with a Quick Tunnel or Same Wi-Fi only; with **My own address** or **My Cloudflare named tunnel** that choice's own port is used, and the section says which. If the port is taken by another program, the class does not start and the Class page names the port.

**Present from PowerPoint.** The simple-ars add-in for PowerPoint shows the presenter screen inside a slide. On Windows, press **Add simple-ars to PowerPoint** under **Settings** → **PowerPoint** (quit PowerPoint first, or start it again afterwards); **Remove from PowerPoint** takes it away. On a Mac, **How to add simple-ars to PowerPoint** opens the steps in your browser. During a class, the link to paste in a simple-ars slide is **Presenter page (other device)** on **Class**. Everything else about the add-in: [simple-ars for PowerPoint](https://samsonchen.github.io/simple-ars/powerpoint/).

## 5. AI (optional)

With an AI, the console can write question sets for you, group word cloud answers, and check audience names. Install one of these and sign in once:

- [Claude Code](https://claude.com/product/claude-code) (recommended). It can also read pictures and PDFs when writing questions.
- Gemini through [Antigravity](https://antigravity.google) from Google.
- ChatGPT through [Codex](https://github.com/openai/codex) from OpenAI. A ChatGPT account works, even a free one. Installing it with npm needs [Node.js](https://nodejs.org); on macOS `brew install codex` does not.
- An API key from Anthropic or an OpenAI-compatible service.

To install and sign in: on Windows, open **PowerShell** from the Start menu; on macOS, open **Terminal** (in Applications → Utilities). Paste the lines for the AI you want, press Enter, and follow what it says. The console uses that sign-in; it never asks for a password.

Claude Code:

```
# Windows (PowerShell)
irm https://claude.ai/install.ps1 | iex
# macOS (Terminal)
curl -fsSL https://claude.ai/install.sh | bash

# Windows: close PowerShell and open a new one first
claude    # sign in, then quit
```

Gemini (Antigravity):

```
# Windows (PowerShell)
irm https://antigravity.google/cli/install.ps1 | iex
# macOS (Terminal)
curl -fsSL https://antigravity.google/cli/install.sh | bash

# Windows: close PowerShell and open a new one first
agy       # choose Google OAuth, sign in, then quit
```

ChatGPT (Codex):

```
npm install -g @openai/codex
# macOS with Homebrew instead: brew install codex

# Windows: close PowerShell and open a new one first
codex login    # sign in with your ChatGPT account
```

Then open **Settings** → **AI**, choose the AI (for an API key, also fill in its fields), and press **Save**. Until you choose, the console uses Claude Code if it works, then Gemini, then ChatGPT (Codex), then the API key. Press **Check again** after installing.

To turn a quiz sheet you already have into a question set, open **Write with AI**, attach the sheet as a PDF or a photo (PNG, JPEG, HEIC and other pictures; up to 4 files), and write "Convert this quiz sheet into a question set." The AI types each question and its options, and cuts out each figure a question needs (a diagram, a chart, a photo). Check every picture in the preview before you press **Accept**; if one is cut badly, say so in the box below the preview (for example "the picture for question 2 cuts off the battery"), without attaching the sheet again. Word and PowerPoint files: save them as PDF first. This needs Claude Code, or an OpenAI-compatible service whose model can read pictures.

Without an AI, everything else works: you make and edit sets yourself, import question files, and run classes. Word clouds show the answers as typed, and audience names are shown as typed.

## 6. Your sets and results

Your sets, results and settings are kept in your user folder, not in the console folder:

- Windows: `%APPDATA%\simple-ars-console`
- macOS: `~/Library/Application Support/simple-ars-console`

Each question set is a `.yaml` file in the question sets folder, at first the `sets` folder in the data folder. To keep your sets in Dropbox, Google Drive or iCloud, open **Settings** → **Question sets folder**, press **Choose folder…**, pick a folder, then press **Move my sets there** or **Use this folder as it is**. **Open folder** shows the folder on your computer; **Use the default folder** goes back to the console's own folder.

**Folders.** A line above the list shows the open folder (**Top level** is the top). Click a folder to open it, and a part of that line to go back up. **New folder**, **Import a set** and **New set** are at the top right of the page. **New folder** makes a folder in the open folder, and **New set**, **Import a set** and **Write with AI** put new sets there. Each set row has **Use in class** and **Edit**, and a **⋯** menu with **Change with AI**, **Export**, **Duplicate**, **Rename file** and **Delete**. Folder rows have a **⋯** menu with **Rename** and **Delete**. Tick sets and folders, then press **Move to…** or **Delete**; deleted items go to the Trash (the Recycle Bin on Windows). A deleted set's pictures go there too, as separate files: put them back with the set. A set moves with its pictures. A set that the running class uses shows **In class now**; **Edit** opens it to look at, not to change. The folders are real folders in the question sets folder: a `.yaml` question file you put there yourself shows up in the list.

Past classes are listed in **Results**, newest first. Each row has **Open folder** and a main button, **Open report** (or **Make report** when there is no report yet); the **⋯** menu has **Make report again** and **Delete**. If a class shows **Did not stop**, for example because the computer shut down during class, press **Make report**: the console finishes the class and makes its report. **Delete** (in the **⋯** menu) moves a class to the Trash (the Recycle Bin on Windows); to get it back, put it back from there.

**Search.** Each search ignores capital letters and shows matches as you type.

- **Question sets**: the field next to the folder line searches every folder. It finds the sets that have all the words you type, in any order, in their title, file name, folder name or the questions and options inside the set, and the folders whose name has them. Each match shows its folder. It shows at most 200 matches: type more words to narrow them down. Press Escape or empty the field to go back to the open folder.
- **Class**: in the **Question set** picker, type in the field at the top to find a set in any folder by its title, file name or folder name. Here the text must appear as you typed it.
- **Results**: the field above the list keeps the classes whose title, question file name, date and time as shown on the row (for example "Dec 18, 9:28 AM") or folder name (for example `20261218-092812`) has the text as you typed it. It does not search the questions or the audience's answers. Press Escape or × to clear it.

## 7. Updating

The console tells you when a newer version is available. To update:

1. Quit the console (close its window).
2. Download the newer zip from the Releases page and unzip it.
3. Delete the old `simple-ars-console` folder and put the new one in its place.

Your sets and results stay where they are. The first start of a new version takes a little longer.

## 8. Removing the console

To remove everything the console put on your computer:

1. To keep your sets or results, copy them first: open **Settings** → **Other** → **Open data folder**, and copy the `sets` and `runs` folders somewhere else. If you chose another question sets folder in **Settings**, your sets are there instead.
2. Quit the console (close its window).
3. Delete the `simple-ars-console` folder you unzipped, and the downloaded zip.
4. Delete the data folder (your sets, results and settings): `%APPDATA%\simple-ars-console` on Windows, `~/Library/Application Support/simple-ars-console` on macOS.
5. Remove uv and the Python it installed. Skip this step if another program of yours uses uv, or if `.local/bin/uv` (Windows: `.local\bin\uv.exe`) is not in your user folder: then the console did not install it. Open **Terminal** (macOS) or **PowerShell** (Windows), paste the lines for your computer and press Enter:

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

Leave the `.local/bin` folder and its place in your PATH: other programs, such as Claude Code, may use it.

Claude Code, Antigravity, Codex and `cloudflared` from Homebrew or winget are separate programs; remove them as their own instructions say, if you no longer need them.

## If something goes wrong

Open **Settings**, find **Other**, and press **Save logs for support**. The console makes one zip file and shows where it is; press **Open folder** to find it. Send that file when you ask for help, for example in a new issue on the [simple-ars Issues page](https://github.com/samsonchen/simple-ars/issues). It holds no API keys, sets or the audience's answers.

## More to read

- [simple-ars website](https://samsonchen.github.io/simple-ars/): what simple-ars does, with pictures.
- [The console on the website](https://samsonchen.github.io/simple-ars/console.html) and [this quick start on the website](https://samsonchen.github.io/simple-ars/console-quick-start.html).
- [User manual](https://github.com/samsonchen/simple-ars/blob/main/docs/user-manual.md): every question type, the presenter screen, the presenter key and showing the presenter screen on your slides.
- [Question file reference](https://samsonchen.github.io/simple-ars/question-file.html): every setting a question set can have.
- [Tunnel guide](https://github.com/samsonchen/simple-ars/blob/main/docs/tunnel-setup.md): a fixed address of your own with Cloudflare.
- [What's new in the console](https://github.com/samsonchen/simple-ars/blob/main/console/CHANGELOG.md) and [what's new in simple-ars](https://github.com/samsonchen/simple-ars/blob/main/CHANGELOG.md).
- [Downloads (Releases page)](https://github.com/samsonchen/simple-ars/releases) and [questions and problems (Issues page)](https://github.com/samsonchen/simple-ars/issues).
