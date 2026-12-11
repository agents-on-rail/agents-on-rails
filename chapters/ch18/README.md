# Chapter 18: From demo to platform

The support bot's code exactly as it stands at the end of Chapter 18. It is a copy of the commit tagged `ch18`, so it matches the book's listings for this chapter. Don't edit it here: to experiment, copy it into `my-work` first (`cp -r ~/agents-on-rails/chapters/ch18 ~/agents-on-rails/my-work/ch18`).

## Set up once

Chapter 2 of the book (section 2.4) does this with you. From the repository's root
folder (`~/agents-on-rails`), not from this folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env      # then put your Gemini API key in .env
```

One `.env` at the root serves every chapter folder and everything in `my-work`: ADK
looks for `.env` in the agent's folder and then in each folder above it.

## Use this chapter's code

First stop any ADK Web that is still running from another folder (Ctrl+C in its
window): only one can run at a time. Then, from any folder:

```bash
source ~/agents-on-rails/.venv/bin/activate
cd ~/agents-on-rails/chapters/ch18
adk web                       # then open http://127.0.0.1:8000 and choose wendlow_support
```

Stop ADK Web with Ctrl+C. To talk to the bot in the terminal instead, run
`adk run wendlow_support` from this same folder.

Run this chapter's tests (no API key needed):

```bash
python -m pytest -q
```

## What changed since `ch17`

- `wendlow_platform/__init__.py`
- `wendlow_platform/factory.py`
- `wendlow_platform/guardrails.py`
- `wendlow_platform/registry.py`
- `wendlow_stock/__init__.py`
- `wendlow_stock/a2a_server.py`
- `wendlow_stock/agent.py`
- `wendlow_support/agent.py`
- `wendlow_support/guardrails.py`

To see every change line by line, from the `chapters` folder: `diff -ru ch17/wendlow_support ch18/wendlow_support`
