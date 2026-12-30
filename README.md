# Agents on Rails: companion code

The runnable code for *Agents on Rails: Building Reliable AI Agents with Google ADK* by Rakesh Singh.

The book builds one project, the customer-support bot of **Wendlow Home**, a fictional online retailer, chapter by chapter. Wendlow Home, its staff and its customers are invented.

## Using this repository with the book

The book was tested with the ADK version pinned in `requirements.txt`. All of the bot's code runs on Gemini models. The book also mentions models from other companies (Chapter 12); those weren't tested against the companies' own services. Newer versions are noted in `CHANGELOG.md`; errors in the book are listed in `ERRATA.md`.

## Set up once

The book's Chapter 2 (Section 2.4) walks you through this. Requirements: Python 3.11 or later, and either a Gemini API key or a Google Cloud project with no key at all (the book's Appendix B, Sections B.2 and B.6, shows both). On Windows, work in WSL (the Windows Subsystem for Linux).

```bash
cd ~
git clone https://github.com/agents-on-rail/agents-on-rails
cd agents-on-rails
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

If Ubuntu says that `ensurepip` is not available, run `sudo apt install python3-venv` and create the environment again.

Your key goes in `~/agents-on-rails/.env`: Section 2.5 moves it there from the agent that `adk create` makes. One `.env` in the repository's root folder serves everything in the repository, `my-work` included: ADK looks for `.env` in the agent's folder and then in each folder above it. If you aren't following the book, run `cp .env.example .env` and put your key in it. `.env.example` also shows the option with no key (Appendix B, Section B.6). Never commit `.env`: it holds your key, and `.gitignore` already excludes it.

`my-work/` is your own folder: Git ignores everything you put in it.

## Run a chapter's code

Only one ADK Web can run at a time: stop the previous one (Ctrl+C in its window) before you start another.

```bash
source ~/agents-on-rails/.venv/bin/activate   # from any folder
cd ~/agents-on-rails/chapters/ch20
adk web                   # needs your key; open http://127.0.0.1:8000 and choose wendlow_support; Ctrl+C stops it
adk run wendlow_support   # needs your key; or talk to the bot in the terminal; type exit to finish
python -m pytest -q       # this chapter's tests: no API key, no network
```

To experiment, copy a chapter folder into `my-work` first (`cp -r chapters/ch20 my-work/ch20`), so the book's version stays as it was and `git pull` never conflicts with your changes.

Start `adk web` and `adk run` from the chapter folder itself (the folder that contains `wendlow_support`), not from inside `wendlow_support`.

## What is where

| Folder | Contents | Chapters |
| --- | --- | --- |
| `chapters/chNN/` | The code at the end of each chapter | 2–20 |
| `wendlow_support/` | The support bot: workflow, routing, specialist agents, tools, callbacks, state, memory, artifacts, calculations, planning, skills, models, the runner, supervisor approval, guardrails, services by URI; built through the platform; the return window in code | 2–20 |
| `wendlow_platform/` | The platform every App is built through: `build_app()`, the approved models, the policy plugin, the agent register, the lifecycle and publish check, incident tools | 18–20 |
| `wendlow_stock/` | The warehouse team's stock agent, offered to other agents over A2A | 18 |
| `wendlow_sales/` | The sales team's agent, which asks the stock agent over A2A | 18 |
| `services/` | Wendlow Home's pretend systems: orders, FAQ, refund policy, tickets, payments, customer accounts | 3–7 |
| `evals/` | The evaluation set, a simulated customer, Harshit's attacks, criteria and two custom metrics | 15, 16, 20 |
| `docs/runbooks/` | The support bot's runbook, for whoever is on call | 20 |
| `deploy/` | Deploying the bot to Cloud Run: the script, and every step from a fresh window to clean-up; and `affected.py`, which finds the replies an incident affected | 17, 20 |
| `tests/unit/` | Tests with scripted models: no API key, no network | 2–20 |
| `exercises/chNN/` | Exercise solutions | 2–20 |
| `samples/` | Photos to upload when the bot asks for one: Olivia's cracked jug and Sofía's sofa | 9, 14 |
| `my-work/` | Your own work, ignored by Git | all |

## Tests

From the repository's root folder, for the latest code:

```bash
pytest
```

Unit tests never call a model and need no key. The last line says how many passed, followed by a count of warnings. They come from libraries that ADK installs, not from the book's code: a `DeprecationWarning` that begins *Legacy A2A tracing is deprecated*, and from Chapter 7, on some versions of Python 3.12, a few that begin *Binding 1 ('?1') is a named parameter*, about the SQL in ADK's own session service. From Chapter 9, there's also a `UserWarning` that says *feature DYNAMIC_INSTRUCTION_ROUTING is enabled*, and from Chapter 12, one for *FALLBACK_MODEL*, because ADK marks those features as experimental. You can ignore them.

To evaluate the bot against a real model (Chapter 15), from `chapters/ch15` or a later chapter folder. It calls Gemini, so it needs your key:

```bash
PYTHONPATH=. adk eval wendlow_support evals/support.evalset.json \
    --config_file_path evals/test_config.json --print_detailed_results
```

From Chapter 16, `evals/attacks.evalset.json` holds Harshit's attacks. Run it the same way, with its own config, `evals/attacks_config.json`.

`PYTHONPATH=.` is needed: unlike `adk web` and `adk run`, `adk eval` does not add the folder you start it from to Python's search path, so without it the agent cannot import `services`.

## For maintainers: how the chapter folders are made

The chapter folders are generated; never edit them by hand. Change the code on `main`, record each chapter's commit in `chapter-tags.txt` (`sh tag_chapters.sh` moves the Git tags to match), then run:

```bash
python make_chapter_folders.py          # rewrite chapters/
python make_chapter_folders.py --check  # what CI runs: fails if a folder is out of date
```

## License

MIT. See `LICENSE`. The book's text is not covered by this license.
