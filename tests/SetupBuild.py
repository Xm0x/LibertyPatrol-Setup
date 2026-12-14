"""Build Setup from placeholder archives to check the compilers, without the real release files.

Needs MinGW-w64 gcc, Cython 3.2, the .NET SDK pinned in installer/wpf/global.json
and internet access for the pinned Python and .NET runtime downloads.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
# Optional Cython 3.2 executable when it is not on PATH.
CYTHON = os.environ.get('LP_CYTHON')
# Optional .NET SDK executable (name on PATH or path); default: package_installer.py's ~/.cache/lp-dotnet.
DOTNET = os.environ.get('LP_DOTNET')
sys.path.insert(0, str(ROOT / 'tools'))
from package_installer import CORE_VERSION, DOTNET_RUNTIME, LCP_ARCHIVE, LCP_SHA, ORDER, WORKERS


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
            command = [sys.executable, str(ROOT / 'tools/package_installer.py'), '--source', str(source),
                       '--lcp', str(source / 'absent.zip'), '--output', output]
            if CYTHON:
                command += ['--cython', CYTHON]
            if DOTNET:
                command += ['--dotnet', shutil.which(DOTNET) or DOTNET]
            subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
            with zipfile.ZipFile(Path(output) / f'LibertyPatrol-Setup-{CORE_VERSION}.zip') as archive:
                names = set(archive.namelist())
                for name in ('LibertyPatrol-Setup.exe', 'backend.pyd', 'discovery.pyd', 'deployment_transaction.pyd', 'prepare_lcp_artwork.pyd'):
                    self.assertEqual(archive.read('LibertyPatrol-Setup/' + name)[:2], b'MZ', name)
                self.assertFalse([n for n in names if n.count('/') == 1 and n.endswith(('.exe', '.pyd', '.sh'))
                                  and n.rsplit('/', 1)[1] not in ('LibertyPatrol-Setup.exe', 'install-linux.sh', *(w + '.pyd' for w, _ in WORKERS))])
                self.assertNotIn('LibertyPatrol-Setup/payloads/' + LCP_ARCHIVE, names)
                self.assertIn('LibertyPatrol-Setup/runtime/Lib/site-packages/PIL/_imaging.cp314-win_amd64.pyd', names)
                self.assertIn('LibertyPatrol-Setup/runtime/Lib/site-packages/pillow-13.0.0.dist-info/licenses/LICENSE', names)
                for worker, _ in WORKERS:
                    self.assertNotIn('LibertyPatrol-Setup/' + worker + '.py', names)
                self.assertIn(b'Lib/site-packages', archive.read('LibertyPatrol-Setup/runtime/python314._pth'))
                manifest = json.loads(archive.read('LibertyPatrol-Setup/setup-manifest.json'))
                self.assertEqual(manifest['coreVersion'], CORE_VERSION)
                self.assertEqual(manifest['runtimeVersion'], '0.6')
                self.assertIn('LibertyPatrol-Setup/payloads/LibertyPatrol-Runtime-0.6.zip', names)
                addon = next(c for c in manifest['components'] if c['id'] == 'lp.compat.libertycityplates')
                self.assertEqual(addon['sha256'], LCP_SHA)
                # Setup carries no vehicles and no knowledge of particular vehicle packs.
                self.assertNotIn('vehicles', manifest)
                self.assertEqual({n for n in names if n.startswith('LibertyPatrol-Setup/payloads/')},
                                 {'LibertyPatrol-Setup/payloads/' + c['file'] for c in [manifest['runtime'], *manifest['components']] if not c['additional']})
                self.assertFalse([n for n in names if '/recipes/' in n or n.endswith(('.wft', '.wtd', '.img'))])
                launcher = archive.getinfo('LibertyPatrol-Setup/install-linux.sh')
                self.assertTrue(launcher.external_attr >> 16 & stat.S_IXUSR)
                self.assertNotIn(b'\r\n', archive.read(launcher))
                self.assertIn(b'\nPROGRAM=LibertyPatrol-Setup.exe\n', archive.read(launcher))
                # Setup checks its worker files' hashes (Generated.HostFiles, C# string literals stored as UTF-16).
                program = archive.read('LibertyPatrol-Setup/LibertyPatrol-Setup.exe')
                self.assertIn(hashlib.sha256(archive.read('LibertyPatrol-Setup/backend.pyd')).hexdigest().encode('utf-16-le'), program)
                # Setup starts on the bundled .NET runtime.
                self.assertIn('LibertyPatrol-Setup/runtime/dotnet/host/fxr/' + DOTNET_RUNTIME + '/hostfxr.dll', names)
                self.assertIn('LibertyPatrol-Setup/runtime/dotnet/shared/Microsoft.WindowsDesktop.App/' + DOTNET_RUNTIME + '/PresentationFramework.dll', names)
                self.assertIn('LibertyPatrol-Setup/runtime/Barlow-OFL.txt', names)
                self.assertFalse([n for n in names if n.count('/') == 1 and n.endswith('.dll')])
                inventory = json.loads(archive.read('LibertyPatrol-Setup/INSTALLER-INVENTORY.json'))
                for row in inventory:
                    data = archive.read('LibertyPatrol-Setup/' + row['path'])
                    self.assertEqual(hashlib.sha256(data).hexdigest(), row['sha256'], row['path'])


if __name__ == '__main__':
    unittest.main()
