# Agents on Rails: companion code

The runnable code for *Agents on Rails: Building Reliable AI Agents with Google ADK* by Rakesh Singh.

The book builds one project, the customer-support bot of **Wendlow Home**, a fictional online retailer, chapter by chapter. Wendlow Home, its staff and its customers are invented.

## Using this repository with the book

**Each chapter has its own folder.** `chapters/ch05` holds the bot's code exactly as it stands at the end of Chapter 5, and so on for every chapter from `ch02` to `ch20` (`ch01` and `ch21` have no code). Each folder runs and tests on its own, and each has a README listing what changed since the chapter before.

```
agents-on-rails/
|-- chapters/
|   |-- ch02/      Chapter 2: your first agent
|   |-- ch03/      Chapter 3: tools
|   |-- ...
|   `-- ch20/      Chapter 20: the finished bot
|-- my-work/      yours: Chapter 2's agent, and copies to experiment with (Git ignores it)
|-- wendlow_support/, services/, ...   the latest code (the same as chapters/ch20)
|-- .env.example   copy to .env here; every chapter folder uses it
`-- requirements.txt
```

- Each chapter's code is also tagged in Git (`ch02`, `ch03` …), so `git diff ch04 ch05` shows a chapter's changes.
- Exercise solutions are in `exercises/chNN/`, each with tests.
- The book was tested with the ADK version pinned in `requirements.txt`. Newer versions are noted in `CHANGELOG.md`; errors in the book are listed in `ERRATA.md`.

## Set up once

The book's Chapter 2 (section 2.4) walks you through this. Requirements: Python 3.11 or later, and either a Gemini API key or a Google Cloud project with no key at all (the book's Appendix B, sections B.2 and B.6, shows both). On Windows, work in WSL (the Windows Subsystem for Linux).

```bash
cd ~
git clone https://github.com/agents-on-rail/agents-on-rails
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env      # then choose option 1 (key) or 2 (no key) in it
```

One `.env` in the repository's root folder serves every chapter folder and everything in `my-work`: ADK looks for `.env` in the agent's folder and then in each folder above it. Never commit `.env`: it holds your key, and `.gitignore` already excludes it.

## Run a chapter's code

Only one ADK Web can run at a time: stop the previous one (Ctrl+C in its window) before you start another.

```bash
source ~/agents-on-rails/.venv/bin/activate   # from any folder
cd ~/agents-on-rails/chapters/ch05
adk web                   # open http://127.0.0.1:8000 and choose wendlow_support; Ctrl+C stops it
adk run wendlow_support   # or talk to the bot in the terminal; type exit to finish
python -m pytest -q       # this chapter's tests: no API key, no network
```

From Chapter 13 on, you can also run the bot from your own code, as a customer:

```bash
python -m wendlow_support.client olivia   # from the chapter folder; type quit to leave
```

To experiment, copy a chapter folder into `my-work` first (`cp -r chapters/ch05 my-work/ch05`), so the book's version stays as it was and `git pull` never conflicts with your changes.

Always start `adk web` and `adk run` from the chapter folder itself (the folder that contains `wendlow_support`), never from inside `wendlow_support`.

Customers in the demo data: `olivia`, `ethan`, `sofia`, `ananya`.

## What is where

| Folder | Contents | Chapters |
| --- | --- | --- |
| `chapters/chNN/` | The code at the end of each chapter | 2–20 |
| `wendlow_support/` | The support bot: agents, tools, callbacks, nodes, workflow, App, client | 2–20 |
| `services/` | Wendlow Home's pretend systems: orders, customers, FAQ, payments, tickets | 3 onwards |
| `wendlow_platform/` | The platform: guardrails, `build_app`, register, lifecycle, operations | 16–20 |
| `wendlow_stock/` | The warehouse team's stock agent, offered over A2A | 18 |
| `evals/` | The evaluation set, criteria and a custom metric | 15 |
| `tests/unit/` | Tests with scripted models: no API key, no network | all |
| `exercises/chNN/` | Exercise solutions with tests | 2–20 |
| `deploy/` | Cloud Run deployment script and notes | 17 |
| `docs/runbooks/` | The support bot's runbook | 20 |

## Tests

From the repository's root folder, for the latest code:

```bash
pytest
```

Unit tests never call a model and need no key. To evaluate the bot against a real model (Chapter 15), from `chapters/ch15` or a later chapter folder:

```bash
adk eval wendlow_support evals/support.evalset.json \
    --config_file_path evals/test_config.json --print_detailed_results
```

## For maintainers: how the chapter folders are made

The chapter folders are generated; never edit them by hand. Change the code on `main`, record each chapter's commit in `chapter-tags.txt` (`sh tag_chapters.sh` moves the Git tags to match), then run:

```bash
python make_chapter_folders.py          # rewrite chapters/
python make_chapter_folders.py --check  # what CI runs: fails if a folder is out of date
```

## Licence

MIT. See `LICENSE`. The book's text is not covered by this licence.
