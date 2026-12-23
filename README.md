# Agents on Rails: companion code

The runnable code for *Agents on Rails: Building Reliable AI Agents with Google ADK* by Rakesh Singh.

The book builds one project, the customer-support bot of **Wendlow Home**, a fictional online retailer, chapter by chapter. Wendlow Home, its staff and its customers are invented.

## Using this repository with the book

The book was tested with the ADK version pinned in `requirements.txt`. Newer versions are noted in `CHANGELOG.md`; errors in the book are listed in `ERRATA.md`.

## Set up once

The book's Chapter 2 (section 2.4) walks you through this. Requirements: Python 3.11 or later, and either a Gemini API key or a Google Cloud project with no key at all (the book's Appendix B, sections B.2 and B.6, shows both). On Windows, work in WSL (the Windows Subsystem for Linux).

```bash
cd ~
git clone https://github.com/agents-on-rail/agents-on-rails
cd agents-on-rails
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

Your key goes in `~/agents-on-rails/.env`: section 2.5 moves it there from the agent that `adk create` makes. One `.env` in the repository's root folder serves everything in the repository, `my-work` included: ADK looks for `.env` in the agent's folder and then in each folder above it. `.env.example` shows what goes in it, including the option with no key (Appendix B, section B.6). Never commit `.env`: it holds your key, and `.gitignore` already excludes it.

`my-work/` is your own folder: Git ignores everything you put in it.

## Run a chapter's code

Only one ADK Web can run at a time: stop the previous one (Ctrl+C in its window) before you start another.

```bash
source ~/agents-on-rails/.venv/bin/activate   # from any folder
cd ~/agents-on-rails/chapters/ch06
adk web                   # open http://127.0.0.1:8000 and choose wendlow_support; Ctrl+C stops it
adk run wendlow_support   # or talk to the bot in the terminal; type exit to finish
python -m pytest -q       # this chapter's tests: no API key, no network
```

To experiment, copy a chapter folder into `my-work` first (`cp -r chapters/ch06 my-work/ch06`), so the book's version stays as it was and `git pull` never conflicts with your changes.

Start `adk web` and `adk run` from the chapter folder itself (the folder that contains `wendlow_support`), not from inside `wendlow_support`.

## What is where

| Folder | Contents | Chapters |
| --- | --- | --- |
| `chapters/chNN/` | The code at the end of each chapter | 2–6 |
| `wendlow_support/` | The support bot: workflow, routing, specialist agents, tools, callbacks | 2–6 |
| `services/` | Wendlow Home's pretend systems: orders, FAQ, refund policy, tickets, payments | 3–6 |
| `tests/unit/` | Tests with scripted models: no API key, no network | 2–6 |
| `exercises/chNN/` | Exercise solutions | 2–6 |
| `my-work/` | Your own work, ignored by Git | all |

## Tests

From the repository's root folder, for the latest code:

```bash
pytest
```

Unit tests never call a model and need no key. The last line says how many passed, followed by `1 warning`: a `DeprecationWarning` that begins *Legacy A2A tracing is deprecated*, from the A2A library that ADK installs, not from the book's code. You can ignore it.

## For maintainers: how the chapter folders are made

The chapter folders are generated; never edit them by hand. Change the code on `main`, record each chapter's commit in `chapter-tags.txt` (`sh tag_chapters.sh` moves the Git tags to match), then run:

```bash
python make_chapter_folders.py          # rewrite chapters/
python make_chapter_folders.py --check  # what CI runs: fails if a folder is out of date
```

## License

MIT. See `LICENSE`. The book's text is not covered by this license.
