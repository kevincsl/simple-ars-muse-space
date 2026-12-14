# simple-ars-console: Decisions

Console decisions only. The core's decisions are in `../../docs/decisions.md` and apply to the core only.

| # | Decision | Why |
|---|---|---|
| C1 | Set editor is part of the console; the core's Q15 is unchanged. | The core stays a plain engine with no editing UI. |
| C2 | Sets stored as YAML folders; comments not kept after editing. | Plain files the teacher can copy and open; rewriting the YAML from the editor drops comments. |
| C3 | Closing the console stops a running class. | The engine runs as the console's child process; no orphans left behind. |
| C4 | Never updates itself. | Updates are the teacher's choice. |
| C5 | Own project, own lock file. | Keeps the core's `pyproject.toml` and `uv.lock` unchanged. |
| C6 | Added 2026-12-14 (Samson): the AI is chosen in Settings from Claude Code, Gemini (Antigravity), API key or No AI; Claude Code first by default; an explicit choice is never replaced by another AI. | The teacher decides which AI is used; a silent switch would send work to an AI they did not choose. |
| C7 | Added 2026-12-14 (Samson): a set is changed with AI from Question sets ("Change with AI" next to Edit, and in the editor); Write with AI only writes new sets. | Changing a set belongs with Edit, where the teacher already works on that set; Write with AI stays one plain task. |
| C8 | Added 2026-12-14 (Samson): Write with AI and Change with AI take PDFs and pictures in any common format (PNG, JPEG, WebP, GIF, BMP, TIFF, HEIC); the console turns them into page pictures, and the AI types the questions and names a box for each figure, which the console cuts out. New console dependencies: pypdfium2 (PDF pages to pictures) and pillow-heif (HEIC photos). | Teachers send the quiz sheet they already have, as a PDF or a phone photo, and expect it converted, figures included. Cutting in the console keeps the figures sharp and checkable. pypdfium2 (Apache-2.0 or BSD-3-Clause) and pillow-heif (BSD-3-Clause) allow shipping, and both are small wheels with no system install. The teacher zip holds no wheels: uv downloads them from PyPI on the teacher's computer. pillow-heif's wheels carry libheif and libde265 (LGPL, loaded as shared libraries) and the x265 encoder (GPL-2.0); the console only reads HEIC and never uses the encoder. |
