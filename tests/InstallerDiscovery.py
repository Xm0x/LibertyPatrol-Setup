"""Tests for discovery.py against fake Steam and Rockstar folders."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'installer'))
from discovery import find_installations, vdf


class InstallerDiscovery(unittest.TestCase):
 def game(self,root,nested=False):
  target=root/'GTAIV' if nested else root
  target.mkdir(parents=True,exist_ok=True)
  (target/'GTAIV.exe').write_bytes(b'fixture executable')
  return str(target.resolve())

 def manifest(self,library,directory,appid='12210'):
  path=library/'steamapps/appmanifest_12210.acf'
  path.parent.mkdir(parents=True,exist_ok=True)
  path.write_text('"AppState" { "appid" '+json.dumps(appid)+' "installdir" '+json.dumps(directory)+' }')

 def test_secondary_library_nested_game_and_duplicate_launcher_records(self):
  with tempfile.TemporaryDirectory() as temporary:
   root=Path(temporary);steam=root/'Steam';library=root/'Games on another drive'
   self.manifest(library,'Grand Theft Auto IV')
   game=self.game(library/'steamapps/common/Grand Theft Auto IV',True)
   (steam/'steamapps').mkdir(parents=True)
   (steam/'steamapps/libraryfolders.vdf').write_text('"libraryfolders" { "0" { "path" '+json.dumps(str(steam))+' } "1" { "path" '+json.dumps(str(library))+' "apps" { "12210" "42" } } }')
   self.assertEqual(find_installations([steam],[Path(game),Path(game)]),[game])

 def test_legacy_library_map_and_rockstar_root_are_both_listed(self):
  with tempfile.TemporaryDirectory() as temporary:
   root=Path(temporary);steam=root/'Steam';library=root/'Other Library'
   self.manifest(library,'Grand Theft Auto IV')
   steam_game=self.game(library/'steamapps/common/Grand Theft Auto IV')
   rockstar_game=self.game(root/'Rockstar/Grand Theft Auto IV',True)
   (steam/'config').mkdir(parents=True)
   (steam/'config/libraryfolders.vdf').write_text('"LibraryFolders" { "TimeNextStatsReport" "0" "1" '+json.dumps(str(library))+' }')
   self.assertEqual(find_installations([steam],[root/'Rockstar/Grand Theft Auto IV']),[rockstar_game,steam_game])

 def test_missing_executables_foreign_app_and_escaped_paths_are_omitted(self):
  with tempfile.TemporaryDirectory() as temporary:
   root=Path(temporary);library=root/'Steam'
   self.game(root/'outside')
   for directory,appid in [('Missing Game','12210'),('../../outside','12210'),('C:\\outside','12210'),('Other Game','271590')]:
    self.manifest(library,directory,appid)
    self.assertEqual(find_installations([library],[]),[])

 def test_broken_metadata_does_not_hide_direct_installations(self):
  with tempfile.TemporaryDirectory() as temporary:
   root=Path(temporary);steam=root/'Steam'
   (steam/'steamapps').mkdir(parents=True)
   (steam/'steamapps/libraryfolders.vdf').write_text('"libraryfolders" { "0" { "path" "unfinished"')
   game=self.game(root/'Rockstar')
   self.assertEqual(find_installations([steam],[root/'Rockstar']),[game])

 def test_windows_escapes_unicode_comments_and_depth_limit(self):
  data=vdf('// Steam metadata\n"libraryfolders" { "1" { "path" "D:\\\\Játékok\\\\Steam" } }')
  self.assertEqual(data['libraryfolders']['1']['path'],'D:\\Játékok\\Steam')
  with self.assertRaises(ValueError):vdf('"a" {'*34+'"b" "c"'+'}'*34)


if __name__=='__main__':unittest.main()
