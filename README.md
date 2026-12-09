# Agents on Rails: companion code

The runnable code for *Agents on Rails: Building Reliable AI Agents with Google ADK* by Rakesh Singh.

The book builds one project, the customer-support bot of **Wendlow Home**, a fictional online retailer, chapter by chapter. Wendlow Home, its staff and its customers are invented.

## Using this repository with the book

- Each chapter's finished code is tagged: `ch02`, `ch03` and so on. To see the code as it stands at the end of Chapter 5, run `git checkout ch05`.
- Exercise solutions are in `exercises/chNN/`, each with tests.
- The book was tested with the ADK version pinned in `requirements.txt`. Newer versions are noted in `CHANGELOG.md`; errors in the book are listed in `ERRATA.md`.

## What is where

| Folder | Contents | Chapters |
| --- | --- | --- |
| `wendlow_support/` | The support bot: agents, tools, callbacks, nodes, workflow, App, client | 2–20 |
| `services/` | Wendlow Home's pretend systems: orders, customers, FAQ, payments, tickets | 3 onwards |
| `wendlow_platform/` | The platform: guardrails, `build_app`, register, lifecycle, operations | 16–20 |
| `wendlow_stock/` | The warehouse team's stock agent, offered over A2A | 18 |
| `evals/` | The evaluation set, criteria and a custom metric | 15 |
| `tests/unit/` | Tests with scripted models: no API key, no network | all |
| `exercises/chNN/` | Exercise solutions with tests | 2–20 |
| `deploy/` | Cloud Run deployment script and notes | 17 |
| `docs/runbooks/` | The support bot's runbook | 20 |

## Set up

Requirements: Python 3.11 or later, and either a Gemini API key or a Google Cloud project with no key at all
(the book's Appendix B, sections B.2 and B.6, shows both; `.env.example` has the settings for each).

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example wendlow_support/.env   # then choose option 1 (key) or 2 (no key) in it
```

Never commit `.env`: it holds your key, and `.gitignore` already excludes it.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

Unit tests never call a model and need no key. To evaluate the bot against a real model (Chapter 15):

```bash
adk eval wendlow_support evals/support.evalset.json \
    --config_file_path evals/test_config.json --print_detailed_results
```

## Run it

```bash
adk web                                  # the development UI, from the repository folder
python -m wendlow_support.client olivia  # the bot from your own code (Chapter 13)
```

Customers in the demo data: `olivia`, `ethan`, `sofia`, `ananya`.

## Licence

MIT. See `LICENSE`. The book's text is not covered by this licence.
