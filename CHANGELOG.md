# Changelog

## Unreleased

- Pinned `google-adk==2.16.0` (released 3 December 2026), the version the book is tested on.
- Chapter 2: Wendlow Home's first agent (`wendlow_support`), its fixed numbers (`wendlow_support/policy.py`), tests with a scripted model, and the exercise solution (`exercises/ch02`).
- Chapter folders (`chapters/`), generated from the commits in `chapter-tags.txt` by `make_chapter_folders.py`.
- Chapter 3: function tools (`wendlow_support/tools.py`), Wendlow Home's pretend systems (`services/`), a web-research agent (`wendlow_support/research.py`), their tests, and the exercise solution (`exercises/ch03`).
- Chapter 4: the first workflow (`wendlow_support/agent.py`), its function nodes (`wendlow_support/nodes.py`), the support agent moved to `wendlow_support/agents.py`, a ticket service (`services/tickets.py`), workflow tests, and the exercise solution (`exercises/ch04`). `pytest` now also runs the exercise solutions' tests.
- Chapter 5: a classifier and three specialist agents (`wendlow_support/agents.py`), routing in the workflow (`wendlow_support/agent.py`, `nodes.py`), fan-out and dynamic-workflow examples (`wendlow_support/patterns.py`), routing tests, and the exercise solution (`exercises/ch05`).
- Chapter 6: an `issue_refund` tool and a pretend payments service (`services/payments.py`), callbacks that block refunds above the limit, mask card numbers and count model calls (`wendlow_support/callbacks.py`), their tests, and the exercise solution (`exercises/ch06`).
- Chapter 7: customer accounts (`services/customers.py`), `user:` state for the customer's name, region and open tickets (`wendlow_support/nodes.py`), `lookup_order` that only shows the signed-in customer's orders (`wendlow_support/tools.py`), state tests, and the exercise solution (`exercises/ch07`).
- The READMEs' note on test warnings now covers the `aiosqlite` warnings that appear from Chapter 7 on Python 3.12.
- Chapter 8: every conversation filed in memory by `log_ticket`, `preload_memory` for the technical agent and `load_memory` for the general agent (`wendlow_support/nodes.py`, `agents.py`), memory tests, and the exercise solution (`exercises/ch08`), with a test that general conversations aren't filed.
- Chapter 9: a copy of every ticket saved as an artifact (`wendlow_support/nodes.py`), an `App` with `SaveFilesAsArtifactsPlugin` (`agent.py`), `issue_refund` that needs a photo for damage (`tools.py`), artifact tests, the exercise solution (`exercises/ch09`), and `samples/cracked-jug.jpg` to upload.
- Chapter 10: `quote_partial_return`, an exact partial-return quote (`wendlow_support/tools.py`), a `calculator` agent with a code executor, offered to the refund agent with `AgentTool` (`agents.py`), quote tests, and the exercise solution (`exercises/ch10`).
- Chapter 11: a planner on the refund agent, `refund_partial_return` (`wendlow_support/tools.py`), a refund-limit guard that works out partial amounts (`callbacks.py`), the partial-returns skill (`skills/partial-returns`), planning tests, and the exercise solution (`exercises/ch11`).
- Chapter 12: a model per agent, pinned in `wendlow_support/models.py` (`gemini-3.6-flash`, and `gemini-3.5-flash-lite` for the classifier), with retries and a fallback for the general agent; model tests; and the exercise solution (`exercises/ch12`). `gemini-3.5-flash`, which Google deprecated on 8 October 2026 and now routes to `gemini-3.6-flash`, isn't used.
- Chapter 13: `wendlow_support/client.py`, which runs the bot from code with a `Runner` and shows customers only the specialists' replies; compaction and resumability on the App (`agent.py`); runner tests; and the exercise solution (`exercises/ch13`).
