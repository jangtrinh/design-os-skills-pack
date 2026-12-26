"""scripts/build.py, run on a small pack with small git checkouts as sources."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = 'We ship {{COUNT}}: {{CORE_COUNT}} core\n{{CORE_ROWS}}\nand {{VI_COUNT}} vi\n{{VI_ROWS}}\nEdited: {{EDITED}}.\n'
LLMS = '# pack\n\n> 9 agent skills from the DESIGN:OS suite (8 core, 1 Vietnamese-language) as folders.\n'


def git(folder, *args):
    subprocess.run(['git', '-C', str(folder), '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                    '-c', 'commit.gpgsign=false', *args], check=True, capture_output=True)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def skill(name, description='does things'):
    return f'---\nname: {name}\ndescription: {description}\n---\nbody\n'


class BuildCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='build pack ')).resolve()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.pack, self.src = self.tmp / 'pack', self.tmp / 'src'
        write(self.src / 'tools' / 'skills' / 'alpha' / 'SKILL.md', skill('alpha'))
        write(self.src / 'tools' / 'skills' / 'alpha' / 'run.sh', 'echo hi\n')
        (self.src / 'tools' / 'skills' / 'alpha' / 'run.sh').chmod(0o755)
        write(self.src / 'tools' / 'skills' / 'beta' / 'SKILL.md', skill('beta', '"says \\"hi\\" and \\\\u00A0"'))
        write(self.src / 'viet' / 'skills' / 'gamma' / 'SKILL.md', skill('gamma', "tiếng Việt"))
        for repo in ('tools', 'viet'):
            git(self.src / repo, 'init', '-q')
            self.commit(repo)
        write(self.pack / 'pack.json', json.dumps({'name': 'pack', 'sources': [
            {'repo': 'me/tools', 'local': 'tools', 'paths': ['skills/alpha', 'skills/beta'], 'group': 'core'},
            {'repo': 'me/viet', 'local': 'viet', 'paths': ['skills/*'], 'group': 'vietnamese'}]}))
        write(self.pack / 'README.template.md', TEMPLATE)
        write(self.pack / 'llms.txt', LLMS)
        (self.pack / 'scripts').mkdir()
        shutil.copy2(ROOT / 'scripts' / 'build.py', self.pack / 'scripts' / 'build.py')

    def commit(self, repo):
        git(self.src / repo, 'add', '-A')
        git(self.src / repo, 'commit', '-qm', 'x')

    def run_build(self, *args):
        return subprocess.run([sys.executable, str(self.pack / 'scripts' / 'build.py'), *args],
                              cwd=self.tmp, capture_output=True, text=True)

    def build(self):
        r = self.run_build('--src-root', str(self.src))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def state(self):
        return {str(p.relative_to(self.pack)): p.read_bytes() for p in self.pack.rglob('*') if p.is_file()}

    def refused(self, *args, says):
        before = self.state()
        r = self.run_build(*args)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(says, r.stdout + r.stderr)
        self.assertNotIn('Traceback', r.stderr)
        self.assertEqual(self.state(), before)

    def index(self):
        return {s['name']: s for s in json.loads((self.pack / 'skills.json').read_text(encoding='utf-8'))['skills']}


class Build(BuildCase):
    def test_builds_skills_index_and_readme(self):
        self.assertIn('ok: 3 skills', self.build())
        self.assertEqual(sorted(self.index()), ['alpha', 'beta', 'gamma'])
        self.assertTrue(os.access(self.pack / 'skills' / 'alpha' / 'run.sh', os.X_OK))
        readme = (self.pack / 'README.md').read_text(encoding='utf-8')
        self.assertIn('We ship 3: 2 core', readme)
        self.assertIn('| `gamma` | tiếng Việt | [viet](https://github.com/me/viet) |', readme)
        self.assertIn('> 3 agent skills from the DESIGN:OS suite (2 core, 1 Vietnamese-language) as', (self.pack / 'llms.txt').read_text())
        self.assertEqual(sorted(p.name for p in self.pack.iterdir()),
                         ['README.md', 'README.template.md', 'llms.txt', 'pack.json', 'scripts', 'skills', 'skills.json'])

    def test_quoted_descriptions_are_unescaped(self):
        self.build()
        self.assertEqual(self.index()['beta']['description'], 'says "hi" and \\u00A0')

    def test_only_committed_files_are_copied(self):
        write(self.src / 'tools' / '.gitignore', '*.log\n')
        self.commit('tools')
        alpha = self.src / 'tools' / 'skills' / 'alpha'
        write(alpha / 'private.env', 'TOKEN=1\n')
        write(alpha / 'debug.log', 'x\n')
        write(alpha / 'SKILL.md', skill('alpha', 'half-finished edit'))
        out = self.build()
        self.assertEqual(sorted(p.name for p in (self.pack / 'skills' / 'alpha').iterdir()), ['SKILL.md', 'run.sh'])
        self.assertEqual(self.index()['alpha']['description'], 'does things')
        self.assertIn('WARN me/tools: uncommitted changes', out)
        self.assertNotIn('WARN me/viet: uncommitted changes', out)

    def test_a_new_uncommitted_skill_is_mentioned(self):
        write(self.src / 'viet' / 'skills' / 'delta' / 'SKILL.md', skill('delta'))
        git(self.src / 'viet', 'config', 'status.showUntrackedFiles', 'no')
        self.assertIn('WARN me/viet: uncommitted changes', self.build())
        self.assertNotIn('delta', self.index())

    def test_a_description_may_mention_a_template_marker(self):
        write(self.src / 'tools' / 'skills' / 'alpha' / 'SKILL.md', skill('alpha', 'fills {{COUNT}} and {{VI_ROWS}}'))
        self.commit('tools')
        self.build()
        self.assertIn('| `alpha` | fills {{COUNT}} and {{VI_ROWS}} |', (self.pack / 'README.md').read_text(encoding='utf-8'))

    def test_removed_skill_leaves_the_pack(self):
        self.build()
        git(self.src / 'viet', 'mv', 'skills/gamma', 'skills/delta')
        write(self.src / 'viet' / 'skills' / 'delta' / 'SKILL.md', skill('delta'))
        self.commit('viet')
        self.build()
        self.assertEqual(sorted(p.name for p in (self.pack / 'skills').iterdir()), ['alpha', 'beta', 'delta'])


class PathsOutsideTheSkill(BuildCase):
    """A skill often names files of its repo that are not copied with it."""

    def setUp(self):
        super().setUp()
        self.repo = self.src / 'tools'
        self.alpha = self.repo / 'skills' / 'alpha'
        write(self.repo / 'docs' / 'my guide.md', 'guide\n')
        write(self.repo / 'docs' / 'guide.md', 'guide\n')
        write(self.repo / 'scripts' / 'check.py', 'print()\n')
        write(self.repo / 'shared' / 'run.sh', 'echo hi\n')

    def build_alpha(self, body, **files):
        write(self.alpha / 'SKILL.md', skill('alpha') + body)
        for name, text in files.items():
            write(self.alpha / 'references' / f'{name}.md', text)
        self.commit('tools')
        out = self.build()
        self.url = f"https://github.com/me/tools/%s/{self.index()['alpha']['source_commit']}/"
        return out, (self.pack / 'skills' / 'alpha' / 'SKILL.md').read_text(encoding='utf-8')

    def test_links_open_the_source_repo_at_the_copied_commit(self):
        _, text = self.build_alpha('[a](../../docs/guide.md#part) [b](../../docs) ![c](../beta/SKILL.md "title")\n',
                                   more='[up](../../../docs/guide.md) [here](../SKILL.md)\n')
        self.assertIn(f"[a]({self.url % 'blob'}docs/guide.md#part) [b]({self.url % 'tree'}docs) "
                      f"![c]({self.url % 'blob'}skills/beta/SKILL.md \"title\")\n", text)
        more = (self.pack / 'skills' / 'alpha' / 'references' / 'more.md').read_text(encoding='utf-8')
        self.assertEqual(more, f"[up]({self.url % 'blob'}docs/guide.md) [here](../SKILL.md)\n")
        self.assertEqual(self.index()['alpha']['edited_by_build'], ['SKILL.md', 'references/more.md'])

    def test_the_other_ways_to_write_a_link(self):
        body = ('[a](<../../docs/guide.md>) <a href="../../docs/guide.md">b</a> [c](../../docs/guide.md?plain=1) [d](../..)\n\n'
                '[e]: ../../docs/guide.md\n')
        out, text = self.build_alpha(body)
        guide = self.url % 'blob' + 'docs/guide.md'
        self.assertEqual(text, skill('alpha') + f'[a](<{guide}>) <a href="{guide}">b</a> [c]({guide}?plain=1) '
                         f"[d]({(self.url % 'tree').rstrip('/')})\n\n[e]: {guide}\n")
        self.assertNotIn('does not exist', out)

    def test_a_link_with_an_encoded_space_is_followed(self):
        out, text = self.build_alpha('[a](../../docs/my%20guide.md)\n')
        self.assertIn(f"[a]({self.url % 'blob'}docs/my%20guide.md)\n", text)
        self.assertNotIn('does not exist', out)

    def test_other_links_stay_as_they_are(self):
        body = '[a](run.sh) [b](https://example.com/docs/guide.md) [c](#part) [d](/docs/guide.md) [e](mailto:a@b.c)\n'
        _, text = self.build_alpha(body)
        self.assertEqual(text, skill('alpha') + body)
        self.assertEqual(self.index()['alpha']['edited_by_build'], [])

    def test_a_link_that_is_dead_in_the_source_is_reported_and_kept(self):
        out, text = self.build_alpha('[a](../../docs/none.md) [b](../../../../else.md)\n')
        self.assertIn('WARN me/tools: skills/alpha/SKILL.md links to ../../docs/none.md, which does not exist', out)
        self.assertIn('links to ../../../../else.md, which does not exist', out)
        self.assertEqual(text, skill('alpha') + '[a](../../docs/none.md) [b](../../../../else.md)\n')

    def test_a_note_says_where_the_named_files_are(self):
        body = 'Run `python3 scripts/check.py x` and read docs/guide.md.\n'
        _, text = self.build_alpha(body)
        self.assertTrue(text.startswith(skill('alpha') + body + '\n## Paths in this copy\n'), text)
        note = text.split('## Paths in this copy')[1]
        self.assertIn('`docs/guide.md`, `scripts/check.py`', note)
        self.assertIn(self.url % 'blob' + '<path>', note)

    def test_the_note_maps_repo_paths_to_files_that_were_copied(self):
        _, text = self.build_alpha('Run `bash shared/run.sh` or skills/alpha/run.sh. This is skills/alpha/SKILL.md.\n')
        note = text.split('## Paths in this copy')[1]
        self.assertIn('- `shared/run.sh` is `run.sh`', note)
        self.assertIn('- `skills/alpha/run.sh` is `run.sh`', note)
        self.assertNotIn('SKILL.md', note)
        self.assertNotIn('github.com', note)

    def test_a_copy_that_names_the_file_it_was_synced_from_counts_as_that_file(self):
        write(self.repo / 'shared' / 'scripts' / 'lint.py', 'print()\n')
        write(self.repo / 'shared' / 'scripts' / 'other.py', 'print()\n')
        write(self.alpha / 'scripts' / 'lint.py', '#!/usr/bin/env python3\n# synced from shared/scripts/lint.py (0f) - x\nprint()\n')
        write(self.alpha / 'scripts' / 'other.py', 'print("a file of its own")\n')
        _, text = self.build_alpha('Run shared/scripts/lint.py, then shared/scripts/other.py.\n')
        note = text.split('## Paths in this copy')[1]
        self.assertIn('- `shared/scripts/lint.py` is `scripts/lint.py`', note)
        self.assertIn('not in this folder: `shared/scripts/other.py`.', note)

    def test_the_note_never_mixes_up_files_with_the_same_content(self):
        write(self.repo / 'shared' / 'empty.py', '')
        for name in ('a', 'b'):
            write(self.alpha / name / '__init__.py', '')
        write(self.alpha / 'references' / 'log.md', 'Results are synced from scripts/check.py (nightly).\n')
        _, text = self.build_alpha('See skills/alpha/a/__init__.py, shared/empty.py and scripts/check.py.\n')
        note = text.split('## Paths in this copy')[1]
        self.assertIn('- `skills/alpha/a/__init__.py` is `a/__init__.py`', note)
        self.assertIn('not in this folder: `scripts/check.py`, `shared/empty.py`.', note)

    def test_no_note_for_files_the_skill_has_or_nobody_has(self):
        write(self.repo / 'references' / 'more.md', 'the repo has one too\n')
        body = 'See references/more.md, src/app.ts, ~/scripts/check.py and https://example.com/scripts/check.py.\n'
        _, text = self.build_alpha(body, more='Generated from docs/guide.md\n')
        self.assertEqual(text, skill('alpha') + body)
        self.assertEqual(self.index()['alpha']['edited_by_build'], [])
        self.assertIn('Edited: none.', (self.pack / 'README.md').read_text(encoding='utf-8'))

    def test_markdown_in_another_encoding_keeps_its_bytes(self):
        (self.alpha / 'references').mkdir()
        (self.alpha / 'references' / 'old.md').write_bytes('café\r\n[a](../../../docs/guide.md)'.encode('latin-1'))
        self.build_alpha('')
        self.assertEqual((self.pack / 'skills' / 'alpha' / 'references' / 'old.md').read_bytes(),
                         f"café\r\n[a]({self.url % 'blob'}docs/guide.md)".encode('latin-1'))

    def test_readme_names_the_edited_skills(self):
        self.build_alpha('Read docs/guide.md.\n')
        self.assertIn('Edited: `alpha`.', (self.pack / 'README.md').read_text(encoding='utf-8'))
        self.assertEqual(self.run_build('--check').returncode, 0)

    def test_check_notices_a_wrong_list_of_edited_files(self):
        self.build_alpha('Read docs/guide.md.\n')
        path = self.pack / 'skills.json'
        good = path.read_text(encoding='utf-8')
        for wrong in ('[]', '["SKILL.md", "gone.md"]', 'null'):
            index = json.loads(good)
            index['skills'][0]['edited_by_build'] = json.loads(wrong)
            write(path, json.dumps(index, indent=2, ensure_ascii=False))
            self.refused('--check', says='FAIL skills.json: edited_by_build of alpha')


class BuildRefuses(BuildCase):
    """A run that cannot succeed must leave skills/, skills.json and README.md as they were."""

    def setUp(self):
        super().setUp()
        self.build()

    def test_help_and_unknown_options(self):
        before = self.state()
        self.assertEqual(self.run_build('--help').returncode, 0)
        self.assertEqual(self.state(), before)
        self.refused('--src-rot', 'x', says='--src-rot')
        self.refused('--src-root', says='--src-root')

    def test_missing_checkouts_are_all_named(self):
        self.refused('--src-root', str(self.tmp / 'nowhere'), says='me/tools')
        self.refused('--src-root', str(self.tmp / 'nowhere'), says='me/viet')
        self.refused(says='me/tools')

    def test_folder_that_is_not_its_own_checkout(self):
        shutil.rmtree(self.src / 'viet' / '.git')
        git(self.src, 'init', '-q')
        self.refused('--src-root', str(self.src), says='not a git checkout')

    def test_a_skill_file_in_another_encoding(self):
        (self.src / 'tools' / 'skills' / 'alpha' / 'SKILL.md').write_bytes(skill('alpha', 'café').encode('latin-1'))
        self.commit('tools')
        self.refused('--src-root', str(self.src), says='FAIL me/tools: skills/alpha: SKILL.md is not UTF-8')

    def test_path_that_matches_nothing(self):
        git(self.src / 'tools', 'mv', 'skills/beta', 'skills/renamed')
        self.commit('tools')
        self.refused('--src-root', str(self.src), says='skills/beta')

    def test_bad_skill_files(self):
        path = self.src / 'viet' / 'skills' / 'gamma' / 'SKILL.md'
        for text, says in ((skill('other'), 'name'), ('no frontmatter\n', 'frontmatter'),
                           ('---\nname: gamma\n---\n', 'description'), (skill('gamma', '>'), 'one line'),
                           (skill('gamma', 'first\n  second'), 'one line'), (skill('gamma', "'first\n  second'"), 'one line'),
                           (skill('gamma', 'first\n\n  second'), 'one line'),
                           (skill('gamma', "'no end"), 'quoted'), (skill('gamma', "'done' # note"), 'quoted'),
                           (skill('gamma', "'it's'"), 'quoted'), (skill('gamma', '"no end'), 'quoted')):
            write(path, text)
            self.commit('viet')
            self.refused('--src-root', str(self.src), says=says)

    def test_unknown_group(self):
        path = self.pack / 'pack.json'
        path.write_text(path.read_text().replace('"core"', '"Core"'))
        self.refused('--src-root', str(self.src), says='Core')
        index = self.pack / 'skills.json'
        index.write_text(index.read_text().replace('"core"', '"Core"'))
        self.refused('--check', says='Core')

    def test_duplicate_names(self):
        write(self.src / 'viet' / 'skills' / 'alpha' / 'SKILL.md', skill('alpha'))
        self.commit('viet')
        self.refused('--src-root', str(self.src), says='alpha')


class Check(BuildCase):
    def setUp(self):
        super().setUp()
        self.build()

    def test_clean_pack_passes_without_sources(self):
        shutil.rmtree(self.src)
        r = self.run_build('--check')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('ok: 3 skills', r.stdout)

    def test_each_kind_of_damage_is_reported(self):
        def edit(name, old, new):
            path = self.pack / name
            text = path.read_text(encoding='utf-8')
            self.assertIn(old, text)
            path.write_text(text.replace(old, new, 1), encoding='utf-8')
        cases = {
            'skill folder gone': (lambda: shutil.rmtree(self.pack / 'skills' / 'gamma'), 'gamma'),
            'folder not in the index': (lambda: write(self.pack / 'skills' / 'extra' / 'SKILL.md', skill('extra')), 'extra'),
            'description changed': (lambda: edit('skills/alpha/SKILL.md', 'does things', 'other'), 'skills.json'),
            'name changed': (lambda: edit('skills/alpha/SKILL.md', 'name: alpha', 'name: omega'), 'alpha'),
            'count changed': (lambda: edit('skills.json', '"count": 3', '"count": 4'), 'skills.json'),
            'README edited by hand': (lambda: edit('README.md', 'We ship 3', 'We ship 4'), 'README.md'),
            'template not rendered': (lambda: edit('README.template.md', 'We ship', 'Now shipping'), 'README.md'),
            'llms.txt count': (lambda: edit('llms.txt', '3 agent skills', '4 agent skills'), 'llms.txt'),
            'source not in pack.json': (lambda: edit('pack.json', 'me/viet', 'me/else'), 'me/viet'),
        }
        for label, (damage, says) in cases.items():
            with self.subTest(label):
                keep = self.tmp / 'keep'
                shutil.copytree(self.pack, keep)
                damage()
                self.refused('--check', says=says)
                shutil.rmtree(self.pack)
                keep.rename(self.pack)

    def test_reindex_repairs_the_index_and_leaves_skills_alone(self):
        path = self.pack / 'skills' / 'alpha' / 'SKILL.md'
        write(path, skill('alpha', 'other'))
        self.assertNotEqual(self.run_build('--check').returncode, 0)
        self.assertEqual(self.run_build('--reindex').returncode, 0)
        self.assertEqual(self.run_build('--check').returncode, 0)
        self.assertEqual(path.read_text(encoding='utf-8'), skill('alpha', 'other'))
        self.assertEqual(self.index()['alpha']['description'], 'other')


class ThisPack(unittest.TestCase):
    def test_the_repo_itself_is_consistent(self):
        r = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'build.py'), '--check'], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_the_plugin_is_not_pinned_to_a_version(self):
        # Claude Code keeps an installed plugin until its version changes. Without one it follows the commits.
        plugin = json.loads((ROOT / '.claude-plugin' / 'plugin.json').read_text(encoding='utf-8'))
        market = json.loads((ROOT / '.claude-plugin' / 'marketplace.json').read_text(encoding='utf-8'))
        self.assertNotIn('version', plugin)
        self.assertEqual([p['name'] for p in market['plugins'] if 'version' in p], [])


if __name__ == '__main__':
    unittest.main()
