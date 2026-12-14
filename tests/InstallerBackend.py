"""Tests for backend.py: merging game data files, module settings, path checks and backups."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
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
 def test_weapon_entries_merge_once_and_replace_whole_lines(self):
  def entry(kind,clip):return b'<weapon type="EPISODIC_%d">\n\t<data clipsize="%d"/>\n\t<assets model="w_lp_taser"/>\n</weapon>\n'%(kind,clip)
  def supplied(clip):return b'<weaponinfo>\n'+entry(23,clip)+entry(24,clip)+b'</weaponinfo>\n'
  original=b'\xef\xbb\xbf<weaponinfo>\r\n\t<weapon type="PISTOL"><assets model="w_glock"/></weapon>\r\n\t\r\n</weaponinfo>\r\n'
  merged=backend.merge_weapons(original,supplied(1))
  self.assertIn(b'<weapon type="PISTOL"><assets model="w_glock"/></weapon>\r\n',merged)
  self.assertEqual(merged.count(b'EPISODIC_23'),1)
  # A repeated install must leave the file byte-for-byte alone, not add a line each time.
  self.assertEqual(backend.merge_weapons(merged,supplied(1)),merged)
  updated=backend.merge_weapons(merged,supplied(2))
  self.assertNotIn(b'clipsize="1"',updated)
  self.assertEqual(updated.count(b'clipsize="2"'),2)
  self.assertEqual(updated.count(b'\r\n'),merged.count(b'\r\n'))
  with self.assertRaises(ValueError):
   backend.merge_weapons(b'<weaponinfo>\n<weapon type="EPISODIC_23"><assets model="w_other"/></weapon>\n</weaponinfo>\n',supplied(1))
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
 def test_settings_keep_or_reset_and_preview_rows(self):
  original=b'[Radio]\r\nAmbientChatter=0 ; quiet\r\nCustom=7\r\n[Old]\r\nKeep=1\r\n'
  supplied=b'[Radio]\nAmbientChatter=1\nVolume=80\n[New]\nFlag=yes\n'
  kept=backend.merge_ini(original,supplied)
  self.assertIn(b'AmbientChatter=0 ; quiet\r\n',kept)
  self.assertIn(b'Volume=80\r\n',kept)
  self.assertIn(b'[New]\r\nFlag=yes\r\n',kept)
  reset=backend.merge_ini(original,supplied,reset=True)
  self.assertIn(b'[Radio]\r\nAmbientChatter=1\r\nCustom=7\r\nVolume=80\r\n',reset)
  self.assertIn(b'[Old]\r\nKeep=1\r\n',reset)
  self.assertEqual(backend.merge_ini(reset,supplied,reset=True),reset)
  changes=backend.ini_changes(original,supplied)
  self.assertEqual(changes,[('Radio','AmbientChatter','0 ; quiet','1'),('Radio','Volume',None,'80'),('New','Flag',None,'yes')])
  self.assertEqual(backend.ini_changes(reset,supplied),[])
  rows=[(backend.PREFIX+'Radio.ini',*row) for row in changes]
  self.assertEqual(backend.preview_text(rows).split('\n'),['~\tRadio.ini\tRadio\tAmbientChatter\t0 ; quiet\t1','+\tRadio.ini\tRadio\tVolume\t\t80','+\tRadio.ini\tNew\tFlag\t\tyes'])
  self.assertEqual(backend.preview_text(rows,limit=60).split('\n')[-1],'!\t2')
 def test_lowercase_keys_respelled_and_sites_never_reset(self):
  supplied=b'[Radio]\nAmbientChatter=1\nVolume=80\n'
  merged=backend.merge_ini(b'[Radio]\nambientchatter=0\n',supplied)
  self.assertEqual(merged,b'[Radio]\nAmbientChatter=0\nVolume=80\n')
  # A correctly spelled line already present must not be duplicated by respelling the old one.
  both=b'[Radio]\nvolume=5\nVolume=7\nAmbientChatter=1\n'
  self.assertEqual(backend.merge_ini(both,supplied),both)
  self.assertTrue(backend.resettable(backend.PREFIX+'Behaviour.ini'))
  self.assertFalse(backend.resettable(backend.PREFIX+'Sites/LibertyCity.ini'))
  self.assertFalse(backend.resettable(backend.PREFIX+'Zones/city.ini'))
  self.assertEqual(backend.ini_changes(b'[Radio]\nAmbientChatter=0\n',supplied,values=False),[('Radio','Volume',None,'80')])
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

 def test_install_refused_while_another_program_holds_the_game_folder(self):
  with tempfile.TemporaryDirectory() as temporary:
   root=Path(temporary)
   holder=subprocess.Popen([sys.executable,'-c','import sys,time;sys.path.insert(0,sys.argv[1]);from deployment_transaction import game_lock\n'
    'with game_lock(sys.argv[2]):\n print("held",flush=True);time.sleep(60)',str(ROOT/'tools'),str(root)],stdout=subprocess.PIPE,text=True)
   try:
    self.assertEqual(holder.stdout.readline().strip(),'held')
    planned=[]
    with patch.object(backend,'manifest',lambda:{'components':[]}),patch.object(backend,'check_game',lambda game:root),\
         patch.object(backend,'plan',lambda *a,**k:planned.append(a) or {'plugins/LibertyPatrol.asi':b'new'}):
     with self.assertRaisesRegex(ValueError,'Another Liberty Patrol program is changing this game folder'):
      backend.install(root,[],'')
     self.assertEqual(planned,[])
     self.assertEqual([p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()],['plugins/LibertyPatrol/Backups/.lock'])
     # The lock goes with its holder, even when the holder is killed.
     holder.kill();holder.wait()
     backend.install(root,[],'')
    self.assertEqual(len(planned),1)
    self.assertEqual((root/'plugins/LibertyPatrol.asi').read_bytes(),b'new')
   finally:
    holder.kill();holder.wait();holder.stdout.close()

if __name__=='__main__':unittest.main()
