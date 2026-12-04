"""Build Setup from placeholder archives to check the compilers, without the real release files.

Needs MinGW-w64, Cython 3.2 and internet access for the pinned Python downloads.
"""
import hashlib
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from package_installer import CORE_VERSION, LCP_ARCHIVE, LCP_SHA, ORDER


def placeholder(path, members):
    inventory = [{'path': name, 'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)} for name, data in members.items()]
    with zipfile.ZipFile(path, 'w') as archive:
        for name, data in members.items():
            archive.writestr(name, data)
        archive.writestr('INVENTORY.json', json.dumps(inventory))


class SetupBuild(unittest.TestCase):
    def test_builds_setup_from_placeholder_archives(self):
        releases = ROOT / 'build/releases' / CORE_VERSION
        releases.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as source, tempfile.TemporaryDirectory(dir=releases) as output:
            source = Path(source)
            placeholder(source / f'LibertyPatrol-{CORE_VERSION}.zip', {
                'plugins/LibertyPatrol/LibertyPatrol.ini': b'[Placeholder]\n',
                'LICENSE.txt': b'licence\n', 'CUSTOMISATION.txt': b'guide\n', 'CHANGELOG.txt': b'changes\n'})
            placeholder(source / 'LibertyPatrol-Runtime-0.6.zip', {'plugins/LibertyPatrol.asi': b'runtime'})
            for module in ORDER:
                placeholder(source / f'LibertyPatrol-{module}-0.1.zip', {f'plugins/LibertyPatrol/Modules/{module}/module.ini': b'[Module]\n'})
            # No LibertyCityPlates archive: public builds use its pinned hash.
            subprocess.run([sys.executable, str(ROOT / 'tools/package_installer.py'), '--source', str(source),
                            '--lcp', str(source / 'absent.zip'), '--output', output], check=True, stdout=subprocess.DEVNULL)
            with zipfile.ZipFile(Path(output) / f'LibertyPatrol-Setup-{CORE_VERSION}.zip') as archive:
                names = set(archive.namelist())
                for name in ('LibertyPatrol-Setup.exe', 'backend.pyd', 'discovery.pyd', 'deployment_transaction.pyd', 'prepare_lcp_artwork.pyd'):
                    self.assertEqual(archive.read('LibertyPatrol-Setup/' + name)[:2], b'MZ', name)
                self.assertNotIn('LibertyPatrol-Setup/payloads/' + LCP_ARCHIVE, names)
                self.assertIn('LibertyPatrol-Setup/runtime/Lib/site-packages/PIL/_imaging.cp314-win_amd64.pyd', names)
                self.assertIn('LibertyPatrol-Setup/runtime/Lib/site-packages/pillow-13.0.0.dist-info/licenses/LICENSE', names)
                for worker in ('backend', 'discovery', 'deployment_transaction', 'prepare_lcp_artwork'):
                    self.assertNotIn('LibertyPatrol-Setup/' + worker + '.py', names)
                self.assertIn(b'Lib/site-packages', archive.read('LibertyPatrol-Setup/runtime/python314._pth'))
                manifest = json.loads(archive.read('LibertyPatrol-Setup/setup-manifest.json'))
                self.assertEqual(manifest['coreVersion'], CORE_VERSION)
                self.assertEqual(manifest['runtimeVersion'], '0.6')
                self.assertIn('LibertyPatrol-Setup/payloads/LibertyPatrol-Runtime-0.6.zip', names)
                addon = next(c for c in manifest['components'] if c['id'] == 'lp.compat.libertycityplates')
                self.assertEqual(addon['sha256'], LCP_SHA)
                launcher = archive.getinfo('LibertyPatrol-Setup/install-linux.sh')
                self.assertTrue(launcher.external_attr >> 16 & stat.S_IXUSR)
                self.assertNotIn(b'\r\n', archive.read('LibertyPatrol-Setup/install-linux.sh'))
                inventory = json.loads(archive.read('LibertyPatrol-Setup/INSTALLER-INVENTORY.json'))
                for row in inventory:
                    data = archive.read('LibertyPatrol-Setup/' + row['path'])
                    self.assertEqual(hashlib.sha256(data).hexdigest(), row['sha256'], row['path'])


if __name__ == '__main__':
    unittest.main()
