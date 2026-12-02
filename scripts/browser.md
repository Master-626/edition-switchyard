# Reproduce the workbench proof

Use fresh locations: the check deliberately saves a patch selection, exports new ZIPs and imports those downloaded files into new audits.

1. Install Edition Switchyard from the README, then run `python -m edition_switchyard -w ./desk-demo demo` and `python -m edition_switchyard fixtures ./switch-fixtures`.
2. Start `python -m edition_switchyard -w ./desk-demo serve --port 8769`.
3. In another terminal, at the repository root, run `npm install --no-save --package-lock=false playwright-core@1.63.0` and `npx playwright-core install chromium`.
4. Run `node scripts/browser.cjs http://127.0.0.1:8769 ./proof-evidence ./switch-fixtures`. The evidence includes genuine browser screenshots and hashes of both ZIP/report downloads.

If using an installed Chrome, set `CHROME_PATH` to its executable. To save a raw WebM, run `npx playwright-core install ffmpeg` and set `RECORD_VIDEO=1`. These tools are optional QA dependencies, not requirements for using the workbench.
