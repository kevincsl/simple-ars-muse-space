# Where things moved (console 1.4.1 → new look)

For people who used the console before. Nothing was removed; some things moved.

## Whole page

| Before | Now |
|---|---|
| Tabs across the top: Question sets, Write with AI, Class, Results, Settings, About | A sidebar on the left: **Class**, **Question sets**, **Write with AI**, **Results**, then **Settings** and **About** |
| The page opened on Question sets | The page opens on **Class** |
| Language menu at the top right | Bottom of the sidebar (globe icon) |
| Versions only in About | Also at the bottom of the sidebar (About still has them) |
| Update and "core too old" lines under the tabs | Notices at the top of the content |
| Messages after an action (saved, added, failed) under the tabs | A message at the bottom of the window (Question sets keeps its own messages under its header, see there); ok messages go away after 8 seconds, errors stay until you close them (×) |
| Is a class running? Only in the Class tab | Also a green dot next to **Class** in the sidebar |

## Question sets

| Before | Now |
|---|---|
| **New set** card at the bottom of the page | **New set** button at the top right; the form opens under the page title |
| **Import a set** card at the bottom | **Import a set** button at the top right; the form opens under the page title, with **Choose file…** |
| **New folder** next to the path line | **New folder** button at the top right |
| Path line "All sets › …" always shown | Shown inside a folder; at the top the page title says it |
| Every set row: Edit, Change with AI, Use in class, Export, Duplicate, Rename file, Delete | **Use in class** and **Edit** on the row; **Change with AI**, **Export**, **Duplicate**, **Rename file** and **Delete** in the row's **⋯** menu |
| Every folder row: Rename, Delete | Click the folder name (or **›**) to open it; **Rename** and **Delete** in the row's **⋯** menu |
| File name under every set title | Shown in the row's grey line only when it differs from the title |
| Ticked items: a bar with Move to…, Delete, Clear selection | The same bar, now staying at the top while you scroll |
| "No question sets yet" line | An empty page with **New set** and **Import a set** buttons |
| Change with AI: Back button and title at the top | **← Back to sets** link above the title |
| Messages after an action in Question sets (saved, moved, imported) | A notice under the page header, with a close (×) button; it stays until you close it or the next action replaces it |
| Question sets page title in a card | The page title and a short description at the top; no card around the list |

## Class

| Before | Now |
|---|---|
| A **Class** card with the title "Class" | The page title "Class"; the start form is a panel called "Start a class" |
| The way the audience joins and the AI as plain text lines | Two quiet lines, each with a **Change** link that opens Settings |
| "Get cloudflared first" hint under the form | A warning line to the left of **Start class** |
| A running class: a green line, buttons, links and facts one under the other | One panel: a strip with "Running", the set title, time since start and AI in use, **Stop class** on the right, then **Open presenter page** and **Run the class from my phone** |
| Link rows with a plain label and text | Label, a read-only field, and a copy button that shows "Copied" |
| "Presenter page from another device" | "Presenter page (other device)" |
| Starting and checking: one status line | The same panel with a progress bar and **Stop class** |
| Results after a class: path and three buttons in a card | A results panel above the start form: title, start time, **Open report**, **Open results folder**, **Open results file**; the full path is the folder button's tooltip |
| A class from before, cloudflared download | Panels with the same buttons; the lost-class message has **Go to Results** first |
| "Make or import a question set first." | An empty state with **Go to Question sets** (hidden while the welcome card asks something) |

## Results

| Before | Now |
|---|---|
| Rows with the date, title, status text and four buttons | List rows: title with a status badge, then date and number answered |
| Open folder, Open report, Make report, Delete in a row | **Open folder** and the main button (**Open report** or **Make report**) on the row; **Make report again** and **Delete** in the row's **⋯** menu |
| Blank list while loading | Three placeholder rows |
| "No classes yet" line | An empty state with **Start a class** |

## Set editor

| Before | Now |
|---|---|
| Buttons and title at the top of the page, scrolling away | A toolbar that stays at the top: **Back to sets**, the set title, save status, **Change with AI**, **Save** |
| **Save** always the main button | **Save** is the main button only when there is something to save |
| Check in a card of its own | One notice line at the top; errors and warnings in full; pictures under a "Pictures" fold |
| Set, Look and every question fully open | **Look** is a fold (open when the set has a look); each question is one line (number, type, title, short facts) that opens on click |
| Subtitle, ID and picture always shown | Under a "Subtitle, ID and picture" fold in each question; the ID is called "ID (for results files)" |
| Up, Down, Remove as text buttons | Icon buttons on the question line and on each option |
| Options as big blocks | One row each: number, text, picture, Up, Remove; **Add option** under the list |
| The same hint under every question | Each hint shows once, under the first open question that has it, and is in the field's tooltip after that |
| Correct answers as plain ticks | Tick chips |
| Four add buttons under the list | One row of four buttons at the end, with the scoreboard hint |
| Unknown keys in a card | Rows "Set in the file:" with **Remove**; the top-level ones under "Other settings in the file" |
| Pictures: browser file control | **Choose picture** / **Change picture** / **Remove** in the page's language |

## Write with AI and the proposal

| Before | Now |
|---|---|
| An "AI" status card | The AI as a badge at the top right of the page; "chosen, checked and added in Settings" under it |
| Card title "Write a new set with AI" and the "makes a new set" line | The page title; the "makes a new set" line is part of the page description |
| Attachments: browser file control | **Choose files…** in the page's language, with a list and a **Remove** button per file |
| No AI: a text box | An empty state with the reason and what to do |
| Proposal: Accept and Reject under the preview | A bar at the top of the proposal, staying there while you scroll: set title, check in one line, **Accept**, **Reject** |
| The AI's summary in a plain block | An info notice above the set |
| The set shown as lines of text | The set shown as a framed document: numbered questions, options as rows, the right answers marked green with "correct" |
| "Change the proposal" in a card | A section under the proposal |
| After accepting: a message with buttons | A "Saved as …" state with **Open in the editor** and **Write another** |
| Change with AI: Back button and title in the page | A sub-page of Question sets with a toolbar like the editor's |

## Settings

| Before | Now |
|---|---|
| Four cards | Four sections: title and description on the left, controls on the right |
| Question sets folder: path in a card, three buttons | Path on one line (full path in the tooltip); **Choose folder…**, **Open folder**, **Use the default folder**; the folder question opens in place with **Move my sets there**, **Use this folder as it is**, **Cancel** |
| How the audience joins: radio list with every option's controls showing | One card per option; an option's own controls show only when it is chosen |
| **Save** always on | **Save** is on only after a change; "Saved." shows next to it |
| AI: radio list and a status after each | Five cards with a status badge; "Claude Code" has the line "Recommended · Chosen automatically" |
| API key form always visible | Inside the API key card, shown when chosen; **Service** as a two-way switch |
| **Check again**, **How to add an AI**, **Save** in a row | At the foot of the AI section: **Check again** and **How to add an AI** on the left, **Save** on the right; the help opens under the foot, with numbered steps |
| Other: checkbox and two buttons | One line each: hint on the left, button on the right |

## About

| Before | Now |
|---|---|
| A card with text and a list | The page title, the description, one list of versions, maker, license and links (links shown short, same targets) |
| Update notice inside the card | An info notice at the top of the page (also at the top of every page) |
| "Save the logs in Settings" as plain text | The same line with a **Go to Settings** link |

## Welcome

| Before | Now |
|---|---|
| A card above the tabs | A centered panel with an icon, the question and large buttons, in the same column as Class |
| Class empty behind the card | When Class has nothing else to show, the card is the whole page; in other areas it stays above the page |
| "Adding the samples…" under the buttons | A spinner in the button and the same line |
