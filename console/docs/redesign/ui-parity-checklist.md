# UI parity checklist

Every action, input, view, state and message of the console page as of console 1.4.1 (main at 98f25f6). Taken from the code only (`static/index.html`, `console.js`, `js/*.js`, `i18n/en.json`, routes in `app.py`). The "New place" column is filled in after the redesign.

Two things hold for the whole page: the page keeps no state in the browser (every setting is saved through POST /api/settings), and every non-GET call sends `X-Console: 1`. Keyboard: there are no key handlers; Enter submits the forms (new folder, rename, new set, AI prompt forms, tunnel and AI settings forms); the Back/Save buttons are plain buttons.

## Page frame

| ID | What | How it shows today | Conditions | New place |
|---|---|---|---|---|
| P-001 | Page title / heading | h1 "simple-ars console" (`app.title`); browser tab title is the same; `<html lang>` follows the page language | Language set from saved `ui_language`, else the browser language (zh* gives zh-TW, anything else en) | |
| P-002 | No-JavaScript message | `<noscript>` "This page needs JavaScript. / 這個頁面需要 JavaScript。" | Only without JS | |
| P-003 | Loading placeholder before the first state | `<p class="hint">` "Loading..." (`msg.loading`) in `#area`; first paint shows "simple-ars console" hint in `#app` | Until the first GET /api/state answer | |
| P-004 | Language menu | `<select id="language">` labelled "Language" (`header.language`), options "English" / "中文"; saves `ui_language` through POST /api/settings and redraws at once | Always; a failed save shows a page notice (error) | |
| P-005 | Area tabs (six) | `nav.tabs` with `button.tab[data-area]` role=tab, `aria-selected`: Question sets (`sets`), Write with AI (`ai`), Class (`class`), Results (`results`), Settings (`settings`), About (`about`); active tab has class `active` | Always; default tab is `sets`; switching rebuilds the area; no tab is hidden or disabled | |
| P-006 | Update notice (header) | `p.notice.info#notices`: "A newer version of the console ({version}) is available." + link "Download it" (`header.update_link`) to GitHub releases, new tab | Only when state `update` is set (update check on and a newer console exists) | |
| P-007 | Core too old notice | `p.notice.error`: "This console needs simple-ars {need} or newer; this computer has {have}. Update simple-ars." (`header.core_old`) | Only when `versions.core_ok` is false | |
| P-008 | Page message slot | `#page-message`, `p.message.error[role=alert]`; used by the welcome card and a failed language save; cleared by the next successful poll when it was an error | Shown only after such an event | |
| P-009 | Polling | GET /api/state every 5 s, every 1 s while busy (class starting/checking/running/stopping, proposal working, AI checking, cloudflared downloading, report working); stops while the tab is hidden, refreshes when it becomes visible | Always | |
| P-010 | Offline / console not answering | Page message "The console is not answering. Is its window still open?" (`msg.offline`) when a poll fails; cleared by the next good poll | Only when the request fails | |
| P-011 | Welcome card: language step | `div.card.welcome` "Welcome" (`welcome.title`), "Which language do you want for the console?" (`welcome.language`), buttons `[data-lang="en"]` "English" and `[data-lang="zh-TW"]` "中文" (the current one is primary); choosing saves the language | Only when state `welcome.ask_language` (first start) | |
| P-012 | Welcome card: sample sets offer | `div.card.welcome` "Welcome", text "Add the sample question sets? They show what the console can do: a talk, a quiz, party games, a class, pictures and math. You can change or delete them later." (`welcome.samples`), button `#welcome-add` "Add the samples" (primary). No "Not now", no "Don't ask again" | Only when `welcome.ask_samples` (whenever the question sets list is empty, any time, and not asking language); shown above every tab | |
| P-013 | Welcome: adding state | Buttons disabled; `p.hint#welcome-adding` "Adding the samples…" (`welcome.adding`) | While POST /api/samples/add runs | |
| P-014 | Welcome: result | Switches to Question sets (folder reset to the top), page notice (ok) "Added {count} sample sets." + " {count} could not be added." when some failed (`welcome.added`, `welcome.not_added`) | After success; sample sets are those of the chosen page language | |
| P-015 | Welcome: error | Page notice (error) from `errorText` (e.g. `error.no_samples`), buttons enabled again | On failure | |
| P-016 | Recovery card | `#class-recovery` in the Class tab only (see Class section); not in the frame | See Class | |
| P-017 | Error text mapper (errorText) | Every failed call shows `error.<code>` text from the table below; plus " (detail)" with the console's English detail when it differs; a known `reason` adds `error.<code>.<reason>` text instead of the detail; `msg.offline` for no answer; fallback `error.internal` | All areas. Keys: error.forbidden, too_large, bad_request, not_found, set_not_found, set_locked, import_refused, bad_picture, outside_data, open_failed, ai_checking, no_ai, busy, attachments_need_claude, bad_attachment, too_many_pages, needs_pdf, no_proposal, unsupported, proposal_error, class_running, set_has_errors, no_public_url, dialog_open, no_file_dialog, no_tunnel_config, tunnel_config_bad, bad_tunnel_zip (+ .too_big .shape .packed .not_zip .cant_read .config .id_mismatch .json_bad .json_id), cant_write_cloudflared (+ .cant_write), nothing_to_replace, port_busy, nothing_to_reconnect, no_pending_report, no_class, report_busy, no_run, trash_failed (+ .no_recycle_bin), download_busy, no_samples, sets_dir_bad, sets_dir_busy, sets_dir_missing, set_changed, name_refused, set_unreadable, internal | |
| P-018 | Engine messages in Chinese | Check errors, warnings and picture lines from the engine are English; when the page language is zh-TW a Chinese line (`span.engine-zh`, data `i18n/engine.zh-TW.json`) is added under each known one | Only zh-TW | |
| P-019 | Trash name by platform | `bin.mac` "Trash", `bin.windows` "Recycle Bin", `bin.other` "trash" used inside delete/move messages (state `trash`) | Differs by platform | |
| P-020 | Inline confirm box (shared) | `span.confirm` with the question, `button.danger.small` "Yes" (`btn.yes`) and `button.small` "No" (`btn.no`) in a `span.confirm-slot` next to the button; used for delete set/folder/selection, stop class, remove question, leave editor, delete run | Console never uses confirm() | |
| P-021 | Date formatting | Dates use the page language's locale (en-US or zh-TW) | Differs by language | |
| P-022 | Internationalisation fallback | A missing key in zh-TW falls back to English, then to the key itself | Always | |

## Question sets

| ID | What | How it shows today | Conditions | New place |
|---|---|---|---|---|
| P-023 | Section title | `div.card` h2 "Question sets" (`sets.title`) | Always (list view) | |
| P-024 | Sets message area | `#sets-message`: after an action shows `p.message` ok/info/error; may add an extra info line, a list `ul.message-lines`, a check box, or the button "Open in the editor" | Until the next action; kept across tab switches until replaced | |
| P-025 | Sets notice: files that could not be moved | info message "Some files from the earlier version could not be moved into the new layout. They are still in the question sets folder:" with the file names as a list (`sets.notice_left`) | Once, when state `sets_notice` has lines | |
| P-026 | Path line (breadcrumbs) | `nav#sets-path` (aria-label "Folder"): `button.crumb.link[data-path]` for each parent, "All sets" (`sets.all`) for the top, current folder as `strong.crumb.current`, separator " › " | List view; the open folder is remembered on the server (POST /api/sets/open_folder) and restored next visit | |
| P-027 | New folder button | `button#folder-new` "New folder" | Hidden while the new-folder form is open | |
| P-028 | New folder form | `div#folder-new-form` label "Name of the new folder"; `input#folder-new-name[data-key="new-name"]` (max 200, focused), `button[data-act="name-save"]` "Save", `button[data-act="name-cancel"]` "Cancel"; Enter submits; empty name does nothing | After New folder; creates the folder inside the open folder | |
| P-029 | Folder made message | ok "Folder \"{name}\" made." (`sets.folder_made`) | After create | |
| P-030 | Folder row | `li.folder-row[data-folder]`: tick box, name button `[data-act="open"]` (opens the folder), hint "Folder · {n} sets" (`sets.folder_label`, `n_sets`, `n_sets_one`) | Folders are listed before sets | |
| P-031 | Folder row: in class tag | `span.tag` "In class now" (`sets.in_class`) | A set inside the folder is used by the running class (`locked`) | |
| P-032 | Folder: tick box | `input[type=checkbox][data-act="tick"]` aria-label = folder name | Disabled when the folder is locked | |
| P-033 | Folder: Rename | `button[data-act="rename"]` "Rename" opens the name form `input#folder-rename-name` (Save / Cancel) in place of the name; ok message "Renamed to \"{name}\"." | Disabled when locked; hidden while editing | |
| P-034 | Folder: Delete | `button.danger[data-act="delete"]` "Delete" with inline confirm: "Move \"{name}\" and the {n} sets in it to the {bin}?" (`delete_folder_q`, `_q_one`, or `delete_folder_empty_q` for an empty folder) | Disabled when locked | |
| P-035 | Set row | `li.set-row[data-stem]`: title (strong), file name (`div.hint.mono[data-key="file-name"]`), info line "N questions, N scoreboards, N info pages (only when present) · language (English / Chinese / English and Chinese) · Anonymous or Named (the audience types a name) · modified date" | One per set | |
| P-036 | Set row: in class tag | `span.tag` "In class now" | Set is used by the running class | |
| P-037 | Set row: problem line | `div.problem[data-key="problem"]` shows the engine's problem text for a set that can't be read | Only when the set has a `problem` | |
| P-038 | Set row: tick box | `input[data-act="tick"]` aria-label = title | Not shown at all for a set in class | |
| P-039 | Set: Edit | `button.primary.small[data-act="edit"]` "Edit" opens the editor | Always; an unreadable file shows the mistake message instead (see editor) | |
| P-040 | Set: Change with AI | `button[data-act="change-ai"]` "Change with AI" opens the Change with AI view | Only while an AI is ready and the set is not locked | |
| P-041 | Set: Use in class | `button[data-act="class"]` "Use in class" goes to Class with this set chosen | Always | |
| P-042 | Set: Export | `a.button[data-act="export"]` "Export" downloads GET /api/export?stem= | Always | |
| P-043 | Set: Duplicate | `button[data-act="duplicate"]` "Duplicate"; ok message "A copy of the set was made." | Always (also for a locked set) | |
| P-044 | Set: Rename file | `button[data-act="rename-file"]` "Rename file"; opens `input#set-rename-name` (Save / Cancel, Enter submits) in place of the file name; ok "Renamed to \"{name}\"." | Disabled when locked; hidden while editing | |
| P-045 | Set: Delete | `button.danger[data-act="delete"]` "Delete" with inline confirm "Move \"{title}\" to the {bin}? You can put it back from there."; then ok "The set was moved to the {bin}." (or `deleted_pictures` adding that pictures are there too as separate files) | Disabled when locked | |
| P-046 | Selection bar | `div#sets-bar`: count `#sets-bar-count` "{n} selected" (`ticked`, `ticked_one`), buttons `#sets-move` "Move to…", `#sets-delete` "Delete", `#sets-untick` "Clear selection" | Only while something is ticked | |
| P-047 | Selection: Delete with confirm | Inline confirm: one folder uses the folder question; one set "Move \"{title}\" to the {bin}?..."; several "Move {n} items to the {bin}?" (`delete_items_q`) | After Delete in the bar | |
| P-048 | Selection: delete result | ok "{n} item(s) moved to the {bin}." (`trashed`, `trashed_one`, with `_pictures` variants when pictures went along) | After success | |
| P-049 | Selection: Move to… list | `div#sets-move-list` "Move to which folder?" (`move_where`) with `button.link[data-dest]` for every folder (indented by level, "All sets" for the top), omitting the open folder, ticked folders and what is inside them; `#sets-move-cancel` "Cancel" | After Move to…; if no other folder: hint "There is no other folder. Make one with New folder first." (`move_nowhere`) | |
| P-050 | Selection: move result | ok "{n} item(s) moved to {where}." (`moved`, `moved_one`; path shown with " › ") | After success | |
| P-051 | Partial refusal (move/delete) | message (info if some done, error if none) + "These were left where they are:" (`not_done`) + list "{name}: {why}"; known reasons: in use in class, not found, set name taken, folder name taken, already in that folder, a folder can't go inside itself, no Recycle Bin on this drive (`reason.*`); unknown reasons shown as the console gives them | When the server refuses items | |
| P-052 | Not found after an action | message "That set or folder is not there any more. The list was read again." (`sets.not_found`) and the list reloads | When the target went away; also when a folder that was open is gone (the top opens instead) | |
| P-053 | Empty list | `p.hint#sets-empty` "No question sets yet. Make a new one below, import a file, or write one with AI." (`sets.empty`) at the top; "This folder is empty. New sets, imports and sets written with AI go into the open folder." inside a subfolder (`folder_empty`) | When the open folder holds nothing | |
| P-054 | Loading the list | hint "Loading..." | Until GET /api/folder answers | |
| P-055 | Missing sets folder | `div.no-ai#sets-missing`: "The question sets folder is not there. Connect the drive or sign in to the cloud service, or choose the folder again.", the path (mono), and Choose folder… (same part as in Settings, without Open folder and Use the default folder; see Settings) | When `sets_dir.available` is false or the API says `sets_dir_missing`; the path line, tick bar and the New set and Import cards still show below | |
| P-056 | List refresh | The open folder is read again whenever sets, the sets folder, AI state or language change in the state | Automatic | |
| P-057 | Section: New set | `div.card` h2 "New set" (`sets.new_title`) | List view | |
| P-058 | New set: title | `input#new-set-title` label "Title", placeholder "e.g. Week 3 review", max 200 | Optional (empty title is sent as empty) | |
| P-059 | New set: language | `select#new-set-language` label "Language": "English and Chinese", "English", "Chinese"; default is zh-TW when the page is Chinese, else en | Always | |
| P-060 | New set: Create | `button.primary#new-set-create` "Create"; Enter in the title submits; creates the set in the open folder and opens it in the editor; errors shown under the form | Always | |
| P-061 | New set: hint | "The set starts with one question; you can change everything in the editor." (`sets.new_hint`) | Always | |
| P-062 | Section: Import a set | `div.card` h2 "Import a set" (`sets.import_title`) | List view | |
| P-063 | Import: file picker | `input#import-file[type=file]` accepts .yaml, .yml, .zip; label "Question file (.yaml) or zip with pictures"; import starts at once on choosing a file, into the open folder | Always | |
| P-064 | Import: hint | "For example a file written with the make-ars-questions skill in claude.ai, or one exported from another console." (`sets.import_hint`) | Always | |
| P-065 | Import: busy | info "Importing..." | While uploading | |
| P-066 | Import: result | ok "Imported \"{title}\"." plus the check box (errors / warnings) and, when the file had comments, info "This file has comments (lines with #). They are not kept once you edit the set here." | After success | |
| P-067 | Import: errors | errorText (e.g. `error.import_refused`, `too_large`, `name_refused`) | On failure | |
| P-068 | Check box (shared) | `div.check.ok\|bad`: "No errors. This set is ready for class." or "{n} error(s): fix these before class" + list; "{n} warning(s)" + list; "Pictures" block with the engine's picture lines | Used after import, in the editor and in the AI preview | |
| P-069 | Open in the editor (after AI accept) | `button.primary.small#sets-open-editor` "Open in the editor" in the sets message, together with ok "\"{title}\" was changed. The earlier version is kept in the backups folder." (`change.accepted`) | After accepting a Change with AI proposal | |
| P-070 | Open the editor failed | message error: the file's mistake ("This file has a mistake (line {line}), so the editor can't open it. Fix it in a text editor, or delete it.", `editor.mistake_line`/`mistake`), `set_unreadable` text, or "That set or folder is not there any more." | When opening a set fails | |
| P-071 | Sets area locked by editor/change view | While the editor or the Change with AI view is open, the Question sets tab shows that view instead of the list | Editor / change open | |
| P-072 | Back to the list from another tab | The editor or Change view stays open when switching tabs and coming back | Same session | |

## Set editor

| ID | What | How it shows today | Conditions | New place |
|---|---|---|---|---|
| P-073 | Toolbar (sticky) | `div.toolbar.sticky`: Back to sets, set title (h2, follows the Title field), status text, Change with AI, Save | Always in the editor | |
| P-074 | Back to sets | `button#editor-back` "Back to sets" | With unsaved changes shows inline confirm "Leave without saving?" Yes / No | |
| P-075 | Status text | `#editor-status`: "All changes saved" / "Unsaved changes" / "In use by the running class" | Changes with state | |
| P-076 | Change with AI (editor) | `button#editor-change-ai` "Change with AI" | Only while an AI is ready and the set is not locked; with unsaved changes asks "Leave without saving?" | |
| P-077 | Save | `button.primary#editor-save` "Save" (POST /api/sets/save, sends the file stamp as `expected`) | Disabled when locked or nothing changed | |
| P-078 | Locked notice | `p.message.info` "This set is in use by the running class. You can change it after the class stops."; the whole form is a disabled `fieldset` | Only when the set is used by the running class | |
| P-079 | Editor message slot | `#editor-message`: ok "Saved." / error "Saved, but the set still has errors. Fix them before class." / errorText of a failed check or save | After save or failure | |
| P-080 | Set gone | error "This set no longer exists." (`editor.gone`) | When the set vanishes from the list while open | |
| P-081 | Save conflict | error "This file was changed after you opened it (for example by cloud sync)." + hint "Reload drops the changes you made here." + buttons `#editor-reload` "Reload" and `button.danger#editor-save-anyway` "Save anyway" | When save answers 409 `set_changed` | |
| P-082 | Check card | `section.card` h3 "Check" with the check box; re-checked 0.5 s after every change (POST /api/sets/check) and set from the answer of Save | Always | |
| P-083 | Set card (h3 "Set") | `#set-fields` | Always | |
| P-084 | Field: Title | `[data-key="title"]` text, max 200, required (an empty value is kept as empty) | Always | |
| P-085 | Field: Subtitle | `[data-key="subtitle"]` max 200; empty removes the key | Always | |
| P-086 | Field: Session code | `[data-key="code"]` max 4, numeric keyboard, placeholder "0520"; hint "4 digits. Leave empty for a new random code at each class." | Always | |
| P-087 | Field: Language | `select[data-key="language"]`: English and Chinese / English / Chinese (an unknown value in the file is added as its own option); hint "The fixed words on the screens. Your questions are not translated." | Always | |
| P-088 | Field: Audience | `select[data-key="audience"]`: "Anonymous" / "Named (the audience types a name)"; hint "Named: each audience member types a name before answering."; redraws the card | Always | |
| P-089 | Toggle: AI check (names and answers) | checkbox `[data-key="ai_moderation"]`, hint "Off: names and answers show at once, with no AI check."; off writes `ai_moderation: false`, on removes the key | Only when Audience is Named or the set has a free-text question | |
| P-090 | Toggle: Math formulas | checkbox `[data-key="math"]`, hint "$...$ in titles, subtitles and options is drawn as a LaTeX formula." | Always | |
| P-091 | Look card (h3 "Look") | `#theme-fields`, hint "All optional. Empty fields keep the standard look." | Always | |
| P-092 | Look: accent / background / text colors | Three fields: text `[data-key="accent\|background\|text"]` (max 7, placeholders #2c5ea8, #f7f6f3, #111111) plus a color picker beside each (`input[type=color]`, aria-label = field label); typing a valid hex updates the picker; empty removes the key | Always | |
| P-093 | Look: Font style | `select[data-key="font"]`: Standard / Sans / Serif (book-like) / Rounded (friendly) (unknown value shown as its own option) | Always | |
| P-094 | Look: Logo | picture field `[data-picture="logo"]` (see Picture field), hint "PNG or JPEG. Shown above the title and small on the other screens." | Always | |
| P-095 | Look: theme that is not an object | h3 "Look" with the raw `theme: ...` shown as "Set in the file:" and no fields | When the file's `theme` is not a mapping | |
| P-096 | Look: unknown theme keys | "Set in the file:" list of `key: value` each with a Remove button | When the theme has keys other than accent, background, text, font, logo | |
| P-097 | Questions card (h3 "Questions") | `#questions`, shows the count "N questions, N scoreboards, N info pages" | Always | |
| P-098 | Questions not a list | raw `questions: ...` shown in file form | When the file's `questions` is not a list | |
| P-099 | Question card | `div.question[data-q=index]`; head "Question {n}" + Up / Down / Remove | One per entry | |
| P-100 | Question: Up / Down | `button` "Up" (disabled on the first), "Down" (disabled on the last) | Always | |
| P-101 | Question: Remove | `button.danger.small` "Remove" with inline confirm "Remove this question?" Yes / No | Always | |
| P-102 | Question that is not a mapping | shown as "Set in the file:" raw value, only head buttons | When an entry is not an object | |
| P-103 | Add question buttons | `#add-choice` "Add multiple choice", `#add-text` "Add free text", `#add-scoreboard` "Add scoreboard", `#add-page` "Add info page"; new question gets the next free id q{n}; the card scrolls into view and its title is focused; a choice starts with two empty options | Always; hint "A scoreboard needs Audience: Named." when the set is not Named | |
| P-104 | Question: Type | `select[data-key="type"]`: Multiple choice / Free text (word cloud) / Scoreboard / Info page (an unknown type shown as its own option, or "(no type)"); changing keeps only keys the new type has, drops `multiple`, drops the picture when moving to or from an info page; hint for scoreboard "No voting: shows the top 10." | Always | |
| P-105 | Question: ID | `[data-key="id"]` max 40; hint "Lowercase letters, digits and hyphens; different for each question." | Choice, text, scoreboard, page | |
| P-106 | Question: Question (title) | `[data-key="title"]` textarea, max 200, required; on an info page it is labelled "Title" | All types | |
| P-107 | Question: Subtitle | `[data-key="subtitle"]` max 200, hint "A second line, for example a translation." | All types; on an info page only for Text pages (or when the key exists); removed when a picture is chosen | |
| P-108 | Question: Picture with the question | picture field `[data-picture="image"]` | Choice and text | |
| P-109 | Picture field (shared) | Thumbnail preview (png/jpg), the path (code), a hidden file input accepts PNG/JPEG, buttons "Choose picture" / "Change picture" and "Remove"; "No picture" hint when empty; info "Adding the picture..." while uploading; errors by errorText (e.g. `bad_picture`) | Used for logo, question, option, page pictures; uploads to the set's folder | |
| P-110 | Choice: Options list | label "Options", hint "2 to 8 options, each up to 80 characters." or, when any option has a picture, "Options with a picture are shown with letters A, B, C..."; rows numbered 1, 2, … or lettered A, B, … | Choice only; if `options` is not a list the raw value shows with button "Start a new list of options" | |
| P-111 | Option row | `div.option[data-option]`: label, text `[data-key="option"]` (max 80; placeholder "(picture only)" when it has a picture), compact picture button "Add picture" / "Change picture" + "Remove", Up `[data-act="option-up"]`, Remove `[data-act="option-remove"]` | Up disabled on the first; Remove disabled at 2 options; correct answers move with their options | |
| P-112 | Add option | `button[data-act="add-option"]` "Add option" | Disabled at 8 options | |
| P-113 | Choice: Select all that apply | checkbox `[data-key="multiple"]` "Select all that apply", hint "The audience may tick several options."; turning it off keeps the lowest correct answer and shows info "Select all is off, so only the first correct answer is kept." when several were dropped | Choice only | |
| P-114 | Choice: Correct answer | `select[data-key="answer"]`: "None (a poll, not a quiz)", each option ("1. text"); a value in the file that can't be shown appears as "Set in the file: …"; hint "With a correct answer, each phone shows its own result after the vote." | Choice, when Select all is off | |
| P-115 | Choice: Correct answers (select all) | ticks `[data-key="answer-tick"]` one per option, label "Correct answers", hint "Tick every correct option. An answer is right only with exactly these ticked."; one tick written as a number, several as a list, none removes; entries naming no option shown as "Set in the file: …" | Choice, when Select all is on | |
| P-116 | Choice: Hide results | checkbox `[data-key="hide_results"]` "Hide results until the vote stops", hint "The screen shows only how many have answered." | Choice only | |
| P-117 | Text: Show answers as a list | checkbox `[data-key="word_cloud"]` (on writes `word_cloud: false`), hint "The projector lists the answers instead of drawing a word cloud." | Text only | |
| P-118 | Text: Several answers per person | checkbox `[data-key="multiple"]`, hint "Each phone may send any number of answers." | Text only | |
| P-119 | Text: Sort answers with AI after the vote | `[data-key="sort_answers"]` max 200, placeholder "e.g. pick the 3 most creative answers", hint "Optional. The AI only orders the answers; it never changes them." | Text only | |
| P-120 | Time limit | `select[data-key="time_mode"]`: None / Timed / Quick-fire (reading time, then answering time) / Opens at once, no time limit (a value in the file that can't be shown appears as "Set in the file: …") | Choice and text | |
| P-121 | Time: Timed | number input `[data-key="time_answer"]` "Seconds to answer", hint "5 to 600"; default 20 | Timed mode | |
| P-122 | Time: Quick-fire | `[data-key="time_read"]` "Seconds to read" (hint "0 to 60; 0 is a speed round"; default 5) and `time_answer`; hint "The question shows for the reading time, then voting opens and stops by itself. An answer time of 0 means no limit." | Quick-fire mode | |
| P-123 | Time: Opens at once | hint "Answering opens as soon as the question appears and stays open until you stop it." (writes [0, 0]) | Open mode | |
| P-124 | Info page: Page shows | `select[data-key="page_kind"]` Text / Picture; choosing Picture removes the text, Text removes the picture | Info page only | |
| P-125 | Info page: Text | `[data-key="text"]` textarea, 6 rows, max 1000; hint "Up to 1000 characters; about 14 lines fit on the screen. Lines that start with \"- \" become bullets." | Info page in Text mode (or when the key exists) | |
| P-126 | Info page: Picture | picture field `[data-picture="image"]` "Picture", hint "PNG or JPEG. Shown full size on the projector only, never sent to phones. About 1920×1080 is enough."; setting it removes the subtitle | Info page in Picture mode (or when the key exists) | |
| P-127 | Info page: no subtitle hint | "Picture pages have no subtitle; it is removed when you choose a picture." | Picture mode | |
| P-128 | Info page: type hint | "No voting: phones show a waiting card." (under Type) | Info page | |
| P-129 | Keys the form doesn't know | "Set in the file:" list of `key: value` (JSON) each with Remove (`[data-unknown]`), per question, in the Look card, and as a card "Other settings in the file" at the end | When such keys exist; kept on save | |
| P-130 | Locked editing | Whole form disabled (`fieldset[disabled]`) | Set in the running class | |
| P-131 | Check pause | Each edit marks "Unsaved changes", enables Save and starts the check 0.5 s later | Always | |
| P-132 | Scroll kept | The page scroll position is kept when the form is redrawn | Always | |
| P-133 | Open errors | Opening a file with a mistake or an unreadable file stays on the list with the message (see Question sets) | On open | |

## Write with AI and Change with AI

| ID | What | How it shows today | Conditions | New place |
|---|---|---|---|---|
| P-134 | Write with AI: AI status card | `#ai-status` h2 "AI" + one line: "Looking for an AI on this computer..." / "AI in use: {name}" (ok) / "{name} is chosen but not ready on this computer. AI question writing is off until it is." / "AI is off." / "No AI found on this computer." | By state: checking / picked / chosen-not-ready / settings none / nothing found; `#ai-in-use` | |
| P-135 | AI status hints | "The AI is chosen, checked and added in Settings." and "The same AI groups word clouds and checks names in class. Without AI, classes still work." | Always | |
| P-136 | AI names | Claude Code, Gemini (Antigravity), ChatGPT (Codex, experimental), API (OpenAI-compatible), API (Anthropic), None (`ai.name.*`) | Used wherever an AI is named | |
| P-137 | Write card title | `#ai-proposal` h2 "Write a new set with AI" | Always | |
| P-138 | No-AI note | `div.no-ai#no-ai`: "AI question writing needs an AI on this computer." or "AI is off. Choose an AI in Settings to write questions with it." or the not-ready line, then "Choose or set up an AI under AI in Settings." and "You can also write a set with the make-ars-questions skill in claude.ai and import the file here." | When no AI is ready (hint "Looking for an AI on this computer..." alone while checking) | |
| P-139 | New-only hint | `#ai-new-only` "This makes a new set. To change a set you have, use Change with AI in Question sets." | Start form | |
| P-140 | Prompt | `textarea#ai-prompt` (5 rows) label "What should the new set be?", placeholder "e.g. 6 questions to review chapter 3 of biology for grade 8, one word cloud at the end", hint "Say the topic, how many questions, and anything else you want."; text kept while switching tabs | Start form | |
| P-141 | Attachments | `input[data-key="attachments"][type=file multiple]` label "Pictures or PDFs (optional)", hint "Up to 4 files: PDF or pictures (PNG, JPEG, HEIC and others)."; list of chosen names each with Remove; info "Pictures and PDFs can only be sent with Claude Code." when files are chosen and the AI is not Claude | Max 4 files; shared by prompt and revise forms | |
| P-142 | Send | `button.primary#ai-send` "Write the proposal"; label "Sending..." and disabled while sending; Enter does not submit (textarea) but the form submits by button | Start form | |
| P-143 | Empty prompt | error "Write what you want first." (`ai.prompt_empty`) | Submitting with an empty prompt | |
| P-144 | Failed first round | `p.message.error` "The AI could not write the set." + the AI's error (mono) above the form | When the last create attempt failed and no proposal exists | |
| P-145 | Writing state | `p.status-line.busy#ai-working` "The AI is writing (round {n}). This can take a few minutes."; shows the proposal so far if there is one; header line "Proposal for a new set" / "Proposal to change \"{title}\"" | While proposal state is `working` | |
| P-146 | Modify proposal elsewhere | `#ai-elsewhere` "A change to \"{title}\" is being prepared in Question sets." + button `#ai-go-sets` "Go to Question sets" (opens that Change view) | When a Change with AI proposal is active | |
| P-147 | Proposal preview | `div#ai-preview`: "What the AI says" summary (pre-wrapped), check box, set title, subtitle, facts line (language · audience · counts · "math formulas" · "own look"), numbered list of questions | When the proposal has a set | |
| P-148 | Preview question | title, subtitle, line of type (Multiple choice / Free text (word cloud) / Scoreboard / Info page) · "Select all" · time ("{n} s to answer", "quick-fire: {read} s to read, {n} s to answer", "speed round: {n} s to answer") · "Hide results until the vote stops"; info page text with "- " bullets; options with number or letter, "correct" tag, pictures; "Sort answers: {text}" | Per question | |
| P-149 | Preview pictures | Question and option pictures are shown as images (a picture cut by the AI, or one the set already has when changing); if missing or failing "picture not found: {path}" | When the question has a picture | |
| P-150 | Accept (create) | `button.primary#ai-accept` "Accept: save as a new set" (POST /api/ai/accept into the open folder) | Only when proposal state is `ready`; disabled while sending | |
| P-151 | Accept (modify) | same button "Accept: save over \"{title}\"" | Disabled also when the target set is in class, with info "A class is using this set. You can accept the proposal after the class." (`#ai-target-locked`) | |
| P-152 | Reject | `button#ai-reject` "Reject"; info "The proposal was thrown away. Nothing was changed." | Disabled while sending | |
| P-153 | Revise form | h3 "Change the proposal"; `textarea#ai-revise` label "What should change?", placeholder "e.g. make question 2 easier and add one more question"; attachments picker; `button#ai-revise-send` "Send" | Disabled while sending or working; empty text gives "Write what you want first." | |
| P-154 | Failed revise | error "The AI could not make that change. The proposal below is unchanged and can still be accepted." + AI error | When a revise failed but a set exists | |
| P-155 | After accept (Write with AI) | ok "Saved as \"{title}\"." + `button.primary` "Open in the editor" + `button` "Write another" | After accepting a new set | |
| P-156 | Change with AI view (opens inside Question sets) | Toolbar: `#change-back` "Back to sets" + h2 "Change \"{title}\" with AI"; `#change-message`; `#change-card` | From Change with AI on a set row or the editor | |
| P-157 | Change: prompt form | `textarea#change-prompt` label "What should change?", placeholder "e.g. make question 2 easier and add a word cloud at the end", hint "The set stays as it is until you accept the proposal."; attachments; `button.primary#change-send` "Write the proposal" / "Sending..." | When no proposal is active, an AI is ready and the set is not locked | |
| P-158 | Change: no AI | `#change-no-ai` "Changing a set with AI needs an AI. Choose one under AI in Settings." | When no AI is ready | |
| P-159 | Change: set in class | `#change-locked` "A class is using this set. You can change it after the class." | Set locked | |
| P-160 | Change: set gone | error "This set no longer exists." | Set not in the list | |
| P-161 | Change: a new set is being written | `#change-elsewhere` "A new set is being written in Write with AI. Finish or reject it there first." + `#change-go-ai` "Go to Write with AI" | A create proposal is active | |
| P-162 | Change: another set's proposal | `#change-elsewhere` "A change to \"{title}\" is being prepared. Finish or reject it first." + `#change-go-other` "Go to that change" | A modify proposal for another set is active | |
| P-163 | Change: proposal in progress | The shared proposal part (working line, preview, Accept: save over, Reject, revise form) | Proposal for this set active | |
| P-164 | Change: failed first round | error "The AI could not write the set." + AI error above the form | Last attempt for this set failed | |
| P-165 | Change: after accept | Leaves the view, shows the Question sets message "\"{title}\" was changed. The earlier version is kept in the backups folder." with Open in the editor | After Accept | |
| P-166 | Change: text kept | Prompt and attachments are kept while the view stays for the same set; reset for another set | Always | |
| P-167 | Change: Back | `#change-back` "Back to sets" closes the view (the proposal stays on the server) | Always | |
| P-168 | Attachment errors | errorText: attachments_need_claude, bad_attachment, too_many_pages ("Too many pages: at most 20 pages in one PDF and 30 pages in all."), needs_pdf, too_large | On send | |
| P-169 | Other AI errors | errorText: ai_checking, no_ai, busy ("The AI is still writing. Wait for it to finish."), no_proposal, unsupported, proposal_error, set_locked, set_not_found | On send, accept, revise, reject | |
| P-170 | How to add an AI | See Settings (`#settings-help`); the Write with AI page links to Settings by text only, no button | Settings | |

## Class

| ID | What | How it shows today | Conditions | New place |
|---|---|---|---|---|
| P-171 | Class message slot | `#class-message` error from a failed start / stop / reconnect / report / download action | After a failure | |
| P-172 | Recovery card | `#class-recovery` h2 "A class from before" | Only when state `recovery` is set or a report is being made / failed | |
| P-173 | Recovery: report working | `p.status-line.busy` "Making the report..." | Report state `working` | |
| P-174 | Recovery: report failed | error "The report could not be made. The results are in the results folder." + the error (mono) | Report state `error` | |
| P-175 | Recovery: class still running | "A class with \"{title}\" is still running (started {time})." + `button.primary#class-reconnect` "Reconnect" + hint "Reconnect to see its links and stop it here." | `recovery.kind` = live | |
| P-176 | Recovery: ended without report | "The class with \"{title}\" ended without its report." + `button.primary#class-make-report` "Make the report" + `button#class-skip-report` "No report needed" | `kind` = report_pending | |
| P-177 | Recovery: ended unexpectedly | error `#class-lost` "The last class ended unexpectedly. Its votes are kept in the folder {folder}. You can find it in Results and make its report there." + `#class-lost-open` "Open results folder" + `button.primary#class-lost-results` "Go to Results" (also dismisses the message) | `kind` = lost | |
| P-178 | cloudflared card | `#class-cloudflared` h2 "cloudflared" + "The audience joins over the internet with Cloudflare's cloudflared, which is not on this computer yet." | Only when Settings is Quick Tunnel or named tunnel and cloudflared is not found (stays while downloading) | |
| P-179 | cloudflared: download | `button.primary#cf-download` "Download cloudflared" | Not downloading | |
| P-180 | cloudflared: progress | `p.status-line.busy#cf-progress` "Downloading: {done} of {total} MB" or "Downloading: {done} MB" | State `downloading` | |
| P-181 | cloudflared: failed | error "The download did not work." + the error (mono) | State `error`; `download_busy` error if already downloading | |
| P-182 | cloudflared: manual install | hint "You can also install it yourself (Windows / macOS):" and a `pre` "winget install --id Cloudflare.cloudflared" / "brew install cloudflared" | Shown with the download button | |
| P-183 | Class card | `#class-main` h2 "Class" | Always | |
| P-184 | No sets | hint "Make or import a question set first." | Idle and no sets | |
| P-185 | Start form | h3 "Start a class" `#class-start-form` | Idle, error or finished state, with sets | |
| P-186 | Question set choice | `select#class-set` label "Question set": options "folder / sub / title", sorted by folder then title; two sets with the same label add " ({file name})"; set chosen from "Use in class" is preselected, else the first | Idle states | |
| P-187 | Start class | `button.primary.big#class-start` "Start class" (POST /api/class/start) | Disabled while the AI is being looked for, or while Quick/named tunnel is chosen and cloudflared is missing | |
| P-188 | How the audience joins line | "The audience joins over the internet (Quick Tunnel)." / "The audience joins through your own address: {url}" / "The audience joins through your named tunnel: {url}" / "The audience joins on the same Wi-Fi as this computer." + `button.small` "Change" (goes to Settings) | By Settings tunnel choice | |
| P-189 | AI line | "AI in this class: {name}" or "Wait a moment: the console is looking for an AI." | Always in start form | |
| P-190 | cloudflared needed hint | "Get cloudflared first (above), or choose same Wi-Fi in Settings." | Start blocked by missing cloudflared | |
| P-191 | Starting / checking | `p.status-line.busy#class-progress` "Starting simple-ars (attempt {n} of 3)..." / "Checking the audience link (attempt {n} of 3)..."; hint "Set: {title}"; `button.danger#class-stop` "Stop class" (no confirm) | States `starting`, `checking` | |
| P-192 | Running view | `#class-running`: ok line "Class running: {title}"; error line when the class reports one | State `running` | |
| P-193 | Open presenter page | `button.primary.big#class-open-presenter` "Open presenter page" (new tab) | When `presenter_url` exists | |
| P-194 | Run from my phone | `button.big#class-phone-qr` "Run the class from my phone" (new tab) with hint "Opens a QR code on this computer. Scan it with your phone and hold the phone sideways to run the presenter page. Don't show the QR code on the projector." | When `presenter_remote_qr_url` exists | |
| P-195 | Link rows | `#link-presenter` "Presenter page", `#link-presenter-remote` "Presenter page from another device" (only when different), `#link-audience` "Audience link": read-only input (selects on focus) + `button.small` "Copy" (shows "Copied" for 2 s, or "Select and copy" when clipboard fails) | When each URL exists | |
| P-196 | Links not ready | hint "The audience link appears here once it is ready." | No audience URL yet | |
| P-197 | Join hint | "The audience scans the QR code on the presenter page's first page, or opens the audience link." | Running | |
| P-198 | Facts | `dl.facts`: "AI in use" {name}; "Time since start" `#class-elapsed` (ticks every second, h:mm:ss or m:ss) | Running | |
| P-199 | Stop class (running) | `button.danger#class-stop` "Stop class" with inline confirm "Stop the class now?" Yes / No | Running | |
| P-200 | Stopping | `p.status-line.busy#class-stopping` "Stopping the class and making the report..." | State `stopping` | |
| P-201 | Start failed | error "The class could not start." + the error (mono) + gate text; start form shows again | State `error`; gate text: "The audience link opens, but answers cannot be sent through it. Try again, or choose same Wi-Fi in Settings." / "The audience link could not be reached. Check the internet connection and try again." / "The audience link check failed ({code})." | |
| P-202 | Start errors | errorText: class_running, set_not_found, set_has_errors, no_public_url, no_tunnel_config, tunnel_config_bad, port_busy ("The port is in use by another program, or by a class from before."), set_locked | On start | |
| P-203 | Results after stop | `#class-results` h3 "Results: {title}", the folder path (mono) or "This class has no results."; buttons `#open-results` "Open results folder", `button.primary#open-report` "Open report", `#open-zip` "Open results file (CSV zip)"; error "The report could not be made. The results are in the results folder." + detail | State `finished`; each button only when it exists; start form shows below | |
| P-204 | Open failures | errorText open_failed / outside_data in the class message | When opening fails | |
| P-205 | Tab switching | Class state is kept by the console; the view redraws from state | Always | |
| P-206 | Stop errors | errorText no_class | On stop | |
| P-207 | Reconnect errors | errorText nothing_to_reconnect | On reconnect | |
| P-208 | Report errors | errorText no_pending_report, report_busy | On make / skip | |

## Results

| ID | What | How it shows today | Conditions | New place |
|---|---|---|---|---|
| P-209 | Title and intro | `#results` h2 "Results"; hint "Your classes, newest first. Each class has its own folder with the answers (CSV files) and the report." | Always | |
| P-210 | Results message | `#results-message`: error from a failed list read, or info "The class was moved to the {bin}." after delete | After load or delete | |
| P-211 | Loading | blank list until the first answer | Until GET /api/runs answers | |
| P-212 | Empty | `p.hint#results-empty` "No classes yet. They appear here after you start a class." | No runs | |
| P-213 | Run row | `li.run-row[data-run]`: date and time (from the class start, or the folder name), title (class title, else file name, else folder name), "{n} questions answered" / "1 question answered" (when any), status | One per class, newest first | |
| P-214 | Status | `span.status-line[data-status]`: "Report ready" (ok), "No report yet", "Did not stop" (warn), "Running now", "No answers", "Making the report…" (busy) | By status; working shown while the report is made | |
| P-215 | Did-not-stop hint | "The computer may have shut down during class. Make the report to finish it." | Status `did_not_stop` and not working | |
| P-216 | Open folder | `button.small[data-act="folder"]` "Open folder" | Always (the only button for a running or working class) | |
| P-217 | Open report | `button.primary.small[data-act="report"]` "Open report" | Status `report_ready` | |
| P-218 | Make report | `button.small[data-act="make"]` "Make report" (primary) or "Make report again" | Not for `running`, `working`, `no_answers`; disabled while any report is being made | |
| P-219 | Delete | `button.danger.small[data-act="delete"]` "Delete" with inline confirm "Move this class to the {bin}? You can put it back from there." | Not for running/working; disabled while any report is being made | |
| P-220 | Per-row error | `p.message.error`: the error text of a failed open/make/delete, or "The report could not be made." (+ the engine error in mono) for the last failed report | Per row | |
| P-221 | Report polling | List is read again every second while a report is being made (only while the tab is visible and the area is open); also reloaded when the class state changes | Automatic | |
| P-222 | Errors | errorText: no_run, report_busy, trash_failed (+ no_recycle_bin), open_failed, outside_data | On action | |
| P-223 | Platform | Trash / Recycle Bin wording | By platform | |

## Settings

| ID | What | How it shows today | Conditions | New place |
|---|---|---|---|---|
| P-224 | Question sets folder card | `#settings-sets-dir` h2 "Question sets folder"; the path `#sets-dir-path` (mono); "(the console's own folder)" when it is the default; hint "Choose a folder in Dropbox, Google Drive or iCloud to have your sets on every computer you use." | Always | |
| P-225 | Folder missing | error `#sets-dir-gone` "This folder is not there. Connect the drive, or choose another folder." | When the folder is not available | |
| P-226 | Choose folder… | `button#sets-dir-choose` "Choose folder…" opens the system folder dialog (POST /api/sets_dir/choose); disabled while moving | Always; errors: dialog_open, no_file_dialog; cancelling the dialog changes nothing | |
| P-227 | Open folder | `button#sets-dir-open` "Open folder" in the file manager | Disabled when the folder is missing; Settings only (not in the Question sets missing-folder view) | |
| P-228 | Use the default folder | `button#sets-dir-default` "Use the default folder" | Only when the folder is not the default; disabled while moving; Settings only | |
| P-229 | Folder question (chosen) | `#sets-dir-question`: "Use this folder for the question sets:" + path; buttons `#sets-dir-move` "Move my sets there" (primary), `#sets-dir-use` "Use this folder as it is", `#sets-dir-cancel` "Cancel"; hint "Move my sets there: your sets, folders and pictures move to the new folder; nothing already there is replaced. Use this folder as it is: the console shows the sets in that folder, and yours stay where they are." | After choosing a folder; Move my sets there is hidden when the current folder is missing (hint "The console shows the sets in that folder.") | |
| P-230 | Folder question (default) | "Use the console's own folder for the question sets again?" with the same three buttons | After Use the default folder | |
| P-231 | Moving state | `p.status-line.busy#sets-dir-busy` "Moving the sets…" | While the change runs | |
| P-232 | Folder result | `#sets-dir-message`: ok "The question sets folder was changed. {n} items moved." or "The question sets folder was changed."; info when some were left, with "These were not moved and are still in the old folder:" and the list | After the change; the Question sets tab goes to the top folder and any open editor closes | |
| P-233 | Folder blocked by unsaved editor | error "The editor has unsaved changes. Save them or leave the editor first." | Choosing or defaulting while the editor is dirty | |
| P-234 | Folder errors | errorText sets_dir_bad, sets_dir_busy, sets_dir_missing, open_failed | On action | |
| P-235 | How the audience joins card | `#settings-tunnel` h2 "How the audience joins", hint "Used for the next class."; one form with a radio group `input[name=tunnel][data-tunnel]` | Always | |
| P-236 | Option: Quick Tunnel | radio `quick` "Quick Tunnel (internet)" hint "Works on any network. A new address for every class." | Always | |
| P-237 | Option: named tunnel | radio `named` "My Cloudflare named tunnel" hint "A fixed address from your own Cloudflare tunnel. The console starts and stops the tunnel with each class." | Always | |
| P-238 | Named: config file | label "Config file", path `#tunnel-config-path` or "No file chosen" | Always shown | |
| P-239 | Named: Choose file… | `button#tunnel-config-choose` "Choose file…" (system file dialog; chosen file saved at once) | Disabled unless the named option is selected | |
| P-240 | Named: Import tunnel file (.zip)… | `button#tunnel-config-import`; hint "Got a tunnel zip? Import it here. The console puts its files in the .cloudflared folder for you." | Disabled unless named is selected | |
| P-241 | Named: replace question | `#tunnel-import-replace` "{files} is already in the .cloudflared folder and is different. Replace it?" + `#tunnel-import-replace-yes` "Replace" + `#tunnel-import-replace-no` "Cancel" | When the import would overwrite different files; dropped when another option is picked | |
| P-242 | Named: import result | ok "Imported {file}." or errorText (bad_tunnel_zip with its reasons, cant_write_cloudflared, nothing_to_replace, dialog_open, no_file_dialog) | After import | |
| P-243 | Named: config check | `#tunnel-config-check` ok "Address: {url} (port {port})" or error "This config file can't be used: {why}" | When a file is chosen | |
| P-244 | Option: My own address | radio `public_url` "My own address" hint "An address from a tunnel you run yourself. Keep it running during class and point it at http://127.0.0.1 and the port below." | Always | |
| P-245 | Own address: Address | `input#public-url[type=url]` placeholder "https://ars.example.org" | Disabled unless My own address is selected | |
| P-246 | Own address: Port on this computer | `input#public-port[type=number]` min 1024, max 65535 | Disabled unless My own address is selected | |
| P-247 | Option: Same Wi-Fi only | radio `none` "Same Wi-Fi only" hint "The audience's phones must be on the same Wi-Fi as this computer. Needs no internet." | Always | |
| P-248 | Save (tunnel) | `button.primary#tunnel-save` "Save"; ok "Saved."; errors under the form `#tunnel-message` (no_public_url etc.) | Always; the draft is kept across refreshes until saved | |
| P-249 | AI card | `#settings-ai` h2 "AI", hint "The AI the console uses to write questions, group word clouds and check names." | Always | |
| P-250 | AI not ready | error `#settings-ai-not-ready` "{name} is chosen but not ready on this computer. AI question writing is off until it is." | When a chosen AI is not ready | |
| P-251 | AI options | radios `input[name=ai][data-ai]`: "Claude Code (recommended)", "Gemini (Antigravity)", "ChatGPT (Codex, experimental)", "API key", "No AI" (hint "Classes still work: word clouds are not grouped and names show as typed.") | Always | |
| P-252 | AI status per option | `span[data-ai-status]`: "Ready" / "Not found on this computer" / "Not set up" (API) / "Checking…" / "Not ready: {why}" | Not for No AI | |
| P-253 | AI chosen automatically | " (chosen automatically)" next to the picked option | When no saved choice | |
| P-254 | API key form | `#ai-api`: Service radios `[data-service]` "Anthropic" / "OpenAI-compatible service"; "Service address" `[data-env="base_url"]` (OpenAI only, placeholder https://api.openai.com/v1, hint); "API key" password `[data-env="api_key"]` (placeholder "A key is saved" when saved; hint "Kept only on this computer." or "A key is saved. Type a new one to replace it."); "Model" (hint "Needed." for OpenAI, "Optional." for Anthropic); "Model for sorting answers" (Optional); "Timeout (seconds)" (placeholder 60, "Optional. Default 60."); "Reasoning effort" (OpenAI only, placeholder low, "Optional, for services that support it.") | Only when "API key" is selected | |
| P-255 | Remove the saved key | `button#env-remove-key` "Remove the saved key"; ok "The key was removed." | Only when a key is saved | |
| P-256 | Save (AI) | `button.primary#ai-save` "Save"; ok "Saved." (API: "Saved. The console is looking for an AI again.") | Disabled until a choice exists | |
| P-257 | Check again | `button#settings-ai-check` "Check again" (POST /api/ai/check) | Disabled while checking | |
| P-258 | How to add an AI | `button#settings-ai-help` "How to add an AI" shows or hides the card `#settings-help` and scrolls to it | Toggle | |
| P-259 | Help card | h2 "How to add an AI", "The console looks for these, in this order. Install one, then press Check again."; sections Claude Code (recommended), Gemini (Antigravity), ChatGPT (Codex, experimental), An API key each with text; links "Claude Code: install page", "Antigravity: download page", "Codex: install page" (new tab); "After installing, press Check again. Restarting the console is not needed."; "You can also write a set with the make-ars-questions skill in claude.ai and import the file here." | Hidden until opened | |
| P-260 | AI messages | `#ai-settings-message` ok/error | After save, remove, check | |
| P-261 | Other card | `#settings-other` h2 "Other" | Always | |
| P-262 | Update check | checkbox `#update-check` "Tell me when a newer console is available", hint "Checked when the console starts. The console never updates itself." (saves at once) | Always | |
| P-263 | Open data folder | `button#open-data` "Open data folder"; hint "Your sets, results, backups and settings are kept here." | Always | |
| P-264 | Save logs for support | `button#support-logs` "Save logs for support"; hint "Makes one zip file you can send by email when something goes wrong. It holds no API keys, sets or the audience's answers." | Always | |
| P-265 | Logs saved | `#support-result`: "Saved: {path}" `#support-path` + `button#support-open` "Open folder" | After saving logs | |
| P-266 | Other errors | `#other-message` errorText (open_failed, forbidden) | On failure | |

## About

| ID | What | How it shows today | Conditions | New place |
|---|---|---|---|---|
| P-267 | About card | `#about` h2 "About" | Always | |
| P-268 | Descriptions | "simple-ars is a small audience response system: multiple-choice polls, word clouds grouped by AI, quizzes and party games. It runs on this computer, and the audience answers on their phones through a link or QR code, with no app and no account." and "The simple-ars console lets you make question sets, write them with AI and run classes from this page, without a terminal." | Always | |
| P-269 | Facts list | `dl#about-facts`: "Console version" `#about-console-version`, "simple-ars version" `#about-core-version`, "Made by" Samson Chen, "License" "MIT (free to use, change and share)" | Always | |
| P-270 | Links | "Source code" `#about-repo` (GitHub), "Website" `#about-site` (English site, or the Chinese site in zh-TW), "Report a problem" `#about-issues` (GitHub issues); all open in a new tab | Always | |
| P-271 | Update line | `p.notice.info#about-update` "A newer version of the console ({version}) is available." + link "Download it" | Only when a newer console exists | |
| P-272 | Issues hint | "When something goes wrong, save the logs in Settings and attach the file to your report." | Always | |

## Counts

| Section | Items |
|---|---|
| Page frame | 22 |
| Question sets | 50 |
| Set editor | 61 |
| Write with AI and Change with AI | 37 |
| Class | 38 |
| Results | 15 |
| Settings | 43 |
| About | 6 |
| **Total** | **272** |
