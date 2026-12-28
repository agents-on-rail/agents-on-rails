"""Chapter 11 exercise: give the partial-returns skill a reference file, loaded only when needed."""

import shutil
from pathlib import Path

import pytest
from google.adk.skills import load_skill_from_dir
from google.adk.tools.skill_toolset import SkillToolset

import wendlow_support

BOOKS_SKILL = Path(wendlow_support.__file__).parent / "skills" / "partial-returns"
WORDING = """The restocking fee covers inspecting, repacking and relisting the item.
There is no fee for damaged items.
"""
POINTER = """
If the customer objects to the restocking fee, read `references/fee.md` and explain it.
"""


@pytest.fixture
def skill(tmp_path):
    """The book's skill with the exercise done, in a copy: the book's own stays as it is."""
    folder = tmp_path / "partial-returns"  # the folder's name has to match the skill's name
    shutil.copytree(BOOKS_SKILL, folder)
    (folder / "references").mkdir(exist_ok=True)  # there already, if you did the exercise here
    (folder / "references" / "fee.md").write_text(WORDING, encoding="utf-8")
    with (folder / "SKILL.md").open("a", encoding="utf-8") as file:
        file.write(POINTER)
    return load_skill_from_dir(folder)


def test_reference_is_not_in_the_instructions(skill):
    # Progressive disclosure: the wording isn't read until the model asks for it.
    assert "repacking" in skill.resources.references["fee.md"]
    assert "repacking" not in skill.instructions
    assert "references/fee.md" in skill.instructions


@pytest.mark.asyncio
async def test_toolset_can_load_resources(skill):
    names = {t.name for t in await SkillToolset(skills=[skill]).get_tools(None)}
    assert "load_skill_resource" in names
