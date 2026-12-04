"""Fast worker/runtime packaging checks; no downloads or compiler invocation."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'installer')]
import package_installer as setup
try:
    import export_setup_source as source_export
except ModuleNotFoundError:  # The public Setup repository has no exporter.
    source_export = None


class SetupWorkers(unittest.TestCase):
    def test_hash_pinned_pillow_runtime_and_licence_are_vendored(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            wheel = root / setup.PILLOW_WHEEL
            with zipfile.ZipFile(wheel, 'w') as archive:
                archive.writestr('PIL/Image.py', b'# third-party module\n')
                archive.writestr('PIL/_imaging.cp314-win_amd64.pyd', b'MZ fixture')
                archive.writestr('pillow-13.0.0.dist-info/licenses/LICENSE', b'fixture licence\n')
            with patch.object(setup, 'PILLOW_SHA', setup.digest(wheel)):
                setup.vendor_pillow(root / 'stage', root)
            site = root / 'stage/runtime/Lib/site-packages'
            self.assertEqual((site / 'PIL/_imaging.cp314-win_amd64.pyd').read_bytes(), b'MZ fixture')
            self.assertEqual((site / 'pillow-13.0.0.dist-info/licenses/LICENSE').read_bytes(), b'fixture licence\n')
            wheel.write_bytes(b'corrupt cached wheel')
            with self.assertRaisesRegex(ValueError, 'hash mismatch'):
                setup.vendor_pillow(root / 'second-stage', root)
            self.assertFalse((root / 'second-stage').exists())

    @unittest.skipIf(source_export is None, 'the source exporter exists only in the main project')
    def test_worker_sources_and_artwork_regressions_survive_source_export(self):
        exported = source_export.wanted()
        for name, relative in setup.WORKERS:
            self.assertIn(relative, exported)
            self.assertTrue(exported[relative].is_file())
        for relative in ('tests/InstallerLcpArtwork.py', 'tests/LcpArtworkFixture.py', 'tests/SetupWorkers.py'):
            self.assertIn(relative, exported)
        # The Setup repository may carry its own README art; project assets,
        # the Hub and build outputs must never be copied out.
        private = tuple(ROOT / name for name in ('assets', 'web', 'build'))
        self.assertFalse(any(source.resolve().is_relative_to(directory) for source in exported.values()
                             for directory in private))
        self.assertFalse(any(name.endswith(('.zip', '.whl')) for name in exported))

    def test_wheel_paths_cannot_escape_runtime(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            wheel = root / setup.PILLOW_WHEEL
            with zipfile.ZipFile(wheel, 'w') as archive:
                archive.writestr('../outside', b'escape')
            with patch.object(setup, 'PILLOW_SHA', setup.digest(wheel)):
                with self.assertRaisesRegex(ValueError, 'Unsafe Pillow'):
                    setup.vendor_pillow(root / 'stage', root)
            self.assertFalse((root / 'outside').exists())


if __name__ == '__main__':
    unittest.main()
