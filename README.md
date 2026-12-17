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
cp .env.example .env      # then choose option 1 (key) or 2 (no key) in it
```

One `.env` in the repository's root folder serves everything in the repository, `my-work` included: ADK looks for `.env` in the agent's folder and then in each folder above it. Never commit `.env`: it holds your key, and `.gitignore` already excludes it.

`my-work/` is your own folder: Git ignores everything you put in it.

## Licence

MIT. See `LICENSE`. The book's text is not covered by this licence.
