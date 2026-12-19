# Variants

The main simple-ars app runs on the presenter's laptop ([src/](../src/)). A **variant** is a version that runs somewhere else, for example on Google Apps Script with a Google Sheet, so the presenter doesn't need a laptop. Each variant lives in its own folder here, so everyone finds it from one place and the issues stay in one tracker.

## Rules for a variant

- **One folder**: `variants/<short-name>/`, for example `variants/muse-apps-script/`. Everything for the variant goes inside it.
- **Don't change the main app in the same pull request.** If the variant needs something from `src/`, `docs/` or the website, send that as a separate pull request.
- **A README.md in English** that says what it is, who maintains it, how to set it up, how to test it, and what works differently from the main app. A Traditional Chinese `README.zh-TW.md` next to it is welcome. Never Simplified Chinese.
- **No secrets in the code.** Admin keys, spreadsheet IDs and tokens come from the platform's settings store (in Apps Script: `PropertiesService.getScriptProperties()`), never from a constant someone has to edit. The README says how to set them.
- **Same audience rules where the platform allows**: answers stay hidden on phones until Stop, user text is shown as text (never as HTML), and UI text is in English or Traditional Chinese.
- **Commit subjects start with the variant's name**, for example `Muse version: phones show the countdown`, because they go into the simple-ars changelog.
- The variant's maintainer reviews changes to it first. Samson merges.

The tests (`uv run pytest`) and the release script don't cover variants; each variant's README says how to test it by hand.

## Variants so far

None yet.
