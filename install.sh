#!/usr/bin/env bash
# Install design-os-skills into an agent's skills folder. Copies folders only; never runs skill scripts.
set -euo pipefail
unset CDPATH   # otherwise cd can land in another folder and print its path
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
usage() { cat <<U
Usage: ./install.sh (--claude | --codex | --cursor | --agents | --dir PATH) [options]
  --claude        ~/.claude/skills   (Claude Code)
  --codex         ~/.agents/skills   (Codex user skills)
  --cursor        ~/.cursor/skills   (Cursor)
  --agents        ~/.agents/skills   (any agent that reads the shared folder)
  --dir PATH      any other folder
Options:
  --group NAME    core | vietnamese | all   (default: core)
  --skill NAME    install one skill (repeatable); overrides --group
  --project       use ./<agent folder> in the current directory instead of \$HOME
  --force         replace a skill that differs from this pack; the old copy is
                  moved to a backup folder next to the skills folder
  --dry-run       print what would be copied and exit
  --list          list skills and exit (all of them, or one --group)
U
}
die() { echo "error: $1" >&2; exit 2; }
need_value() { case "${2:-}" in ''|-*) die "$1 needs a value";; esac; }
set_target() { # PATH, 1 if PATH is relative to $HOME
  [ -z "$dest" ] || [ "$in_home $dest" = "$2 $1" ] || die "pick one target folder per run"
  dest="$1"; in_home="$2"
}
dest=""; group=""; skills=(); force=0; dry=0; project=0; list=0; in_home=0; claude=0
while [ $# -gt 0 ]; do
  case "$1" in
    --claude) set_target ".claude/skills" 1; claude=1;;
    --codex|--agents) set_target ".agents/skills" 1;;
    --cursor) set_target ".cursor/skills" 1;;
    --dir) need_value "$@"; set_target "$2" 0; shift;;
    --group) need_value "$@"; group="$2"; shift;;
    --skill) need_value "$@"; skills+=("$2"); shift;;
    --project) project=1;;
    --force) force=1;;
    --dry-run) dry=1;;
    --list) list=1;;
    -h|--help) usage; exit 0;;
    *) echo "unknown option: $1" >&2; usage >&2; exit 2;;
  esac; shift
done
case "$group" in ''|core|vietnamese|all) ;; *) die "bad --group: $group (core, vietnamese or all)";; esac
names_for_group() { python3 - "$HERE/skills.json" "$1" <<'P'
import json,sys
d=json.load(open(sys.argv[1], encoding='utf-8'))
for s in d['skills']:
    if sys.argv[2]=='all' or s['group']==sys.argv[2]: print(s['name'])
P
}
no_names="cannot read the skill list: python3 has to be installed and skills.json intact (--skill NAME works without python3)"
if [ "$list" = 1 ]; then names_for_group "${group:-all}" || die "$no_names"; exit 0; fi
[ -n "$dest" ] || { usage >&2; exit 2; }
if [ "$in_home" = 1 ]; then
  if [ "$project" = 1 ]; then dest="$PWD/$dest"; else dest="$HOME/$dest"; fi
elif [ "$project" = 1 ]; then
  die "--project goes with --claude, --codex, --cursor or --agents, not --dir"
fi
if [ ${#skills[@]} -eq 0 ]; then
  names="$(names_for_group "${group:-core}")" && [ -n "$names" ] || die "$no_names"
  while IFS= read -r n; do skills+=("$n"); done <<< "$names"
fi
# Exact names only: "design-os/" passes a file test, but the slash makes rm and mv act on what a link points to.
is_skill() {
  local file folder
  for file in "$HERE"/skills/*/SKILL.md; do
    folder="${file%/SKILL.md}"
    if [ "${folder##*/}" = "$1" ]; then return 0; fi
  done
  return 1
}
for n in "${skills[@]}"; do is_skill "$n" || die "no such skill: $n"; done
if [ "$dest" -ef "$HERE/skills" ]; then die "$dest is this pack's own skills folder"; fi

echo "target: $dest"
real="$dest"
if [ "$dry" = 0 ]; then mkdir -p "$dest"; real="$(cd "$dest" && pwd -P)"; fi
same_as_pack() { [ -d "$real/$1" ] && diff -rq -x .DS_Store -x __pycache__ "$HERE/skills/$1" "$real/$1" >/dev/null 2>&1; }
count=0; same=0; kept=0; backup=""
for n in "${skills[@]}"; do
  exists=0
  if [ -e "$real/$n" ] || [ -L "$real/$n" ]; then exists=1; fi
  if [ "$exists" = 1 ] && same_as_pack "$n"; then
    echo "same   $n (already installed)"; same=$((same+1)); continue
  fi
  if [ "$exists" = 1 ] && [ "$force" = 0 ]; then
    echo "skip   $n (differs from this pack; --force replaces it and keeps a backup)"; kept=$((kept+1)); continue
  fi
  count=$((count+1))
  if [ "$dry" = 1 ]; then
    if [ "$exists" = 1 ]; then echo "would replace $n (old copy goes to a backup)"; else echo "would copy $n"; fi
    continue
  fi
  if [ "$exists" = 1 ]; then
    [ -n "$backup" ] || backup="$(mktemp -d "$real.backup-$(date +%Y%m%d-%H%M%S).XXXXXX")"
    mv "$real/$n" "$backup/$n"
    echo "backup $n -> $backup/$n"
  fi
  if ! cp -R "$HERE/skills/$n" "$real/$n"; then
    rm -rf "${real:?}/$n"
    if [ "$exists" = 1 ]; then mv "$backup/$n" "$real/$n"; rmdir "$backup" 2>/dev/null || :; fi
    echo "error: could not copy $n; $dest/$n is as it was before" >&2; exit 1
  fi
  echo "copied $n"
done
if [ "$dry" = 1 ]; then echo "dry run: $count skill(s), nothing written"; else echo "done: $count skill(s) installed to $dest"; fi
if [ "$same" -gt 0 ]; then echo "      $same already installed and identical"; fi
if [ "$kept" -gt 0 ]; then echo "      $kept left alone because they differ from this pack"; fi
if [ -n "$backup" ]; then echo "      old copies are in $backup"; fi
if [ "$claude" = 1 ] && [ "$project" = 0 ] && [ -n "${CLAUDE_CONFIG_DIR:-}" ]; then
  reads="${CLAUDE_CONFIG_DIR%/}/skills"
  if [ "$reads" != "$dest" ] && ! [ "$reads" -ef "$dest" ]; then
    echo "note: CLAUDE_CONFIG_DIR is set, so Claude Code reads $reads instead. To install there, use --dir \"$reads\"" >&2
  fi
fi
