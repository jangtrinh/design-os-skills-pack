# Evidence

Run on 2026-12-26 (Asia/Saigon) on macOS 26 with bash 3.2, from a local checkout.

## Index and tests

```
$ python3 scripts/build.py --check
WARN vietnamese-education-copy: description is 1808 chars (spec limit 1024)
WARN vietnamese-finance-copy: description is 1243 chars (spec limit 1024)
WARN vietnamese-healthcare-copy: description is 1219 chars (spec limit 1024)
WARN vietnamese-legal-contracts: description is 1487 chars (spec limit 1024)
ok: 32 skills, 4 warnings

$ python3 -m unittest discover tests
Ran 48 tests
OK
```

Four Vietnamese skills have descriptions over the 1,024-character limit in the Agent Skills spec. They are copied from `jangtrinh/design-os-vietnamese`; shortening them is an upstream change. Some agents may truncate or reject them.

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
backup design-os -> ~/.claude/skills.backup-20261226-142154.RPfGwJ/design-os
copied design-os
done: 1 skill(s) installed to ~/.claude/skills
      old copies are in ~/.claude/skills.backup-20261226-142154.RPfGwJ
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

The installed copy holds 32 skill folders.

## Not tested

- Linux, and bash 4 or newer.
- Starting an installed skill inside Claude Code, Codex or Cursor.
- Skills that call an external CLI (figma-agent, Blender, code2flow) were copied, not run.
