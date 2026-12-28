# Chapter 18: From demo to platform

The support bot's code exactly as it stands at the end of Chapter 18. It is a copy of the commit tagged `ch18`, so it matches the book's listings for this chapter. Don't edit it here: to experiment, copy it into `my-work` first (`cp -r ~/agents-on-rails/chapters/ch18 ~/agents-on-rails/my-work/ch18`).

## Set up once

Chapter 2 of the book (Sections 2.4 and 2.5) does this with you. From the repository's
root folder (`~/agents-on-rails`), not from this folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

Your key goes in `~/agents-on-rails/.env`: Section 2.5 moves it there from the agent
`adk create` makes. One `.env` at the root serves every chapter folder and everything in
`my-work`: ADK looks for `.env` in the agent's folder and then in each folder above it.
`.env.example` shows what goes in it, including the option with no key (Appendix B).

## Use this chapter's code

First stop any ADK Web that is still running from another folder (Ctrl+C in its
window): only one can run at a time. Then, from any folder:

```bash
source ~/agents-on-rails/.venv/bin/activate
cd ~/agents-on-rails/chapters/ch18
adk web                       # then open http://127.0.0.1:8000 and choose wendlow_support
```

ADK Web's list also shows an `exercises` folder, with the exercise solutions: ignore it
unless you're trying one. Stop ADK Web with Ctrl+C. To talk to the bot in the terminal instead, run
`adk run wendlow_support` from this same folder.

Run this chapter's tests (no API key needed):

```bash
python -m pytest -q
```

The last line says how many tests passed, followed by a count of warnings. They come from
libraries that ADK installs, not from the book's code: a `DeprecationWarning` that begins
*Legacy A2A tracing is deprecated*, and from Chapter 7, on some versions of Python 3.12, a few that
begin *Binding 1 ('?1') is a named parameter*, about the SQL in ADK's own session service. From
Chapter 9, there's also a `UserWarning` that says *feature DYNAMIC_INSTRUCTION_ROUTING is enabled*,
and from Chapter 12, one for *FALLBACK_MODEL*, because ADK marks those features as experimental.
You can ignore them.

## What changed since `ch17`

- `deploy/README.md`
- `deploy/cloud_run.sh`
- `wendlow_platform/__init__.py`
- `wendlow_platform/factory.py`
- `wendlow_platform/guardrails.py`
- `wendlow_platform/models.py`
- `wendlow_platform/registry.py`
- `wendlow_sales/__init__.py`
- `wendlow_sales/agent.py`
- `wendlow_stock/__init__.py`
- `wendlow_stock/a2a_server.py`
- `wendlow_stock/agent.py`
- `wendlow_support/agent.py`
- `wendlow_support/guardrails.py`
- `wendlow_support/models.py`

To see every change line by line, tests, exercises and new files included, from the `chapters` folder: `diff -ruN -x __pycache__ -x .adk -x README.md ch17 ch18`
