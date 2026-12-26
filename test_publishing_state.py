"""Exercise the actual workflow helper using local Git repositories only."""
from pathlib import Path
import json
import os
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent / '.github/scripts/save-publishing-state.sh'


def git(cwd, *args):
    return subprocess.run(['git', *args], cwd=cwd, check=True, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.strip()


class PublishingStateTests(unittest.TestCase):
    def test_saves_only_registry_after_remote_main_advances_leaving_artifacts_intact(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            remote, checkout, concurrent = root/'remote.git', root/'checkout', root/'concurrent'
            git(root, 'init', '--bare', '--initial-branch=main', str(remote))
            git(root, 'clone', str(remote), str(checkout))
            git(checkout, 'config', 'user.email', 'fixture@example.invalid')
            git(checkout, 'config', 'user.name', 'Fixture')
            (checkout/'render.txt').write_text('original render fixture')
            (checkout/'registry.json').write_text('{}')
            git(checkout, 'add', '.')
            git(checkout, 'commit', '-m', 'initial')
            git(checkout, 'push', 'origin', 'main')
            git(root, 'clone', str(remote), str(concurrent))
            git(concurrent, 'config', 'user.email', 'fixture@example.invalid')
            git(concurrent, 'config', 'user.name', 'Fixture')
            (concurrent/'other.json').write_text('{"other":true}')
            git(concurrent, 'add', 'other.json')
            git(concurrent, 'commit', '-m', 'concurrent state')
            git(concurrent, 'push', 'origin', 'main')
            (checkout/'registry.json').write_text('{"match":"published"}')
            (checkout/'render.txt').write_text('generated tracked artifact')
            (checkout/'output.txt').write_text('generated untracked artifact')
            subprocess.run(['bash',str(SCRIPT),'registry.json','save fixture'], cwd=checkout, check=True,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.assertEqual(git(remote,'show','main:registry.json'),'{"match":"published"}')
            self.assertEqual(git(remote,'show','main:render.txt'),'original render fixture')
            self.assertEqual(git(remote,'show','main:other.json'),'{"other":true}')
            self.assertEqual((checkout/'render.txt').read_text(),'generated tracked artifact')
            self.assertEqual((checkout/'output.txt').read_text(),'generated untracked artifact')
            self.assertEqual((checkout/'registry.json').read_text(),'{"match":"published"}')


if __name__ == '__main__':
    unittest.main()
