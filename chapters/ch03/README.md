# Chapter 3: Giving agents hands: tools

The support bot's code exactly as it stands at the end of Chapter 3. It is a copy of the commit tagged `ch03`, so it matches the book's listings for this chapter. Don't edit it here; copy it if you want to experiment.

## Set up once

From the repository's root folder (`agents-on-rails`), not from this folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env      # then put your Gemini API key in .env
```

One `.env` at the root serves every chapter folder: ADK looks for `.env` in the agent's
folder and then in each folder above it.

## Use this chapter's code

```bash
cd chapters/ch03             # from the repository's root folder
source ../../.venv/bin/activate   # if (.venv) is not already in your prompt
adk web                       # then open http://127.0.0.1:8000 and choose wendlow_support
```

Stop ADK Web with Ctrl+C. To talk to the bot in the terminal instead, run
`adk run wendlow_support` from this same folder.

Run this chapter's tests (no API key needed):

```bash
python -m pytest -q
```

## What changed since `ch02`

- `services/__init__.py`
- `services/faq.json`
- `services/faq.py`
- `services/orders.py`
- `services/policy.md`
- `wendlow_support/agent.py`
- `wendlow_support/research.py`
- `wendlow_support/tools.py`

To see every change line by line, from the `chapters` folder: `diff -ru ch02/wendlow_support ch03/wendlow_support`
