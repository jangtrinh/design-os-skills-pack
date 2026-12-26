"""install.sh, run against a small copy of the pack with HOME in a temp folder.

CLAUDE_CONFIG_DIR is always removed, so no test can reach a real skills folder.
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GROUPS = {'alpha': 'core', 'beta': 'core', 'gamma': 'vietnamese'}


class InstallCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='skills pack ')).resolve()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.pack = self.tmp / 'pack'
        self.home = self.tmp / 'home'
        self.home.mkdir()
        for name in GROUPS:
            folder = self.pack / 'skills' / name
            (folder / 'scripts').mkdir(parents=True)
            (folder / 'SKILL.md').write_text(f'---\nname: {name}\ndescription: {name}\n---\npack copy\n')
            (folder / 'scripts' / 'run.sh').write_text('echo hi\n')
            (folder / 'scripts' / 'run.sh').chmod(0o755)
        index = {'skills': [{'name': n, 'group': g} for n, g in GROUPS.items()]}
        (self.pack / 'skills.json').write_text(json.dumps(index))
        shutil.copy2(ROOT / 'install.sh', self.pack / 'install.sh')
        self.skills = self.home / '.claude' / 'skills'

    def run_install(self, *args, cwd=None, **extra_env):
        env = {k: v for k, v in os.environ.items() if k != 'CLAUDE_CONFIG_DIR'}
        env.update(HOME=str(self.home), **extra_env)
        return subprocess.run([str(self.pack / 'install.sh'), *args], cwd=cwd or self.tmp, env=env,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True)

    def ok(self, *args, **kw):
        r = self.run_install(*args, **kw)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def rejected(self, *args, says, **kw):
        r = self.run_install(*args, **kw)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn(says, r.stderr)
        self.assertNotIn('unbound variable', r.stderr)
        return r

    def edit(self, name='alpha'):
        """Install a skill, then change it the way its owner would."""
        self.ok('--claude', '--skill', name)
        (self.skills / name / 'SKILL.md').write_text('my edit\n')
        (self.skills / name / 'notes.md').write_text('my notes\n')

    def backups(self, base=None):
        return sorted((base or self.skills).parent.glob('skills.backup-*'))


class Installs(InstallCase):
    def test_default_group_is_core(self):
        self.ok('--claude')
        self.assertEqual(sorted(p.name for p in self.skills.iterdir()), ['alpha', 'beta'])
        self.assertTrue(os.access(self.skills / 'alpha' / 'scripts' / 'run.sh', os.X_OK))

    def test_each_target_flag(self):
        for flag, folder in (('--claude', '.claude'), ('--codex', '.agents'), ('--agents', '.agents'), ('--cursor', '.cursor')):
            self.ok(flag, '--skill', 'gamma')
            self.assertTrue((self.home / folder / 'skills' / 'gamma' / 'SKILL.md').is_file(), flag)
            shutil.rmtree(self.home / folder)

    def test_project_and_dir_with_spaces(self):
        repo = self.tmp / 'my repo'
        repo.mkdir()
        self.ok('--cursor', '--project', '--skill', 'alpha', cwd=repo)
        self.assertTrue((repo / '.cursor' / 'skills' / 'alpha' / 'SKILL.md').is_file())
        self.ok('--dir', 'some where/else', '--skill', 'alpha', cwd=repo)
        self.assertTrue((repo / 'some where' / 'else' / 'alpha' / 'SKILL.md').is_file())

    def test_cdpath_does_not_redirect_a_relative_folder(self):
        (self.tmp / 'elsewhere' / 'mine').mkdir(parents=True)
        self.ok('--dir', 'mine', '--skill', 'alpha', CDPATH=str(self.tmp / 'elsewhere'))
        self.assertTrue((self.tmp / 'mine' / 'alpha' / 'SKILL.md').is_file())
        self.assertEqual(list((self.tmp / 'elsewhere' / 'mine').iterdir()), [])

    def test_dry_run_writes_nothing(self):
        out = self.ok('--claude', '--group', 'all', '--dry-run')
        self.assertIn('would copy gamma', out)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_list_follows_group(self):
        self.assertEqual(self.ok('--list').split(), ['alpha', 'beta', 'gamma'])
        self.assertEqual(self.ok('--list', '--group', 'vietnamese').split(), ['gamma'])


class ExistingSkills(InstallCase):
    def test_second_run_reports_identical_copies(self):
        self.ok('--claude')
        out = self.ok('--claude')
        self.assertIn('same   alpha', out)
        self.assertNotIn('--force', out)

    def test_finder_and_python_leftovers_do_not_count_as_edits(self):
        self.ok('--claude', '--skill', 'alpha')
        (self.skills / 'alpha' / '.DS_Store').write_text('x')
        (self.skills / 'alpha' / 'scripts' / '__pycache__').mkdir()
        self.assertIn('same   alpha', self.ok('--claude', '--skill', 'alpha'))

    def test_without_force_an_edited_skill_is_kept_and_named_as_different(self):
        self.edit()
        out = self.ok('--claude', '--skill', 'alpha')
        self.assertIn('skip   alpha (differs from this pack', out)
        self.assertEqual((self.skills / 'alpha' / 'SKILL.md').read_text(), 'my edit\n')

    def test_force_keeps_the_old_copy_outside_the_skills_folder(self):
        self.edit()
        out = self.ok('--claude', '--skill', 'alpha', '--force')
        self.assertIn('pack copy', (self.skills / 'alpha' / 'SKILL.md').read_text())
        self.assertFalse((self.skills / 'alpha' / 'notes.md').exists())
        [backup] = self.backups()
        self.assertEqual((backup / 'alpha' / 'SKILL.md').read_text(), 'my edit\n')
        self.assertEqual((backup / 'alpha' / 'notes.md').read_text(), 'my notes\n')
        self.assertIn(str(backup), out)
        self.assertEqual([p.name for p in self.skills.iterdir()], ['alpha'])

    def test_a_file_in_the_place_of_a_skill_is_not_called_installed(self):
        (self.pack / 'skills' / 'alpha' / 'alpha').write_text('same text')
        self.skills.mkdir(parents=True)
        (self.skills / 'alpha').write_text('same text')
        self.assertIn('skip   alpha', self.ok('--claude', '--skill', 'alpha'))

    def test_force_leaves_identical_copies_alone(self):
        self.ok('--claude')
        self.ok('--claude', '--force')
        self.assertEqual(self.backups(), [])

    def test_two_forced_runs_keep_two_backups(self):
        self.edit()
        self.ok('--claude', '--skill', 'alpha', '--force')
        (self.skills / 'alpha' / 'SKILL.md').write_text('second edit\n')
        self.ok('--claude', '--skill', 'alpha', '--force')
        texts = sorted((b / 'alpha' / 'SKILL.md').read_text() for b in self.backups())
        self.assertEqual(texts, ['my edit\n', 'second edit\n'])

    def test_dry_run_with_force_shows_the_replacement_and_writes_nothing(self):
        self.edit()
        out = self.ok('--claude', '--group', 'core', '--force', '--dry-run')
        self.assertIn('would replace alpha', out)
        self.assertIn('would copy beta', out)
        self.assertEqual((self.skills / 'alpha' / 'SKILL.md').read_text(), 'my edit\n')
        self.assertFalse((self.skills / 'beta').exists())
        self.assertEqual(self.backups(), [])

    @unittest.skipIf(os.geteuid() == 0, 'root can read every file')
    def test_failed_copy_changes_nothing(self):
        self.edit()
        for name in ('alpha', 'beta'):
            (self.pack / 'skills' / name / 'scripts' / 'run.sh').chmod(0)
        r = self.run_install('--claude', '--skill', 'alpha', '--force')
        self.assertEqual(r.returncode, 1)
        self.assertEqual((self.skills / 'alpha' / 'SKILL.md').read_text(), 'my edit\n')
        self.assertEqual((self.skills / 'alpha' / 'notes.md').read_text(), 'my notes\n')
        self.assertEqual(self.backups(), [])
        self.assertEqual(self.run_install('--claude', '--skill', 'beta').returncode, 1)
        self.assertFalse((self.skills / 'beta').exists())


class LinkedSkills(InstallCase):
    """People link a skill folder to the repo they edit it in."""

    def link(self, target):
        self.skills.mkdir(parents=True)
        (self.skills / 'alpha').symlink_to(target)

    def source(self):
        src = self.tmp / 'my-repo' / 'alpha'
        src.mkdir(parents=True)
        (src / 'SKILL.md').write_text('my source\n')
        return src

    def test_force_never_touches_what_a_link_points_to(self):
        src = self.source()
        self.link(src)
        self.ok('--claude', '--skill', 'alpha', '--force')
        self.assertEqual((src / 'SKILL.md').read_text(), 'my source\n')
        self.assertFalse((self.skills / 'alpha').is_symlink())
        [backup] = self.backups()
        self.assertEqual(os.readlink(backup / 'alpha'), str(src))

    def test_trailing_slash_cannot_reach_through_a_link(self):
        src = self.source()
        self.link(src)
        self.rejected('--claude', '--skill', 'alpha/', '--force', says='no such skill: alpha/')
        self.assertEqual((src / 'SKILL.md').read_text(), 'my source\n')
        self.assertTrue((self.skills / 'alpha').is_symlink())

    def test_broken_link_counts_as_existing(self):
        self.link(self.tmp / 'unplugged-drive' / 'alpha')
        out = self.ok('--claude', '--skill', 'alpha')
        self.assertIn('skip   alpha', out)
        self.assertTrue((self.skills / 'alpha').is_symlink())

    def test_linked_skills_folder_keeps_its_backup_next_to_the_real_folder(self):
        real = self.tmp / 'shared' / 'skills'
        (real / 'alpha').mkdir(parents=True)
        (real / 'alpha' / 'SKILL.md').write_text('my edit\n')
        self.skills.parent.mkdir()
        self.skills.symlink_to(real)
        self.ok('--claude', '--skill', 'alpha', '--force')
        self.assertTrue(self.skills.is_symlink())
        [backup] = self.backups(real)
        self.assertEqual((backup / 'alpha' / 'SKILL.md').read_text(), 'my edit\n')


class PackProtectsItself(InstallCase):
    def assert_pack_intact(self):
        self.assertEqual(sorted(p.name for p in (self.pack / 'skills').iterdir()), sorted(GROUPS))

    def test_own_skills_folder_is_refused(self):
        self.rejected('--dir', './skills', '--force', cwd=self.pack, says="this pack's own skills folder")
        self.assert_pack_intact()

    def test_link_to_own_skills_folder_is_refused(self):
        self.skills.parent.mkdir()
        self.skills.symlink_to(self.pack / 'skills')
        self.rejected('--claude', '--force', says="this pack's own skills folder")
        self.assert_pack_intact()


class BadInput(InstallCase):
    def assert_home_empty(self):
        self.assertEqual(list(self.home.iterdir()), [])

    def test_two_targets(self):
        self.rejected('--claude', '--codex', says='one target')
        self.rejected('--claude', '--dir', '.claude/skills', says='one target')
        self.rejected('--dir', '.claude/skills', '--claude', says='one target')
        self.assert_home_empty()

    def test_same_folder_twice_is_fine(self):
        self.ok('--codex', '--agents', '--skill', 'alpha')

    def test_project_needs_a_named_agent(self):
        self.rejected('--dir', 'x', '--project', says='--project')

    def test_unknown_skill_is_caught_before_anything_is_copied(self):
        self.rejected('--claude', '--skill', 'alpha', '--skill', 'nope', says='no such skill: nope')
        self.assert_home_empty()

    def test_names_that_are_paths(self):
        for name in ('.', '..', '../skills/alpha', 'alpha/', 'Alpha', '*', ''):
            self.rejected('--claude', '--skill', name, says='no such skill' if name else 'needs a value')
        self.assert_home_empty()

    def test_missing_values(self):
        for args in (['--dir'], ['--claude', '--skill'], ['--claude', '--group'], ['--dir', '--force']):
            self.rejected(*args, says='needs a value')

    def test_unknown_group(self):
        self.rejected('--claude', '--group', 'Core', says='bad --group: Core')
        self.rejected('--list', '--group', 'Core', says='bad --group: Core')

    def test_without_python_the_reason_is_given(self):
        tools = self.tmp / 'bin'
        tools.mkdir()
        for tool in ('bash', 'cat', 'cp', 'date', 'diff', 'dirname', 'env', 'mkdir', 'mktemp', 'mv', 'rm'):
            (tools / tool).symlink_to(shutil.which(tool))
        r = self.run_install('--claude', PATH=str(tools))
        self.assertEqual(r.returncode, 2)
        self.assertIn('--skill NAME works without python3', r.stderr)
        self.assertNotIn('unbound variable', r.stderr)
        self.assertNotIn('done:', r.stdout)
        self.ok('--claude', '--skill', 'alpha', PATH=str(tools))


class ConfigDirNote(InstallCase):
    def test_note_when_claude_reads_another_folder(self):
        other = self.tmp / 'work profile'
        out = self.ok('--claude', '--skill', 'alpha', CLAUDE_CONFIG_DIR=str(other))
        self.assertIn(f'--dir "{other}/skills"', out)
        self.assertTrue((self.skills / 'alpha').is_dir())
        self.assertFalse(other.exists())

    def test_no_note_when_it_is_the_same_folder(self):
        self.skills.mkdir(parents=True)
        profile = self.tmp / 'profile'
        profile.mkdir()
        (profile / 'skills').symlink_to(self.skills)
        for folder in (profile, self.home / '.claude'):
            out = self.ok('--claude', '--skill', 'alpha', CLAUDE_CONFIG_DIR=str(folder))
            self.assertNotIn('CLAUDE_CONFIG_DIR', out)

    def test_no_note_for_other_targets(self):
        for args in (['--codex'], ['--claude', '--project']):
            out = self.ok(*args, '--skill', 'alpha', CLAUDE_CONFIG_DIR=str(self.tmp / 'x'))
            self.assertNotIn('CLAUDE_CONFIG_DIR', out)


if __name__ == '__main__':
    unittest.main()
