# Helping with MMI

Thank you for looking. MMI is a free stock research app for people who are not experts, and it gets better mostly through people who try it and say what was unclear.

## Without writing code

- **Tell what went wrong or confused you**, with [one of the forms](https://github.com/Marthalamahithreddy/monarch-market-intelligence/issues/new/choose). A sentence you had to read twice counts as a problem.
- **Check a number** against the company's filing or your broker, and report it if it differs.
- **Try it on your computer.** An ordinary Windows computer, and files from Schwab, Fidelity or Robinhood, are still untested.

Everything on GitHub is public. Leave out your trades, account numbers, keys and email address.

## Run it on your computer

You need [Git](https://git-scm.com), [uv](https://docs.astral.sh/uv/) and [Bun](https://bun.sh). uv fetches the right Python by itself.

```sh
git clone https://github.com/Marthalamahithreddy/monarch-market-intelligence.git
cd monarch-market-intelligence
```

Then use two terminal windows, both in that folder. The first runs the program behind the pages:

```sh
cd backend
uv run uvicorn app.main:app --reload --port 8000
```

The second shows the pages, and updates them as you save a file:

```sh
cd frontend
bun install
bun run dev        # open the address it prints
```

If your own MMI is running, stop it first in Settings, because both use port 8000. A copy made with git keeps its trades and notes in its own `data` folder, so you cannot harm the ones in an MMI you installed. For company accounts, add your name and email in Settings: the SEC wants a contact, and nobody else receives it.

## Where things are

| Folder or file | What it holds |
|---|---|
| `backend/app/` | One file for each subject, such as `goals.py` or `dividends.py`. `main.py` lists the addresses the pages ask |
| `backend/tests/` | Tests, with made-up data |
| `backend/mmi.py` | The command for the terminal |
| `frontend/src/pages/` | One file for each page |
| `frontend/src/components/` | The parts of the pages |
| `frontend/src/guide/content.ts` | The Guide, and the text behind every **?** |
| `frontend/src/styles.css` | All styles. The scale for spaces and text is at the top |

[How MMI works](docs/how-it-works.md) explains the harder parts, and why they are done that way.

## Before you send a change

```sh
cd backend
uv run pytest              # needs no internet
uv run ruff check .
uv run ruff format .
cd ../frontend
bun run build              # also checks the types
```

GitHub runs the same checks on every pull request, and starts and updates MMI on Linux and Windows. Some tests use [Node](https://nodejs.org) 22.18 or newer, and are skipped without it.

- **Keep it small.** One change in each pull request. For anything larger than an afternoon, open an issue first, so that no work is wasted.
- **Add a test** that fails without your change.
- **Keep the words up to date.** A new or changed feature needs its entry in the Guide and a line at the top of the [changelog](CHANGELOG.md), under `## Unreleased`.
- **Look at it** on a narrow and a wide screen, in light and in dark, and add a picture to the pull request if it can be seen.

## What fits MMI

- **Private.** No account, no tracking, and nothing about the person leaves the computer unless they turn it on.
- **Free.** It must work without paying anyone, for the person who uses it and for the project.
- **Honest.** Real numbers, estimates and pretend money are marked apart. If a figure is uncertain or missing, MMI says so and does not guess. No advice to buy or sell.
- **Plain words.** Short sentences that a new investor understands. No long dashes: a test looks for them.
- **One design.** Spaces, text sizes and colours come from the scale. A test fails if a page brings its own.

MMI will not place real orders, cover options, or show live prices on the website. The first is too risky, the second is not for beginners, and Yahoo's prices may not be republished.

## Where to start

Pick one of the [ten first tasks](docs/first-tasks.md). Questions are welcome in an issue, also small ones.

Be kind, and assume that others mean well. By sending a change, you agree that it is shared under the [MIT licence](LICENSE).
