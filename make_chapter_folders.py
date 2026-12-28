"""Make chapters/ch01 ... chapters/ch21: the bot's code as it stands at the end of each chapter.

Each folder is a copy of the commit listed for that chapter in chapter-tags.txt, so a reader
can open, run and test one chapter's code without using Git:

    cd chapters/ch05
    adk web

Usage, from the repository root:
    python make_chapter_folders.py          # write (or rewrite) every chapter folder
    python make_chapter_folders.py --check  # fail if a folder differs from its commit

Never edit a chapter folder by hand. Change the code on main, move the chapter's tag in
chapter-tags.txt, and run this script again.
"""

from __future__ import annotations

import filecmp
import io
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "chapters"

TITLES = {
    1: "On the rails: why agents need structure",
    2: "Hello, Olivia: your first agent",
    3: "Giving agents hands: tools",
    4: "Maps, not prompts: workflows",
    5: "Forks in the track: routing",
    6: "Checkpoints: callbacks",
    7: "The notepad: sessions, events and state",
    8: "The archive: memory",
    9: "The locker: artifacts",
    10: "Calculators and colleagues",
    11: "Thinking before acting: planning",
    12: "Choosing the engine: models",
    13: "The engine room: Runner and events",
    14: "Calling the manager: humans in the loop",
    15: "Proving it works: testing and evaluating",
    16: "Guardrails and safety",
    17: "Shipping it",
    18: "From demo to platform",
    19: "The agent lifecycle and governance",
    20: "Operating agents",
    21: "The road ahead",
}

# Repository files that describe the whole repository, not one chapter's code.
SKIP = {
    ".github",
    ".gitignore",
    "CHANGELOG.md",
    "ERRATA.md",
    "LICENSE",
    "LINKS.md",
    "README.md",
    "chapter-tags.txt",
    "chapters",
    "my-work",
    "samples",
    "make_chapter_folders.py",
    "tag_chapters.sh",
}

# Folders whose changes are worth listing in a chapter's README.
CODE = (
    "wendlow_support",
    "services",
    "wendlow_platform",
    "wendlow_stock",
    "wendlow_sales",
    "evals",
    "deploy",
    "docs",
)


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True).stdout


def chapter_commits() -> dict[int, str]:
    commits = {}
    for line in (ROOT / "chapter-tags.txt").read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        tag, commit = line.split()
        commits[int(tag[2:])] = commit
    return commits


def readme(n: int, commit: str | None, previous: str | None) -> str:
    tag = f"ch{n:02d}"
    head = f"# Chapter {n}: {TITLES[n]}\n\n"
    if commit is None:
        return head + (
            f"Chapter {n} has no code of its own. "
            + (
                "Chapter 2 is where you start building."
                if n == 1
                else "The finished bot is in `chapters/ch20`."
            )
            + "\n"
        )
    text = head + (
        f"The support bot's code exactly as it stands at the end of Chapter {n}. "
        f"It is a copy of the commit tagged `{tag}`, so it matches the book's listings for "
        "this chapter. Don't edit it here: to experiment, copy it into `my-work` first "
        f"(`cp -r ~/agents-on-rails/chapters/{tag} ~/agents-on-rails/my-work/{tag}`).\n\n"
    )
    if n == 2:
        text += (
            "In Chapter 2 you build this agent yourself, in `my-work/wendlow_support`. Use this "
            "folder to compare your files with the book's.\n\n"
        )
    text += f"""## Set up once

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
cd ~/agents-on-rails/chapters/{tag}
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
"""
    if previous:
        changed = git("diff", "--name-only", previous, commit, "--", *CODE).decode().split()
        if changed:
            prev = f"ch{max(k for k, v in chapter_commits().items() if v == previous):02d}"
            text += f"\n## What changed since `{prev}`\n\n"
            text += "\n".join(f"- `{p}`" for p in changed) + "\n"
            text += (
                "\nTo see every change line by line, tests, exercises and new files included, "
                "from the `chapters` "
                f"folder: `diff -ruN -x __pycache__ -x .adk -x README.md {prev} {tag}`\n"
            )
    return text


def write(dest: Path) -> None:
    commits = chapter_commits()
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    env_example = (ROOT / ".env.example").read_bytes()
    previous = None
    # Folders up to the last chapter that has a tag; Chapter 21 once Chapter 20 has one.
    last = max(commits, default=1)
    for n in TITLES:
        if n > last and not (n == 21 and last == 20):
            continue
        folder = dest / f"ch{n:02d}"
        folder.mkdir()
        commit = commits.get(n)
        if commit:
            archive = git("archive", "--format=tar", commit)
            with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
                members = [m for m in tar.getmembers() if m.name.split("/")[0] not in SKIP]
                tar.extractall(folder, members=members, filter="data")
            # Settings are the same for every chapter: use the current example.
            (folder / ".env.example").write_bytes(env_example)
        (folder / "README.md").write_text(readme(n, commit, previous))
        previous = commit or previous


def same(a: Path, b: Path) -> bool:
    cmp = filecmp.dircmp(a, b, ignore=filecmp.DEFAULT_IGNORES + [".pytest_cache", ".adk", ".env"])
    if cmp.left_only or cmp.right_only or cmp.diff_files or cmp.funny_files:
        print(f"differs: {a}: {cmp.left_only + cmp.right_only + cmp.diff_files}")
        return False
    return all(same(a / d, b / d) for d in cmp.common_dirs)


if __name__ == "__main__":
    if "--check" in sys.argv:
        with tempfile.TemporaryDirectory() as tmp:
            write(Path(tmp) / "chapters")
            ok = OUT.exists() and same(Path(tmp) / "chapters", OUT)
        print(
            "chapter folders match chapter-tags.txt"
            if ok
            else "run: python make_chapter_folders.py"
        )
        sys.exit(0 if ok else 1)
    write(OUT)
    print(f"wrote {len(list(OUT.iterdir()))} chapter folders in {OUT.relative_to(ROOT)}/")
