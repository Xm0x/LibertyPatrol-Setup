"""Tests for backend.py: merging game data files, module settings, path checks and backups."""
from pathlib import Path
import sys
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'installer'))
sys.path.insert(0,str(ROOT/'tools'))
import backend

class InstallerBackend(unittest.TestCase):
 def test_owned_rows_preserve_foreign_bytes_and_idempotence(self):
  original=b'# user comment\r\nadmiral, CUSTOM, untouched\r\nend\r\n'
  supplied=b'admiral, STOCK\nlp_test, LP_TEST, owned\nend\n'
  merged=backend.merge_rows(original,supplied)
  self.assertIn(b'admiral, CUSTOM, untouched\r\n',merged)
  self.assertIn(b'lp_test, LP_TEST, owned',merged)
  self.assertEqual(backend.merge_rows(merged,supplied),merged)
  with self.assertRaises(ValueError):backend.merge_rows(b'lp_test, CUSTOM\n',supplied)
 def test_loadlist_keeps_user_entries_and_equipment_before_fleet(self):
  original=b'IDE common:/data/user.ide\r\nIPL platform:/maps/custom.ipl\r\n'
  supplied=b'IDE common:/data/libertypatrol-equipment.ide\nIDE common:/data/libertypatrol-fleet.ide\n'
  merged=backend.merge_loadlist(original,supplied)
  self.assertIn(b'IDE common:/data/user.ide\r\n',merged)
  self.assertLess(merged.index(b'libertypatrol-equipment'),merged.index(b'libertypatrol-fleet'))
  self.assertLess(merged.index(b'libertypatrol-fleet'),merged.index(b'IPL platform'))
  self.assertEqual(backend.merge_loadlist(merged,supplied),merged)
 def test_destination_confines_case_and_reparse_paths(self):
  with tempfile.TemporaryDirectory() as temporary:
   root=Path(temporary)/'Game';root.mkdir()
   for name in ('../escape','update/../outside','plugins/LibertyPatrol/Data/records.dat','plugins/x:stream','update/CON','update/x.','update/x\\escape'):
    with self.assertRaises(ValueError):backend.destination(root,name)
   outside=Path(temporary)/'outside';outside.mkdir()
   (root/'plugins').symlink_to(outside,target_is_directory=True)
   with self.assertRaises(ValueError):backend.destination(root,'plugins/test.asi')

 def test_module_selection_does_not_edit_other_sections(self):
  original=b'[Other]\r\nDisabled=keep-this\r\n[Modules]\r\nDisabled=custom.addon,lp.patrol\r\n[Providers]\r\nSelected=other:custom.provider\r\n'
  result=backend.module_settings(original,{'lp.patrol'},{'lp.patrol','lp.records'})
  self.assertIn(b'[Other]\r\nDisabled=keep-this\r\n',result)
  self.assertIn(b'[Modules]\r\nDisabled=custom.addon,lp.records\r\n',result)
  self.assertIn(b'Selected=other:custom.provider\r\n',result)
 def test_retired_emergency_style_preserves_other_configuration_bytes(self):
  prefix=b'\xef\xbb\xbf; owner notes\r\n[Radio]\r\nAmbientChatter=0\r\n'
  suffix=b'[PursuitDriving]\r\nMaximumSpeed=32\r\n'
  original=prefix+b'[PoliceDriving]\r\n; old opt-in\r\nAmbulanceStyle=1\r\n\r\n'+suffix
  self.assertEqual(backend.retire_emergency_style(original),prefix+suffix)
  custom=prefix+b'[PoliceDriving]\r\nAmbulanceStyle=0\r\nCustomFlag=keep\r\n'+suffix
  expected=prefix+b'[PoliceDriving]\r\nCustomFlag=keep\r\n'+suffix
  self.assertEqual(backend.retire_emergency_style(custom),expected)
  self.assertEqual(backend.retire_emergency_style(expected),expected)
  self.assertEqual(backend.retire_emergency_style(b'\xef\xbb\xbf[PoliceDriving]\r\nAmbulanceStyle=1\r\n'+suffix),b'\xef\xbb\xbf'+suffix)
 def test_backup_directory_cannot_redirect_originals(self):
  with tempfile.TemporaryDirectory() as temporary:
   root=Path(temporary)/'Game';original=root/'plugins/LibertyPatrol.asi'
   original.parent.mkdir(parents=True);original.write_bytes(b'old')
   config=root/'plugins/LibertyPatrol';config.mkdir()
   outside=Path(temporary)/'outside';outside.mkdir()
   (config/'Backups').symlink_to(outside,target_is_directory=True)
   with self.assertRaises(ValueError):
    backend.install_files(root,{'plugins/LibertyPatrol.asi':b'new'})
   self.assertEqual(original.read_bytes(),b'old')
   self.assertEqual(list(outside.iterdir()),[])

if __name__=='__main__':unittest.main()
