# Evidence

Run on 2026-12-26 (Asia/Saigon) on macOS 26 with bash 3.2, from a local checkout.

## Index and tests

```
$ python3 scripts/build.py --check
ok: 32 skills, 0 warnings

$ python3 -m unittest discover tests
Ran 64 tests
OK
```

The tests pass on Python 3.9 and 3.14. CI runs the same two commands on Ubuntu; it had no run yet when this page was written.

## Copies against their source

Every file in `skills/` was hashed and compared with the file at `source_commit` in its source repo:

- 443 files are identical.
- 30 Markdown files differ, all of them listed under `edited_by_build`. The differences are 37 links that now open GitHub and 23 closing notes in `SKILL.md`.

All 28 GitHub addresses in those links and all 57 files the notes point to on GitHub answered with status 200.

One link was already dead in its source and is copied as it is: `blender-agent-core/references/assembly-sequences.md` points to a `plan.md` that is not in `design-os-3d-blender`.

## install.sh (HOME set to a temp folder, long outputs cut to the last lines)

```
$ ./install.sh --codex --dry-run
would copy product-designer
dry run: 16 skill(s), nothing written
exit=0

$ ./install.sh --claude
copied product-designer
done: 16 skill(s) installed to ~/.claude/skills
exit=0

$ ./install.sh --claude
same   product-designer (already installed)
done: 0 skill(s) installed to ~/.claude/skills
      16 already installed and identical
exit=0

(edit ~/.claude/skills/design-os/SKILL.md)
$ ./install.sh --claude --skill design-os
target: ~/.claude/skills
skip   design-os (differs from this pack; --force replaces it and keeps a backup)
done: 0 skill(s) installed to ~/.claude/skills
      1 left alone because they differ from this pack
exit=0

$ ./install.sh --claude --skill design-os --force
target: ~/.claude/skills
backup design-os -> ~/.claude/skills.backup-20261226-213629.20g17i/design-os
copied design-os
done: 1 skill(s) installed to ~/.claude/skills
      old copies are in ~/.claude/skills.backup-20261226-213629.20g17i
exit=0

$ ./install.sh --codex --group all
copied vn-design-system-ux
done: 32 skill(s) installed to ~/.agents/skills
exit=0

$ ./install.sh --codex --skill nope
error: no such skill: nope
exit=2

SKILL.md files: .claude/skills 16, .agents/skills 32
```

## Claude Code plugin (Claude Code 2.1.358, empty config folder)

```
$ claude plugin marketplace add jangtrinh/design-os-skills-pack
✔ Successfully added marketplace: design-os-skills (declared in user settings)
$ claude plugin install design-os-skills@design-os-skills
✔ Successfully installed plugin: design-os-skills@design-os-skills (scope: user)
```

The installed copy holds 32 skill folders. An update was tried with Claude Code 2.1.354 and a local clone as the marketplace, starting from the last commit that had a version number:

```
$ claude plugin marketplace update design-os-skills
✔ Successfully updated marketplace: design-os-skills
$ claude plugin update design-os-skills@design-os-skills
✔ Plugin "design-os-skills" updated from 0.1.0 to 907cb6137ce0 for scope user. Restart to apply changes.
```

## Not tested

- Linux, and bash 4 or newer, before the first CI run.
- Starting an installed skill inside Claude Code, Codex or Cursor.
- Skills that call an external CLI (figma-agent, Blender, code2flow) were copied, not run.
