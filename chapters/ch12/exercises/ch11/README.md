# Chapter 11 exercise

A sample solution: `test_skill_resource.py` builds a small partial-returns skill in memory, with Wendlow Home's explanation of the restocking fee as a reference file, `fee.md`. Its instructions only say to read `references/fee.md` if the customer objects to the fee.

- `test_reference_is_not_in_the_instructions` checks that the fee wording isn't in the instructions, only in the reference. That's progressive disclosure: it costs nothing until the agent asks for it.
- `test_toolset_can_load_resources` checks that `SkillToolset` offers the agent `load_skill_resource`, the tool it uses to read the file.

The sample builds its own skill in memory, so the bot's skill folder stays as the book shows it. To do the exercise in your copy of the bot (in `my-work`):

1. Create `wendlow_support/skills/partial-returns/references/fee.md` with the explanation, for example:

   ```text
   The restocking fee covers inspecting, repacking and relisting the item.
   There is no fee for damaged items.
   ```

2. Add a line at the end of `wendlow_support/skills/partial-returns/SKILL.md`:

   ```text
   If the customer objects to the restocking fee, read `references/fee.md` and explain it.
   ```

`load_skill_from_dir` then lists `fee.md` among the skill's references, and the wording stays out of its instructions.

Run the tests from the chapter folder (`~/agents-on-rails/chapters/ch11`), with no API key needed:

```bash
python -m pytest -q exercises/ch11
```
