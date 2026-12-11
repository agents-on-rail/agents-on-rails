# Chapter 2: Hello, Olivia: your first agent

The support bot's code exactly as it stands at the end of Chapter 2. It is a copy of the commit tagged `ch02`, so it matches the book's listings for this chapter. Don't edit it here; copy it if you want to experiment.

In Chapter 2 you build this agent yourself, in your own work folder. Use this folder to compare your files with the book's.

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
cd chapters/ch02             # from the repository's root folder
source ../../.venv/bin/activate   # if (.venv) is not already in your prompt
adk web                       # then open http://127.0.0.1:8000 and choose wendlow_support
```

Stop ADK Web with Ctrl+C. To talk to the bot in the terminal instead, run
`adk run wendlow_support` from this same folder.

Run this chapter's tests (no API key needed):

```bash
python -m pytest -q
```
