# Changelog

## After the review edition

- Chapters 11 to 20: the refund agent's planner now sets `thinking_level="high"` instead of
  `thinking_budget=1024`. With a token budget, `gemini-3.8-flash` returned no thought
  summaries in ADK Web; with a thinking level it does.
- `my-work/`: the reader's own folder, ignored by Git (book section 2.4).
- `.env.example` offers two options: a Gemini API key, or Agent Platform with no key using
  Application Default Credentials and service-account impersonation (Appendix B.6).
  `README.md` and `deploy/README.md` explain the keyless option. No code changed.

## Review edition (December 2026)

Code for every chapter of the review edition, tagged `ch02` to `ch20`, tested with `google-adk==2.16.0` (Python 3.11 or later).

- Chapters 2–9: the support bot as a workflow with routing, callbacks, state, memory and artifacts.
- Chapter 10: exact partial-return quotes; a calculator agent with code execution, used as a tool.
- Chapter 11: `refund_partial_return`; the refund guard works out partial amounts; a planner; the partial-returns skill.
- Chapter 12: `models.py` with pinned versions, retries and a fallback model for the general agent.
- Chapter 13: `client.py` runs the bot from code; compaction and resumability on the App.
- Chapter 14: supervisor approval with `RequestInput`; an approval queue in the client.
- Chapter 15: evaluation set, criteria and a custom metric; offline evaluator and simulation tests.
- Chapter 16: the policy plugin (emergency stop, default-deny tools, untrusted tool results, no promises); optional Model Armor.
- Chapter 17: services chosen by URI; Cloud Run deployment script.
- Chapter 18: `wendlow_platform` (`build_app`, the agent register); the stock agent over A2A.
- Chapter 19: lifecycle stages, the publish check and status changes.
- Chapter 20: the return window enforced in code; tools to find affected sessions and rewind them; the runbook.

Not yet run against a live model or a Google Cloud project: see the book's review notes.
