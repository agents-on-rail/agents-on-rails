"""Chapter 11 exercise: give the partial-returns skill a reference file, loaded only when needed."""

import pytest
from google.adk.skills import Frontmatter, Resources, Skill
from google.adk.tools.skill_toolset import SkillToolset

WORDING = """When a customer is unhappy about the restocking fee, explain that it covers
inspecting, repacking and relisting the item, and that there is no fee for damaged items."""

skill = Skill(
    frontmatter=Frontmatter(
        name="partial-returns",
        description="How to handle a customer returning part of an order.",
    ),
    instructions="Follow the steps. If the customer objects to the fee, read references/fee.md.",
    resources=Resources(references={"fee.md": WORDING}),
)


def test_reference_is_not_in_the_instructions():
    # Progressive disclosure: the wording costs nothing until the model asks for it.
    assert "repacking" not in skill.instructions
    assert skill.resources.references["fee.md"] == WORDING


@pytest.mark.asyncio
async def test_toolset_can_load_resources():
    names = {t.name for t in await SkillToolset(skills=[skill]).get_tools(None)}
    assert "load_skill_resource" in names
