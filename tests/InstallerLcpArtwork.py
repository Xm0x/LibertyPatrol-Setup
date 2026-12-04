"""Exercise authorized Setup planning and real DDS extraction without a game."""
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'installer'), str(ROOT / 'tools'), str(ROOT / 'tests')]
import backend
from prepare_lcp_artwork import export, render
from LcpArtworkFixture import wtd
from PIL import Image

LCP = 'lp.compat.libertycityplates'
ART = backend.PREFIX + 'Assets/UI/plates/lcp/'


def archive():
    data = b'[Module]\nID=' + LCP.encode() + b'\n'
    name = backend.PREFIX + 'Modules/' + LCP + '/module.ini'
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as package:
        package.writestr(name, data)
        package.writestr('inventory.json', json.dumps([{'path': name, 'bytes': len(data), 'sha256': backend.sha(data)}]))
    return out.getvalue()


class InstallerLcpArtwork(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.game = self.root / 'game'
        self.game.mkdir()
        self.setup = self.root / 'setup'
        (self.setup / 'defaults').mkdir(parents=True)
        defaults = b'[Hud]\nPlatePhotographs=0\n'
        (self.setup / 'defaults/LibertyPatrol.ini').write_bytes(defaults)
        self.payload = archive()
        self.packages = {'runtime': {'file': 'runtime.zip', 'sha256': '0' * 64}, 'defaultsSha256': backend.sha(defaults),
                         'components': [{'id': 'lp.patrol', 'required': [], 'file': 'patrol.zip', 'sha256': '0' * 64},
                                        {'id': LCP, 'required': ['lp.patrol'], 'additional': True, 'file': 'lcp.zip', 'sha256': backend.sha(self.payload)}]}
        self.selected = ['lp.patrol', LCP]
        for p in (patch.object(backend, 'ROOT', self.setup), patch.object(backend, 'read_archive', return_value={}),
                  patch.object(backend, 'LCP_ASI_SHA', backend.sha(b'supported fixture ASI'))):
            p.start()
            self.addCleanup(p.stop)
        self.put('plugins/LibertyCityPlates.asi', b'supported fixture ASI')

    def put(self, name, data):
        p = self.game / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        return p

    def plan(self, payload=True):
        return backend.plan(self.game, self.selected, self.packages, {LCP: self.payload} if payload else None)

    def test_extracts_standard_and_fusion_layouts_without_writing_during_plan(self):
        for name in ('update/pc/textures/libertycityplates.wtd', 'pc/textures/libertycityplates.wtd',
                     'update/LibertyCityPlates/pc/textures/libertycityplates.wtd'):
            with self.subTest(name=name):
                source = self.put(name, wtd())
                files = self.plan()
                images = {n: b for n, b in files.items() if n.startswith(ART)}
                self.assertEqual(len(images), 25)
                with Image.open(io.BytesIO(images[ART + 'plate17.png'])) as face:
                    self.assertEqual(face.getpixel((64, 32)), (255, 0, 0, 255))
                    self.assertEqual(face.getpixel((0, 0))[3], 0)
                with Image.open(io.BytesIO(images[ART + 'letters4.png'])) as font:
                    self.assertEqual(font.size, (1024, 512))
                    self.assertEqual(font.getpixel((0, 0))[3], 255)
                self.assertFalse(any((self.game / ART).glob('*.png')))
                backend.install_files(self.game, images)
                self.assertEqual(self.plan().keys() & images.keys(), set())
                for n in images:
                    (self.game / n).unlink()
                source.unlink()

    def test_partial_custom_artwork_and_settings_are_preserved(self):
        self.put('update/LibertyCityPlates/pc/textures/libertycityplates.wtd', wtd())
        custom = io.BytesIO()
        Image.new('RGBA', (128, 64), (12, 34, 56, 255)).save(custom, format='PNG')
        path = self.put(ART + 'plate17.png', custom.getvalue())
        config = self.put(backend.PREFIX + 'LibertyPatrol.ini', b'; owner\r\n[Hud]\r\nPlatePhotographs=1\r\n')
        before = config.read_bytes()
        files = self.plan()
        self.assertNotIn(ART + 'plate17.png', files)
        self.assertEqual(sum(n.startswith(ART) for n in files), 24)
        backend.install_files(self.game, files)
        self.assertEqual(path.read_bytes(), custom.getvalue())
        self.assertEqual(config.read_bytes(), before)

    def test_complete_existing_artwork_needs_no_dictionary(self):
        source = self.put('update/pc/textures/libertycityplates.wtd', wtd())
        images = {n: b for n, b in self.plan().items() if n.startswith(ART)}
        backend.install_files(self.game, images)
        source.unlink()
        self.assertFalse(any(n.startswith(ART) for n in self.plan()))

    def test_missing_and_partial_dictionaries_refuse_before_install(self):
        with self.assertRaisesRegex(ValueError, 'texture dictionary'):
            self.plan()
        for data in (wtd(missing='plate19_d'), wtd(empty_font=True), b'not a WTD'):
            self.put('update/pc/textures/libertycityplates.wtd', data)
            with self.assertRaises(ValueError):
                self.plan()
            self.assertFalse((self.game / ART).exists())
            self.assertFalse((self.game / backend.PREFIX / 'Backups').exists())

    def test_incompatible_absent_or_unauthorized_addon_never_extracts(self):
        with patch.object(backend, 'lcp_artwork', side_effect=AssertionError('must not extract')):
            with self.assertRaisesRegex(ValueError, 'authorized'):
                self.plan(payload=False)
            asi = self.game / 'plugins/LibertyCityPlates.asi'
            asi.write_bytes(b'wrong image')
            with self.assertRaisesRegex(ValueError, '1.2.6.4b'):
                self.plan()
            asi.unlink()
            with self.assertRaisesRegex(ValueError, '1.2.6.4b'):
                self.plan()
            self.selected = ['lp.patrol']
            self.assertFalse(any(n.startswith(ART) for n in self.plan()))

    def test_root_asi_and_duplicate_texture_sources(self):
        (self.game / 'plugins/LibertyCityPlates.asi').unlink()
        self.put('LibertyCityPlates.asi', b'supported fixture ASI')
        self.put('pc/textures/libertycityplates.wtd', wtd())
        override = self.put('update/LCP/pc/textures/libertycityplates.wtd', wtd())
        self.assertEqual(sum(n.startswith(ART) for n in self.plan()), 25)
        override.write_bytes(wtd(colour=0x07e0))
        with self.assertRaisesRegex(ValueError, 'different.*texture dictionar'):
            self.plan()

    def test_invalid_or_linked_custom_artwork_is_not_replaced(self):
        self.put('update/pc/textures/libertycityplates.wtd', wtd())
        custom = self.put(ART + 'plate0.png', b'owner bytes, not PNG')
        with self.assertRaisesRegex(ValueError, 'plate0.png'):
            self.plan()
        self.assertEqual(custom.read_bytes(), b'owner bytes, not PNG')
        custom.unlink()
        custom.symlink_to(self.game / 'update/pc/textures/libertycityplates.wtd')
        with self.assertRaisesRegex(ValueError, 'Linked/reparse'):
            self.plan()

    def test_manual_export_requires_explicit_replacement_and_is_atomic_on_decode_error(self):
        source = self.put('update/pc/textures/libertycityplates.wtd', wtd())
        output = self.root / 'manual'
        export(source, output)
        custom = output / 'plate0.png'
        custom.write_bytes(b'owner custom')
        with self.assertRaises(FileExistsError):
            export(source, output)
        self.assertEqual(custom.read_bytes(), b'owner custom')
        export(source, output, replace=True)
        self.assertTrue(custom.read_bytes().startswith(b'\x89PNG'))
        source.write_bytes(wtd(empty_font=True))
        with self.assertRaises(ValueError):
            export(source, self.root / 'invalid')
        self.assertFalse((self.root / 'invalid').exists())


if __name__ == '__main__':
    unittest.main()
