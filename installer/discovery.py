"""Find GTA IV installations from Steam, Rockstar and registry records without scanning drives or writing anything."""
import os
from pathlib import Path, PureWindowsPath
import re


def vdf(text):
 """Parse Steam's KeyValues text (libraryfolders.vdf, appmanifest_*.acf), old and new layouts."""
 tokens=[]
 pattern=re.compile(r'\s+|//[^\n]*|"((?:\\.|[^"\\])*)"|([{}])')
 at=0
 while at<len(text):
  match=pattern.match(text,at)
  if not match:raise ValueError('Invalid Steam metadata')
  at=match.end()
  if match[1] is not None:tokens.append(re.sub(r'\\(["\\])',r'\1',match[1]))
  elif match[2]:tokens.append(match[2])
  if len(tokens)>65536:raise ValueError('Steam metadata is too large')
 def block(index,depth):
  if depth>32:raise ValueError('Steam metadata is too deep')
  result={}
  while index<len(tokens) and tokens[index]!='}':
   key=tokens[index];index+=1
   if key=='{' or index==len(tokens) or tokens[index]=='}':raise ValueError('Incomplete Steam metadata')
   if tokens[index]=='{':
    value,index=block(index+1,depth+1)
    if index==len(tokens) or tokens[index]!='}':raise ValueError('Unclosed Steam metadata')
    index+=1
   else:value=tokens[index];index+=1
   result[key.casefold()]=value
  return result,index
 result,index=block(0,0)
 if index!=len(tokens):raise ValueError('Unexpected Steam metadata closing brace')
 return result


def metadata(path):
 try:
  with path.open('rb') as source:raw=source.read(1024*1024+1)
  if len(raw)>1024*1024:return {}
  return vdf(raw.decode('utf-8-sig'))
 except (OSError,UnicodeError,ValueError):return {}


def host_path(value):
 # Under Wine, the Linux path /home/x is reachable as Z:\home\x.
 if os.name=='nt' and value.startswith('/'):
  value='Z:'+value.replace('/','\\')
 return Path(os.path.expandvars(value))


def steam_games(roots):
 libraries=[];seen=set()
 for root in roots:
  libraries.append(root)
  for name in ('steamapps/libraryfolders.vdf','config/libraryfolders.vdf'):
   folders=metadata(root/name).get('libraryfolders',{})
   if not isinstance(folders,dict):continue
   for key,value in folders.items():
    if not key.isdecimal():continue
    path=value.get('path') if isinstance(value,dict) else value
    if isinstance(path,str) and path:libraries.append(host_path(path))
 for library in libraries:
  identity=str(library).casefold()
  if identity in seen:continue
  seen.add(identity)
  app=metadata(library/'steamapps/appmanifest_12210.acf').get('appstate',{})
  if not isinstance(app,dict) or app.get('appid')!='12210':continue
  directory=app.get('installdir')
  if not isinstance(directory,str) or not directory or directory in ('.','..'):continue
  # installdir has to be a plain folder name under steamapps/common.
  if PureWindowsPath(directory).name!=directory or '/' in directory or '\\' in directory or ':' in directory:continue
  yield library/'steamapps/common'/directory


def registry_locations():
 if os.name!='nt':return [],[]
 import winreg
 steam=[];games=[]
 views=(winreg.KEY_WOW64_32KEY,winreg.KEY_WOW64_64KEY)
 direct=(
  (r'SOFTWARE\Valve\Steam',('SteamPath','InstallPath'),steam),
  (r'SOFTWARE\Rockstar Games\Grand Theft Auto IV',('InstallFolder','InstallLocation'),games),
  (r'SOFTWARE\Rockstar Games\Grand Theft Auto IV Complete Edition',('InstallFolder','InstallLocation'),games),
 )
 for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
  for view in views:
   for name,values,target in direct:
    try:
     with winreg.OpenKey(hive,name,0,winreg.KEY_READ|view) as key:
      for value in values:
       try:
        path=winreg.QueryValueEx(key,value)[0]
        if isinstance(path,str) and path:target.append(host_path(path))
       except OSError:pass
    except OSError:pass
   try:
    with winreg.OpenKey(hive,r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall',0,winreg.KEY_READ|view) as uninstall:
     for index in range(winreg.QueryInfoKey(uninstall)[0]):
      try:
       with winreg.OpenKey(uninstall,winreg.EnumKey(uninstall,index)) as key:
        title=winreg.QueryValueEx(key,'DisplayName')[0]
        if not isinstance(title,str) or not re.search(r'\b(?:Grand Theft Auto IV|GTA IV)\b',title,re.I):continue
        path=winreg.QueryValueEx(key,'InstallLocation')[0]
        if isinstance(path,str) and path:games.append(host_path(path))
      except OSError:pass
   except OSError:pass
 return steam,games


def find_installations(steam_roots=None,game_roots=None):
 if steam_roots is None or game_roots is None:
  registered_steam,registered_games=registry_locations()
  if steam_roots is None:
   steam_roots=registered_steam
   steam_roots.extend(host_path(p) for p in os.environ.get('LP_SETUP_STEAM_ROOTS','').splitlines() if p)
   for name in ('PROGRAMFILES(X86)','PROGRAMFILES','PROGRAMW6432'):
    if os.environ.get(name):steam_roots.append(Path(os.environ[name])/'Steam')
  if game_roots is None:
   game_roots=registered_games
   for name in ('PROGRAMFILES(X86)','PROGRAMFILES','PROGRAMW6432'):
    if os.environ.get(name):
     game_roots.append(Path(os.environ[name])/'Rockstar Games/Grand Theft Auto IV')
     game_roots.append(Path(os.environ[name])/'Rockstar Games/Grand Theft Auto IV Complete Edition')
 result=[];seen=set()
 for root in [*game_roots,*steam_games(steam_roots)]:
  for candidate in (root,root/'GTAIV'):
   try:
    if not (candidate/'GTAIV.exe').is_file():continue
    candidate=candidate.resolve()
   except OSError:continue
   path=str(candidate)
   if '\n' in path or '\r' in path or path.casefold() in seen:continue
   seen.add(path.casefold());result.append(path)
 return result
