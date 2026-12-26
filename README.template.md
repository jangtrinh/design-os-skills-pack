# design-os-skills

{{COUNT}} agent skills from the DESIGN:OS suite, in one folder you can copy into Claude Code, Codex or Cursor. Free to use. Source-available under [PolyForm Shield 1.0.0](LICENSE).

Each skill is a folder with a `SKILL.md` in the [Agent Skills](https://agentskills.io) format (`name` matches the folder, plus a `description`). The skills are copied from their source repos. `skills.json` records the repo, path and commit of each one, and the Markdown files that were [changed on the way](#what-a-skill-needs).

## Install

In Claude Code you can also add it as a plugin marketplace:

```text
/plugin marketplace add jangtrinh/design-os-skills-pack
/plugin install design-os-skills@design-os-skills
```
The plugin adds all {{COUNT}} skills. It has no version number, so an update brings the latest commit of this repo:

```bash
claude plugin marketplace update design-os-skills
claude plugin update design-os-skills@design-os-skills
```
To choose a group or a single skill, use a clone. This works for any agent:

```bash
git clone https://github.com/jangtrinh/design-os-skills-pack.git
cd design-os-skills-pack
./install.sh --claude            # Claude Code  → ~/.claude/skills
./install.sh --codex             # Codex        → ~/.agents/skills
./install.sh --cursor            # Cursor       → ~/.cursor/skills
./install.sh --claude --group all            # also the Vietnamese-language skills
./install.sh --codex --skill design-os-figma-agent --dry-run
```
`--project` installs into the current repo (`./.claude/skills`, `./.agents/skills`, `./.cursor/skills`) instead of your home folder. `--dry-run` prints the plan and writes nothing. The script never runs anything inside a skill. It needs `python3` to read the group lists; `--skill NAME` works without it.

If a skill is already installed, the script compares it with this pack:

- An identical copy is left alone.
- A copy that differs, because you edited it or it is an older version, is also left alone, and the script says so.
- With `--force`, a copy that differs is replaced. The old one is moved to a `skills.backup-<date>` folder next to the skills folder. If your skill is a link to another folder, only the link is moved.

To update, run `git pull` and then the same command with `--force`. To remove a skill, delete its folder from the skills folder.

If you set `CLAUDE_CONFIG_DIR`, Claude Code reads skills from there. `--claude` still writes to `~/.claude/skills` and prints the `--dir` command to use instead.

Folders checked against the docs of each tool: [Cursor](https://cursor.com/docs/skills), [Codex](https://developers.openai.com/codex/skills), [Claude Code](https://code.claude.com/docs/en/skills).

## What a skill needs

Skills that drive a command-line tool need that tool installed first. For example `design-os-figma-agent` calls the `figma-agent` CLI from [design-os-figma-plugin](https://github.com/jangtrinh/design-os-figma-plugin), which also needs its plugin imported into Figma Desktop.

These skills name files by their path in the source repo, such as its `knowledge/`, `docs/` or `scripts/` folder:

{{EDITED}}.

Not all of those files are copied here. In this pack, links to them open the source repo on GitHub, at the commit the skill was copied from, and a note at the end of `SKILL.md` says where the other files are. To run one that is not copied, clone the repo in the Source column and run the agent there.

The scripts in this pack make no network requests. A skill can tell the agent to run a tool that does, such as `npx`, which downloads a package.

## Core skills ({{CORE_COUNT}})

| Skill | What it does | Source |
| --- | --- | --- |
{{CORE_ROWS}}

## Vietnamese-language skills ({{VI_COUNT}})

Install with `--group vietnamese` or `--group all`.

| Skill | What it does | Source |
| --- | --- | --- |
{{VI_ROWS}}

## Keep it current

`scripts/build.py --src-root <folder with the source checkouts>` rebuilds `skills/`, `skills.json`, this index and the counts in `llms.txt` from `pack.json`. It copies the commit each checkout is on, not uncommitted edits. Only the Markdown files listed under `edited_by_build` in `skills.json` differ from the source. If a checkout is missing, a path matches no skill, or a skill's `name` or description is wrong, it names the problem and changes nothing. It warns when a description is over 1,024 characters, and when a link is already dead in the source.

After editing `README.template.md`, run `scripts/build.py --reindex`, which needs no checkouts. Before a commit, run:

```bash
python3 scripts/build.py --check     # skills/, skills.json, README.md and llms.txt agree
python3 -m unittest discover tests   # install.sh and build.py, in temporary folders
```

The same two commands run on Ubuntu for every pull request. Test results are in [evidence.md](evidence.md).

## Licence

[PolyForm Shield 1.0.0](LICENSE) © 2026 Jang Trinh. Free to use and modify, including for paid client work. You may not resell it or build a competing product from it. Some skills carry their own `ATTRIBUTION.md`.
