# Question set folders, and a question sets folder the teacher chooses (2026-12-17)

## Why

Presenters collect more and more question sets: one per class or talk, then several per course and semester.
The Question sets tab is one flat list. Samson (2026-12-17): the console should let presenters organize sets
in folders and subfolders, create, rename and delete folders, and move or delete several sets at once.
Presenters also want to keep their sets in Dropbox, Google Drive or iCloud, so the location of the question
sets must be chosen in Settings instead of being fixed in the console's hidden data folder.

## Goals

- The question sets folder is a real folder the teacher chooses (Settings). Its subfolders are the folders
  shown in the console, and its `.yaml` files are the sets. What the teacher sees in Finder or File Explorer
  and what the console shows are the same tree.
- In the Question sets tab: open a folder, go back up, create a folder, rename a folder, delete a folder,
  tick several sets and folders and move them to another folder or delete them, rename a set's file.
- A `.yaml` question file put into the folder from outside (Finder, Dropbox, the `/make-ars-questions` skill)
  shows up as a set without an import step.
- Works on a small screen.

## Non-goals

- No change to the core. The core reads the question file once at class start; the run folder keeps its own
  copy; `--resume` stays as it is (Samson, 2026-12-17: do not change it).
- No drag and drop. No search. No tags.
- No watching of the folder in the background: the console reads the folder when the tab is shown or
  refreshed, as it reads the list today.
- Class results (`runs`), backups, settings, exports and the console's own files stay in the console's data
  folder on this computer. They do not move with the question sets folder.

## Anti-goals

- The console never overwrites a teacher's file and never renames a teacher's file or folder without the
  teacher asking for it.
- Nothing the teacher deletes is removed for good: sets, folders and pictures go to the system trash
  (`trash.py`, as since 2026-12-17). If the trash fails, nothing is deleted.
- The console never changes what is inside a question file except when the teacher saves it in the editor
  or when a file is renamed or moved and its own picture paths must follow (see "Pictures and logos").

## Constraints

- Console only (console/ rules in CLAUDE.md): no core change, no new core dependency; console decisions go in
  `console/docs/decisions.md`.
- No CDN, no build step, user text with `textContent`, English or Traditional Chinese (Taiwan), no `confirm()`
  (inline confirm as today), say "audience".
- macOS and Windows (and Linux as far as it works today). Folder and file names may be Chinese.
- The question sets folder may be in a cloud-synced folder: files can be replaced, added or removed by the
  sync at any time, can be "online only" placeholders, and conflict copies can appear.

## Approaches considered

**Screen layout** (mockups shown on 2026-12-17):
- A. Folder tree on the left, the open folder's sets on the right (like Finder). Shows all folders; needs a
  wide window.
- **B. One folder at a time with the path above it (chosen by Samson)**: subfolders listed first, then sets;
  click a folder to go in, click a part of the path to go back up. Simplest, fits small screens; the teacher
  does not see all folders at once.
- C. One list with folders that open and close. Closest to today, long with many folders.

**Layout on disk:**
- A. Keep one folder per set (`midterm/midterm.yaml`, pictures in `midterm/figures/midterm/`). Least change;
  but in a visible folder, sets and the teacher's own folders look the same.
- **B. A set is one `.yaml` file, the core's `questions/` layout (chosen by Samson)**: a folder holds
  `midterm.yaml`, its pictures in `figures/midterm/`, logos in `logos/`. Natural in Finder; files from the
  skill and the export zip use the same layout. Moving or deleting a set must carry its pictures along, and
  logos in one folder can be shared.

**How a set is named inside the console:**
- Keep today's unique short name across all folders. Small change, but sets with the same file name in two
  folders (normal once folders are visible) cannot both work.
- **The set's path in the question sets folder (chosen by Samson: "the only unique requirement is the file
  name inside the same folder")**, for example `生物/2026 秋/midterm`. Like the file system.

**Where the sets live:**
- Fixed in the console's data folder (today). Hidden from the teacher; no cloud sync.
- **A folder chosen in Settings (chosen by Samson)**; the default is today's location.

## The design

### The question sets folder

- Settings gets **Question sets folder**: the current path, **Choose folder…** (the system folder dialog, the
  same way `filedialog.py` opens the file dialog on each system; Windows through the child Python helper
  `windialog.py`, which needs a folder mode) and **Open folder**.
- Default: `<data>/sets`, where the sets are today.
- When the teacher picks another folder, an inline question offers **Move my sets there** and **Use this folder
  as it is** (and Cancel). Move: every set, folder, picture and logo is moved into the new folder with the
  clash rule below; anything that cannot be moved stays where it was and is listed. Use as it is: nothing is
  moved; the console shows what is in the new folder (for a synced folder that already has sets).
  *Builder's calls, 2026-12-17:* a folder inside the current question sets folder, or one that contains it,
  is refused. On the same disk the sets are moved; to another disk or a synced folder they are copied, each
  copy is checked (same size and bytes), and then the originals go to the trash, never deleted for good. Each
  set moves as one unit (file, pictures, logos), as in "Move to…".
- The folder cannot be changed while a class runs, while a set is open in the editor with unsaved changes,
  or while an AI proposal for an existing set is waiting.
- A folder that no longer exists (a disconnected drive, a removed Dropbox) shows a clear message in the
  Question sets tab with **Choose folder…**; the console does not create it again by itself, so that a set
  is not saved into an empty stand-in folder.

### What counts as a set and as a folder

- Set: a file ending in `.yaml` or `.yml` directly in a folder. Its name (file name without the ending) is
  what the teacher sees as the file name; the title from inside the file is shown as today.
- Folder: any subfolder, except `figures` and `logos` (pictures, as in the core) and names starting with `.`.
  They are left alone and never shown.
- Any other file is ignored.
- A file that cannot be read or is not a valid question file is still listed, with its file name and the
  check's error, so the teacher can open, fix or delete it (as today).
- A set is named inside the console by its path relative to the question sets folder, with `/` between
  parts and without the ending, for example `生物/2026 秋/midterm`. This id is used by the API, the editor,
  Use in class, the class lock (`class.json`), backups and export. Every id is checked to stay inside the
  question sets folder (no `..`, no absolute path, no `figures`/`logos` part).

### Pictures and logos (layout B)

- A set's pictures live in `figures/<file name>/` next to the file, and its theme logo in `logos/` next to it,
  with paths in the file written `figures/<file name>/x.png` and `logos/x.png`, as in the core and the export
  zip.
- What a set uses is every picture and logo path in its file (any path inside its folder, not only
  `figures/<file name>/`: files from outside, and the core's own sample pairs, share pictures, for example
  `sample-pictures.zh-TW.yaml` uses `figures/sample-pictures/`). *Builder's call, 2026-12-17:* a file used by
  no other set in the same folder moves with the set; a file another set in that folder also uses is copied
  (with the clash rule below), so neither set breaks and nothing is refused. Rename, Duplicate and Export
  follow the same rule. The check keeps today's rule: picture paths must stay inside the folder of the file
  (no `..`, no absolute path).
- Moving a set moves its `figures/<file name>/` folder and the logo files it uses (as above). Renaming a set's file
  renames its `figures/<file name>/` folder and changes those picture paths in the file. Path changes are
  made in the file's text, only on the exact path strings (as the importer does today), so comments and
  everything else in the file stay.
- Logo clash: if the destination's `logos/` already has a different file with the same name, the moved logo
  gets a new name (`x-2.png`) and the path in the file follows. The same file (same bytes) is shared.
- Deleting a set moves its file to the trash, and each picture or logo it uses only if no other set in that
  folder uses it (an emptied `figures/<file name>/` folder goes too).
- The editor's picture upload writes into `figures/<file name>/` next to the file (today it writes into the
  set's own folder).

### The Question sets tab

- The path at the top, for example 「全部題組 › 生物 › 2026 秋」; each part goes back to that folder. The
  console remembers the open folder (between visits to the tab and in `settings.json`).
- Reading files: *builder's call, 2026-12-17*, because a read of an "online only" cloud file can block until
  the file is downloaded, and a teacher may choose a large folder: only the open folder's files are read
  (for titles and counts). Folder rows show how many `.yaml`/`.yml` files are directly inside, from the folder
  listing alone. The Class tab's set menu lists sets by folder path and file name, without reading the files
  (a second line or the hint shows the title once the set has been read in this run of the console).
- The list: subfolders first (name and how many sets are directly inside), then sets (title, file
  name, item counts as today, and the row buttons as today: Edit, Change with AI, Use in class, Export, Save
  export, Duplicate, Delete).
- **New folder** (in the open folder). **Rename** on a folder row. A set row gets **Rename file**.
- Each folder and set row has a check box. When anything is ticked, a bar shows how many and **Move to…** and
  **Delete**. Rows of sets in use in class have no check box; a folder holding such a set cannot be ticked.
- **Move to…** shows every folder (indented by level) to choose from; the open folder, the ticked folders and
  their subfolders are not offered.
- **Delete** asks once inline, with the count, then moves everything ticked to the trash. Deleting one folder
  from its row asks 「要把「2026 秋」和裡面的 4 個題組移到垃圾桶嗎？」.
- Names: folder and file names may be any text the systems allow; the console refuses `/ \ : * ? " < > |`,
  names that end in a space or a dot, `.` and `..`, the reserved Windows names (`CON`, `NUL`, `COM1` …), and
  `figures`/`logos` for folders, with a message. Two items in one folder cannot have the same name, compared
  without case (macOS and Windows treat names that way).
- Clash rule for moves: an item whose name is already in the destination is not moved; the message names it.
  Nothing is overwritten. The other items are moved. A set moves as one unit (its file with the pictures and
  logos it takes): if any part of it cannot be moved, none of it is.
- `name.yaml` and `name.yml` in one folder would have the same id: the first by sorted name works; the other
  is listed with a "same name as another set" note and can only be renamed or deleted (*builder's call*).
- New set, Import, Write with AI, and the welcome card's samples put the new set in the open folder (samples:
  the top folder; the "already added" check looks at the top folder only). Import keeps the imported file's own name (`-2`, `-3` when taken); the samples are
  imported, so they keep the core's English file names (`sample-quiz.yaml` with the title 「消防安全小測驗」),
  which also keeps their shared `figures/sample-…/` folders matching. For a set the console makes (New set,
  Write with AI, Duplicate) the file name is the title (Samson, 2026-12-17): only the characters the name rules above
  refuse are removed (a full-width `：` stays), spaces at the ends are trimmed, it is shortened to 60
  characters, an empty result becomes `set`, and `-2`, `-3` is added when the name is taken in that folder.
  For example 「第三週複習：植物」 becomes `第三週複習：植物.yaml`. It can be renamed later. Duplicate puts the copy in the same folder as the original.

### Other tabs

- Class tab: the set menu shows each set's folder path and title, for example 「生物 / 2026 秋 / 第三週複習：
  植物」, sorted by path.
- Before a class starts the console already checks the set; that check reads the file and its pictures. If a
  file cannot be read, the message says so and adds that a file in Dropbox, Google Drive or iCloud may need
  to be made available offline.
- Results tab: unchanged.
- Write with AI / Change with AI: unchanged except that a new set goes into the open folder and Change with
  AI works on the set's id.

### Moving the sets that exist today

On the first start of this version, if `<data>/sets` has sets in today's layout (`<stem>/<stem>.yaml`), the
console rearranges them once into layout B in the same `<data>/sets`: `<stem>.yaml` at the top,
`figures/<stem>/` next to it, logos into `logos/` with the logo clash rule. Only files are moved and picture
paths follow as above; nothing else in a file changes. Anything that cannot be moved stays and is listed
once in the tab. Backups move from `backups/<stem>/` to the backups of the new id.

### Sync and outside changes

- The tab, the editor and Use in class always read the files again; a set changed by the sync shows its new
  content the next time it is read.
- Saving in the editor when the file changed on disk since it was opened (its modified time or size differs)
  stops with a message and offers **Reload** and **Save anyway**, so the console does not silently overwrite
  a version that arrived from another computer.
- A conflict copy (`midterm (conflicted copy).yaml`, `midterm (1).yaml`) is just another set in the list.
- A set or folder that disappears between the list and an action gives "not found" and the list is read
  again.

## Left to the builder

- API shape (ids in the body or the query instead of the path), and how the page keeps the open folder.
- The folder dialog on each system (macOS `choose folder`, zenity/kdialog `--directory`, Windows folder mode in
  `windialog.py`, for example `SHBrowseForFolderW` or the file dialog's pick-folders mode).
- How backups are stored for an id with folders, and what happens to backups when a set is moved or renamed.
- Screenshots, quick start (en, zh-TW), the console's web pages, CHANGELOG, decisions entry, browser check
  steps and Windows test items in `docs/todo.md`.
