#!/usr/bin/env python3
"""Rebuild skills/, skills.json, the README index and the llms.txt counts from pack.json.

  scripts/build.py [--src-root DIR]  copy every skill again; DIR holds the checkouts named in pack.json
  scripts/build.py --reindex         keep skills/ as it is and rewrite the index files from it
  scripts/build.py --check           write nothing; exit 1 if skills/ and the index files disagree

A build copies what is committed at HEAD of each checkout, so source_commit in skills.json is always
the commit the files came from. Nothing is replaced until every source has been read without a problem.

Files are copied byte for byte, except .md files that name something outside their skill folder. Links
that leave the folder are pointed at the source repo, and SKILL.md gets a closing note about the other
paths it names. skills.json lists those files under edited_by_build.
"""
import argparse
import fnmatch
import json
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / 'skills'
IGNORED = {'node_modules', '.DS_Store'}
DESCRIPTION_LIMIT = 1024
GROUPS = ('core', 'vietnamese')
LINK = re.compile(r'((?:\]\(|^ {0,3}\[[^\]\n]+\]:[ \t]*)<?|\b(?:href|src)=["\'])([^)\s#?>"\']+)', re.M)
REPO_PATH = re.compile(r'(?<![\w./@~-])(?:[\w.-]+/)+[\w.-]*\w')
SYNCED = re.compile(rb'^(?:#|//|<!--) synced from (\S+) \(', re.M)
NOTE = '\n## Paths in this copy\n'
COUNTS = re.compile(r'\d+ agent skills from the DESIGN:OS suite \(\d+ core, \d+ Vietnamese-language\)')


class Failed(Exception):
    """Carries every problem found, so one run names them all."""


def scalar(value):
    if value[:1] == '"':
        return json.loads(value, strict=False)
    if value[:1] == "'":
        if not re.fullmatch(r"'(?:[^']|'')*'", value):
            raise ValueError(value)
        return value[1:-1].replace("''", "'")
    return value


def description_of(skill_md, folder):
    """Return the description after checking the frontmatter against the folder name."""
    try:
        text = skill_md.read_text(encoding='utf-8')
    except UnicodeDecodeError:
        raise ValueError(f'{folder}: SKILL.md is not UTF-8')
    block = re.match(r'---\n(.*?)\n---', text, re.S)
    if not block:
        raise ValueError(f'{folder}: SKILL.md has no frontmatter')
    wrapped = re.search(r'^(name|description):(?:.*\n\s*^[ \t]+\S|[ \t]*[>|])', block.group(1), re.M)
    if wrapped:
        raise ValueError(f'{folder}: {wrapped.group(1)} has to be on one line')
    fields = dict(re.findall(r'^(name|description):[ \t]*(.*?)[ \t]*$', block.group(1), re.M))
    for key, value in fields.items():
        try:
            fields[key] = scalar(value)
        except ValueError:
            raise ValueError(f'{folder}: {key} is not a valid quoted string')
    if fields.get('name') != posixpath.basename(folder):
        raise ValueError(f"{folder}: name is {fields.get('name')!r}, it has to match the folder")
    if not fields.get('description'):
        raise ValueError(f'{folder}: description is missing')
    return fields['description']


def git(base, *args, **kwargs):
    return subprocess.run(['git', '-C', str(base), *args], capture_output=True, **kwargs)


def read_blobs(base, ids):
    out = git(base, 'cat-file', '--batch', input=''.join(f'{i}\n' for i in ids).encode(), check=True).stdout
    at = 0
    for _ in ids:
        start = out.index(b'\n', at) + 1
        end = start + int(out[at:start].split()[2])
        yield out[start:end]
        at = end + 1


def matches(folder, pattern):
    parts, wanted = folder.split('/'), pattern.split('/')
    return len(parts) == len(wanted) and all(map(fnmatch.fnmatchcase, parts, wanted))


class Source:
    """The committed files of one checkout, and what a copied skill should say about them."""

    def __init__(self, repo, commit, tree):
        self.repo, self.commit, self.tree = repo, commit, tree
        self.folders = {parent.as_posix() for path in tree for parent in PurePosixPath(path).parents}

    def url(self, kind, path):
        return f'https://github.com/{self.repo}/{kind}/{self.commit}/{path}'.removesuffix('/.')

    def fix_links(self, text, path, folder, warnings):
        """Point relative links that leave the skill folder at the source repo."""
        def fixed(match):
            link = match.group(2)
            if link.startswith('/') or re.match(r'[a-z][a-z0-9+.-]*:', link, re.I):
                return match.group(0)
            target = posixpath.normpath(posixpath.join(posixpath.dirname(path), unquote(link)))
            if target == folder or target.startswith(folder + '/'):
                return match.group(0)
            if target not in self.tree and target not in self.folders:
                warnings.append(f'{self.repo}: {path} links to {link}, which does not exist')
                return match.group(0)
            return match.group(1) + self.url('blob' if target in self.tree else 'tree', quote(target))
        return LINK.sub(fixed, text)

    def note(self, text, folder, blobs):
        """Return the closing note for a SKILL.md that names repo paths a reader of the copy cannot open."""
        copies = {}
        for path, data in blobs.items():
            copies[path] = posixpath.relpath(path, folder)
            if data:  # empty files are all the same blob
                copies.setdefault(self.tree[path][2], copies[path])
            for original in SYNCED.findall(data[:300]):
                copies[original.decode('utf-8', 'replace')] = copies[path]
        named = {p for p in REPO_PATH.findall(text)
                 if p in self.tree and f'{folder}/{p}' not in self.tree and p != f'{folder}/SKILL.md'}
        copied = {p: copies.get(p) or copies.get(self.tree[p][2]) for p in sorted(named)}
        absent = [p for p, copy in copied.items() if not copy]
        lines = []
        if len(copied) > len(absent):
            lines += ['These files are in this folder under a shorter path:', '',
                      *(f'- `{p}` is `{copy}`' for p, copy in copied.items() if copy), '']
        if absent:
            lines += [f"These files are not in this folder: {', '.join(f'`{p}`' for p in absent)}. "
                      f"They belong to the repo this skill was copied from. To read one, open {self.url('blob', '<path>')}. "
                      f'To run one, clone https://github.com/{self.repo} and work from its root.', '']
        return NOTE + '\n'.join(['', *lines]) if lines else ''


def copy_source(source, base, staging, problems, warnings):
    """Write the skills of one checkout into staging and return their index entries."""
    repo = source['repo']
    prefix, head = git(base, 'rev-parse', '--show-prefix'), git(base, 'rev-parse', '--short', 'HEAD')
    if prefix.returncode or prefix.stdout.strip() or head.returncode:
        problems.append(f'{repo}: {base} is not a git checkout; clone https://github.com/{repo} there')
        return []
    commit = head.stdout.decode().strip()
    tree = {}
    for line in git(base, 'ls-tree', '-r', '-z', 'HEAD', check=True).stdout.decode().split('\0')[:-1]:
        meta, path = line.split('\t', 1)
        tree[path] = meta.split()
    with_skill = sorted(posixpath.dirname(p) for p in tree if posixpath.basename(p) == 'SKILL.md')
    folders = []
    for pattern in source['paths']:
        found = [f for f in with_skill if matches(f, pattern)]
        if not found:
            problems.append(f'{repo}: no skill at {pattern} in commit {commit}')
        folders += found
    if git(base, 'status', '--porcelain', '-unormal', '--', *source['paths']).stdout:
        warnings.append(f'{repo}: uncommitted changes in {base} were not copied')
    if not git(base, 'branch', '-r', '--contains', 'HEAD').stdout:
        warnings.append(f'{repo}: commit {commit} is on no remote branch, so readers cannot open it')
    origin, entries = Source(repo, commit, tree), []
    for folder in folders:
        name, target = posixpath.basename(folder), staging / posixpath.basename(folder)
        if target.exists():
            problems.append(f'{repo}: a skill named {name} is already in the pack')
            continue
        files = [p for p in tree if p.startswith(folder + '/') and not IGNORED & set(p.split('/'))]
        links = [p for p in files if tree[p][0] not in ('100644', '100755')]
        if links:
            problems.append(f'{repo}: links and submodules cannot be copied: {", ".join(links)}')
            continue
        blobs, edited = dict(zip(files, read_blobs(base, [tree[p][2] for p in files]))), []
        for path, data in blobs.items():
            out = target / posixpath.relpath(path, folder)
            if path.endswith('.md'):
                text = data.decode('utf-8', 'surrogateescape')
                new = origin.fix_links(text, path, folder, warnings)
                if path == f'{folder}/SKILL.md':
                    new += origin.note(text, folder, blobs)
                if new != text:
                    data = new.encode('utf-8', 'surrogateescape')
                    edited.append(posixpath.relpath(path, folder))
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
            if tree[path][0] == '100755':
                out.chmod(0o755)
        try:
            description = description_of(target / 'SKILL.md', folder)
        except ValueError as error:
            problems.append(f'{repo}: {error}')
            continue
        entries.append({'name': name, 'group': source['group'], 'description': description,
                        'source_repo': repo, 'source_path': folder, 'source_commit': commit, 'edited_by_build': edited})
    return entries


def entries_from_disk(pack, problems):
    """Return the current index with each description read again from skills/."""
    listed = {e['name']: e for e in json.loads((ROOT / 'skills.json').read_text(encoding='utf-8'))['skills']}
    folders = {p.name for p in SKILLS.iterdir() if p.name != '.DS_Store'}
    problems += [f'skills/{name} is not listed in skills.json' for name in sorted(folders - set(listed))]
    problems += [f'skills.json lists {name}, but skills/{name} is missing' for name in sorted(set(listed) - folders)]
    known = {(s['repo'], s['group']) for s in pack['sources']}
    entries = []
    for name in sorted(folders & set(listed)):
        entry = dict(listed[name])
        if (entry['source_repo'], entry['group']) not in known:
            problems.append(f"skills.json: {name} comes from {entry['source_repo']} ({entry['group']}), which pack.json does not name")
        try:
            entry['description'] = description_of(SKILLS / name / 'SKILL.md', f'skills/{name}')
            edited, text = entry.get('edited_by_build'), (SKILLS / name / 'SKILL.md').read_text(encoding='utf-8')
            if not (isinstance(edited, list) and all((SKILLS / name / file).is_file() for file in edited)
                    and (NOTE not in text or 'SKILL.md' in edited)):
                problems.append(f'skills.json: edited_by_build of {name} does not fit skills/{name}; build the pack again')
        except (OSError, ValueError) as error:
            problems.append(str(error))
        entries.append(entry)
    return entries


def short(text, limit=150):
    text = re.sub(r'\s+', ' ', text).replace('|', '/')
    return text if len(text) <= limit else text[:limit].rsplit(' ', 1)[0] + '…'


def index_files(pack, entries, warnings):
    """Return {file name: text} for every file that is generated from the list of skills."""
    entries = sorted(entries, key=lambda e: (e['group'], e['name']))
    for e in entries:
        if len(e['description']) > DESCRIPTION_LIMIT:
            warnings.append(f"{e['name']}: description is {len(e['description'])} chars (spec limit {DESCRIPTION_LIMIT})")
    group = {g: [e for e in entries if e['group'] == g] for g in GROUPS}
    unknown = sorted({e['group'] for e in entries} - set(GROUPS))
    if unknown:
        raise Failed([f'pack.json: group {g} is not one of {", ".join(GROUPS)}' for g in unknown])

    def rows(name):
        return '\n'.join(f"| `{e['name']}` | {short(e['description'])} | "
                         f"[{e['source_repo'].split('/')[1]}](https://github.com/{e['source_repo']}) |" for e in group[name])
    edited = ', '.join(f"`{e['name']}`" for e in entries if e.get('edited_by_build')) or 'none'
    values = {'EDITED': edited, 'CORE_ROWS': rows('core'), 'VI_ROWS': rows('vietnamese'), 'COUNT': len(entries),
              'CORE_COUNT': len(group['core']), 'VI_COUNT': len(group['vietnamese'])}
    template = (ROOT / 'README.template.md').read_text(encoding='utf-8')
    readme = re.sub(r'\{\{(' + '|'.join(values) + r')\}\}', lambda m: str(values[m.group(1)]), template)
    counts = (f"{len(entries)} agent skills from the DESIGN:OS suite "
              f"({len(group['core'])} core, {len(group['vietnamese'])} Vietnamese-language)")
    llms, found = COUNTS.subn(counts, (ROOT / 'llms.txt').read_text(encoding='utf-8'))
    if not found:
        raise Failed(['llms.txt: the line with the skill counts is missing'])
    index = {'name': pack['name'], 'count': len(entries), 'skills': entries}
    return {'skills.json': json.dumps(index, indent=2, ensure_ascii=False), 'README.md': readme, 'llms.txt': llms}


def write_index(files):
    for name, text in files.items():
        (ROOT / name).write_text(text, encoding='utf-8')


def build(pack, src_root, warnings):
    staging = Path(tempfile.mkdtemp(prefix='.build-', dir=ROOT))
    try:
        entries, problems = [], []
        (staging / 'new').mkdir()
        for source in pack['sources']:
            entries += copy_source(source, src_root / source['local'], staging / 'new', problems, warnings)
        if problems:
            raise Failed(problems)
        files = index_files(pack, entries, warnings)
        if SKILLS.exists():
            SKILLS.rename(staging / 'old')
        (staging / 'new').rename(SKILLS)
        write_index(files)
        return len(entries)
    finally:
        shutil.rmtree(staging)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--src-root', type=Path, default=ROOT.parent, metavar='DIR', help='default: the folder above this repo')
    mode.add_argument('--reindex', action='store_true')
    mode.add_argument('--check', action='store_true')
    args = parser.parse_args()
    pack = json.loads((ROOT / 'pack.json').read_text(encoding='utf-8'))
    warnings, problems = [], []
    try:
        if args.check or args.reindex:
            entries = entries_from_disk(pack, problems)
            if problems:
                raise Failed(problems)
            files, count = index_files(pack, entries, warnings), len(entries)
            if args.reindex:
                write_index(files)
            stale = [n for n, text in files.items() if (ROOT / n).read_text(encoding='utf-8') != text]
            if stale:
                raise Failed([f'{n} does not match skills/ and the template; run scripts/build.py --reindex' for n in stale])
        else:
            count = build(pack, args.src_root.resolve(), warnings)
    except Failed as failed:
        for problem in failed.args[0]:
            print('FAIL', problem, file=sys.stderr)
        if not (args.check or args.reindex):
            print('nothing was changed', file=sys.stderr)
        return 1
    for warning in warnings:
        print('WARN', warning)
    print(f'ok: {count} skills, {len(warnings)} warnings')
    return 0


if __name__ == '__main__':
    sys.exit(main())
