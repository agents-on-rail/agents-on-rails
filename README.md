# Agents on Rails: companion code

The runnable code for *Agents on Rails: Building Reliable AI Agents with Google ADK* by Rakesh Singh.

The book builds one project, the customer-support bot of **Wendlow Home**, a fictional online retailer, chapter by chapter. Wendlow Home, its staff and its customers are invented.

## Using this repository with the book

- Each chapter's finished code is tagged: `ch02`, `ch03` and so on. To see the code as it stands at the end of Chapter 5, run `git checkout ch05`.
- Exercise solutions are tagged `ch05-exercise` and so on.
- The book was tested with the ADK version pinned in `requirements.txt`. Newer versions are noted in `CHANGELOG.md`; errors in the book are listed in `ERRATA.md`.

## Set up

Requirements: Python 3.11 or later, and a Gemini API key (the book's Appendix B shows how to get one).

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example wendlow_support/.env   # then put your own key in it
```

Never commit `.env`: it holds your key, and `.gitignore` already excludes it.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

Unit tests never call a model and need no key.

## Licence

MIT. See `LICENSE`. The book's text is not covered by this licence.
