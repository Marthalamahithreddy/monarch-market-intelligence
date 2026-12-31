# Ten first tasks

Small, useful and separate from each other. Before you start, open an issue that names the task, so that two people do not do the same one. [CONTRIBUTING](../CONTRIBUTING.md) explains how to run and test MMI.

## Without writing code

### 1. Try MMI on a computer it has not seen

MMI is tested on a Mac, and on GitHub's own Windows and Linux computers. Nobody has reported from an ordinary Windows computer, or from Linux with a desktop.

Install it as the [README](../README.md#get-the-live-app) says. On Linux, use the line for a Mac. Then try the icon, **Stop MMI** and the switch that starts MMI when you sign in. On Windows, keep the version you have and press **Update** when the next one is out.

**Done when** an issue says what you use, what worked, and what you saw where it did not.

### 2. Show us how your broker's file looks

MMI reads trades from Excel and CSV files, but it has never been tried with a real file from Schwab, Fidelity or Robinhood.

Try yours under Portfolio, then Trades. **Do not send the file.** Copy its heading row, and make up two or three rows that look like the real ones.

**Done when** an issue names the broker, shows the headings with the made-up rows, and says what MMI got wrong. With some Python, add it as a test in `backend/tests/test_import.py`.

## Words and facts

### 3. Explain a missing word in the Guide

New investors meet words that the Guide does not explain yet: buyback, dilution, short selling, goodwill, return on equity.

Add one entry, or add the word to one that fits, in `frontend/src/guide/content.ts`. The entries around it show the form. `short` may have 200 letters at most.

**Done when** searching the Guide for the word finds a plain explanation, and `tests/test_guide.py` passes.

### 4. Add a spin-off that MMI cannot find

MMI finds most spin-offs by itself, in the form that the new company files with the SEC (Form 10). Some use another form, and those have to be in the list in `backend/app/spun.py`. One is missing: Millrose Properties, from Lennar in February 2025.

Find the shares received for each share held in the company's announcement or its SEC filing. The top of the file says how to prove it with the prices of that day.

**Done when** the entry is in the list, the pull request links to the source and shows the sum, and `tests/test_spinoffs.py` passes.

### 5. Add a big investor

`INVESTORS` in `backend/app/investors.py` lists ten well-known investors. Bill Ackman's Pershing Square is not among them.

Find the number the SEC gave the firm, and check that its latest 13F report shows up correctly on the Market page. The word "ten" also stands in the Guide, in `BigInvestors.tsx` and in `docs/features.md`.

**Done when** its largest holdings match the report on the SEC's website.

## A little code

### 6. Quiet a warning when the pages are built

`bun run build` can warn that two imports have no file extension: one in `frontend/vite.config.ts` and one in `frontend/src/theme/engine.ts`. A later version of Vite may refuse them.

Add `.ts` to both, and allow that in `frontend/tsconfig.json`.

**Done when** the warning is gone, and both `bun run build` and `bun run build:site` work.

### 7. Hide the name of the home folder in `mmi doctor`

`mmi doctor` prints whole paths, such as `/Users/anna/Library/...`. People will paste that into an issue, with their name in it.

In `backend/doctor.py`, show the home folder as `~`. Paths elsewhere stay as they are, also on Windows.

**Done when** no line shows the home folder, and a test in `backend/tests/test_terminal.py` checks it.

### 8. Test how numbers are written

`frontend/src/lib/format.ts` turns 3440000000000 into $3.44T, and writes every percentage and date in the app. It has no tests of its own.

`backend/tests/test_dashes.py` shows how a Python test can run a TypeScript file with Node. Try zero, a loss, a missing number, and figures just below a thousand, a million and a billion.

**Done when** a new test file covers `compact`, `percent`, `number` and `money`. If one of them surprises you, open an issue.

### 9. Add `mmi year` to the terminal

`mmi portfolio` and `mmi goals` answer in the terminal, but the page Your year has no command.

In `backend/mmi.py`, follow `goals` and `show_goals`, and ask `/api/portfolio/year`. Say what the year gained, what an S&P 500 fund would have, the dividends, and the holdings that mattered most.

**Done when** `mmi year` and `mmi year 2025` answer, `--hide` shows no amounts, and the command is in the lists at the top of `backend/tests/test_terminal.py`.

### 10. Listen to MMI

People who cannot see the screen use a screen reader, such as VoiceOver on a Mac or NVDA on Windows. Nobody has gone through MMI with one.

Turn it on, close your eyes, and try to find a company, read its price and set an alert.

**Done when** an issue lists where you got stuck. Fixing one of them, often with a single label, makes a good first pull request.
