# Changelog

## Unreleased

- Pinned `google-adk==2.16.0` (released 3 December 2026), the version the book is tested on.
- Chapter 2: Wendlow Home's first agent (`wendlow_support`), its fixed numbers (`wendlow_support/policy.py`), tests with a scripted model, and the exercise solution (`exercises/ch02`).
- Chapter folders (`chapters/`), generated from the commits in `chapter-tags.txt` by `make_chapter_folders.py`.
- Chapter 3: function tools (`wendlow_support/tools.py`), Wendlow Home's pretend systems (`services/`), a web-research agent (`wendlow_support/research.py`), their tests, and the exercise solution (`exercises/ch03`).
- Chapter 4: the first workflow (`wendlow_support/agent.py`), its function nodes (`wendlow_support/nodes.py`), the support agent moved to `wendlow_support/agents.py`, a ticket service (`services/tickets.py`), workflow tests, and the exercise solution (`exercises/ch04`). `pytest` now also runs the exercise solutions' tests.
- Chapter 5: a classifier and three specialist agents (`wendlow_support/agents.py`), routing in the workflow (`wendlow_support/agent.py`, `nodes.py`), fan-out and dynamic-workflow examples (`wendlow_support/patterns.py`), routing tests, and the exercise solution (`exercises/ch05`).
- Chapter 6: an `issue_refund` tool and a pretend payments service (`services/payments.py`), callbacks that block refunds above the limit, mask card numbers and count model calls (`wendlow_support/callbacks.py`), their tests, and the exercise solution (`exercises/ch06`).
