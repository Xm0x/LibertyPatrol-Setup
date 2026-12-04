#!/usr/bin/env python3
"""Build the native setup wizard and one ZIP for Windows and Linux through Wine."""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'installer'))
from module_requirements import REQUIRES
from backend import DOWNLOAD_BASE_URL, read_archive

PYTHON_URL='https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip'
PYTHON_SHA='90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159'
PYTHON_DEVEL_URL='https://www.nuget.org/api/v2/package/python/3.14.0'
PYTHON_DEVEL_SHA='620fb3527428fb354f093b0b8b634dfb8e3023115df68608fba7e91db69b4f4d'
PILLOW_WHEEL='pillow-13.0.0-cp314-cp314-win_amd64.whl'
PILLOW_URL='https://files.pythonhosted.org/packages/50/e2/7ad17747517e4c813dca78257d6bb593466f8231baf1384bc98d92745edb/'+PILLOW_WHEEL
# PyPI JSON: https://pypi.org/pypi/Pillow/13.0.0/json
PILLOW_SHA='f7cbb7a64e7ec664775195e4f81923bc8a93d9451b963f844e59118f63147a7a'
WORKERS=(('backend','installer/backend.py'),('discovery','installer/discovery.py'),
         ('deployment_transaction','tools/deployment_transaction.py'),
         ('prepare_lcp_artwork','tools/prepare_lcp_artwork.py'))
LABELS={
 'lp.cevls':'CEVLS: lights and sirens','lp.patrol':'Patrol and vehicle configuration',
 'lp.records':'Records: identities and reports','lp.encounters':'Encounters: stops and custody',
 'lp.progression':'Progression: career and ranks','lp.mdt':'MDT computer',
 'lp.radar':'Radar and ALPR','lp.driving':'Pursuit driving',
 'lp.dispatch':'Dispatch, partners and backup','lp.services':'EMS, fire, coroner and recovery',
 'lp.callouts':'Callouts and authored sites',
}
ORDER=('lp.patrol','lp.records','lp.encounters','lp.driving','lp.dispatch','lp.services','lp.callouts','lp.cevls','lp.progression','lp.mdt','lp.radar')
CORE_VERSION='0.6.2'
RUNTIME_VERSION='0.6'
RELEASE=ROOT/'build/releases'/CORE_VERSION
LCP_ARCHIVE='LibertyPatrol-LibertyCityPlates-0.1.2.zip'
LCP_SHA='6c2a48cc969ecee1e035f2104b6c63869f47c10f9290ebd39f8c33cb7e19f36a'


def digest(path):
 with path.open('rb') as source:return hashlib.file_digest(source,'sha256').hexdigest()


def download(url,path,expected=None):
 if not path.exists():
  request=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'})
  with urllib.request.urlopen(request,timeout=30) as response,path.open('xb') as target:shutil.copyfileobj(response,target)
 if expected and digest(path)!=expected:raise ValueError('Cached download hash mismatch: '+path.name)
 return path


def tool(name):
 """A MinGW-w64 tool: the cross-compiler on Linux, MSYS2's or WinLibs' own on Windows."""
 prefixed='x86_64-w64-mingw32-'+name
 if shutil.which(prefixed):return prefixed
 if os.name=='nt' and shutil.which(name):
  if name in ('gcc','g++') and not subprocess.run([name,'-dumpmachine'],capture_output=True,text=True).stdout.startswith('x86_64-w64-mingw32'):
   raise ValueError(name+' on PATH is not the 64-bit MinGW-w64 compiler. Put its bin folder first on PATH.')
  return name
 raise ValueError('MinGW-w64 '+name+' not found. Install MinGW-w64 and put its bin folder on PATH.')


def cython_command(path):
 if path:return [str(path)]
 if shutil.which('cython'):return ['cython']
 if importlib.util.find_spec('Cython'):return [sys.executable,'-m','cython']
 raise ValueError('Install Cython 3.2 (pip install "cython>=3.2,<3.3") or pass --cython with its executable path.')


def create_signing_key(directory):
 directory.mkdir(parents=True,exist_ok=True)
 os.chmod(directory,0o700)
 key=directory/'signing-key.pem';cert=directory/'signing-cert.pem'
 if key.exists()!=cert.exists():raise ValueError('Incomplete signing identity. Restore the matching private key/certificate pair.')
 if not key.exists():
  with tempfile.TemporaryDirectory(dir=directory) as temporary:
   private=Path(temporary)/'key.pem';public=Path(temporary)/'cert.pem'
   subprocess.run(['openssl','req','-x509','-newkey','rsa:3072','-nodes','-sha256','-days','1095',
    '-subj','/CN=Liberty Patrol Installer (self-signed)/O=Liberty Patrol',
    '-addext','basicConstraints=critical,CA:FALSE','-addext','keyUsage=critical,digitalSignature',
    '-addext','extendedKeyUsage=codeSigning','-keyout',str(private),'-out',str(public)],check=True,capture_output=True)
   os.chmod(private,0o600);private.replace(key);public.replace(cert)
 return cert,key


def vendor_pillow(stage,cache):
 """Install the hash-pinned Windows wheel locally, including its licence."""
 wheel=download(PILLOW_URL,cache/PILLOW_WHEEL,PILLOW_SHA)
 site=stage/'runtime/Lib/site-packages'
 with zipfile.ZipFile(wheel) as archive:
  for info in archive.infolist():
   path=Path(info.filename)
   if path.is_absolute() or '..' in path.parts or '\\' in info.filename or ':' in info.filename:
    raise ValueError('Unsafe Pillow wheel member.')
   target=site/path
   if info.is_dir():continue
   target.parent.mkdir(parents=True,exist_ok=True)
   with archive.open(info) as source,target.open('xb') as output:shutil.copyfileobj(source,output)


def compile_workers(stage,cache,cython):
 cython=cython_command(cython);gcc=tool('gcc')
 development=download(PYTHON_DEVEL_URL,cache/'python-3.14.0-development.nupkg',PYTHON_DEVEL_SHA)
 with tempfile.TemporaryDirectory(prefix='lp-worker-compile-') as temporary:
  folder=Path(temporary)
  with zipfile.ZipFile(development) as archive:
   for name in archive.namelist():
    if not name.startswith(('tools/include/','tools/libs/')):continue
    relative=Path(name)
    if relative.is_absolute() or '..' in relative.parts:raise ValueError('Unsafe Python development archive.')
    target=folder/relative;target.parent.mkdir(parents=True,exist_ok=True)
    if not name.endswith('/'):target.write_bytes(archive.read(name))
  for name,relative in WORKERS:
   source=ROOT/relative
   shutil.copy2(source,folder/(name+'.py'))
   subprocess.run([*cython,'-3','--no-docstrings','-X','emit_code_comments=False',name+'.py','-o',name+'.c'],cwd=folder,check=True)
   subprocess.run([gcc,'-O2','-shared','-static-libgcc','-s',
    '-I'+str(folder/'tools/include'),str(folder/(name+'.c')),str(folder/'tools/libs/python314.lib'),
    '-o',str(stage/(name+'.pyd'))],check=True)


def build(args):
 source=args.source.resolve();output=args.output.resolve();cache=args.cache.resolve()
 release=RELEASE.resolve()
 if output!=release and release not in output.parents:raise ValueError(f'Keep installers under {RELEASE.relative_to(ROOT)}.')
 cache.mkdir(parents=True,exist_ok=True);output.mkdir(parents=True,exist_ok=True)
 for name in ('gcc','g++','windres'):tool(name)
 cython_command(args.cython)
 stage=output/'LibertyPatrol-Setup'
 if stage.exists():raise ValueError('Output staging folder already exists; use a new output directory.')
 stage.mkdir();(stage/'payloads').mkdir();(stage/'runtime').mkdir();(stage/'defaults').mkdir()
 components=[]
 names=[('runtime',f'LibertyPatrol-Runtime-{RUNTIME_VERSION}.zip',[])]+[(name,'LibertyPatrol-'+name+'-0.1.zip',sorted(REQUIRES[name])) for name in ORDER]
 names.append(('lp.compat.libertycityplates',LCP_ARCHIVE,['lp.patrol']))
 for identifier,filename,required in names:
  path=source/filename
  if identifier=='lp.compat.libertycityplates':
   # Setup downloads this addon after a key check, so only its hash is built in.
   # The archive is optional; when present it must be the pinned release.
   if not path.is_file():path=args.lcp.resolve()
   if path.is_file() and digest(path)!=LCP_SHA:raise ValueError(f'{path.name} does not match LCP_SHA; update LCP_ARCHIVE and LCP_SHA together.')
   if path.is_file():read_archive(path,LCP_SHA)
   expected=LCP_SHA
  else:
   expected=digest(path);read_archive(path,expected)
   shutil.copy2(path,stage/'payloads'/filename)
  components.append({'id':identifier,'label':LABELS.get(identifier,{'runtime':'Runtime','lp.compat.libertycityplates':'LibertyCityPlates compatibility'}.get(identifier,identifier)),
   'required':required,'additional':identifier=='lp.compat.libertycityplates','file':filename,'sha256':expected})
 with zipfile.ZipFile(source/f'LibertyPatrol-{CORE_VERSION}.zip') as archive:
  names=archive.namelist()
  if any('lp.compat.' in n or 'LibertyPatrol-Fleet.img' in n for n in names):raise ValueError('Manual Core archive contains an additional module.')
  defaults=archive.read('plugins/LibertyPatrol/LibertyPatrol.ini')
  documents={name:archive.read(name) for name in ('LICENSE.txt','CUSTOMISATION.txt','CHANGELOG.txt')}
 (stage/'LibertyPatrol-LICENSE.txt').write_bytes(documents['LICENSE.txt'])
 (stage/'defaults/LibertyPatrol.ini').write_bytes(defaults)
 config={'coreVersion':CORE_VERSION,'runtimeVersion':RUNTIME_VERSION,'keyUrl':DOWNLOAD_BASE_URL.removesuffix('/api/v1')+'/key',
  'downloadBaseUrl':DOWNLOAD_BASE_URL,
  'runtime':components[0],'components':components[1:],'defaultsSha256':hashlib.sha256(defaults).hexdigest()}
 (stage/'setup-manifest.json').write_text(json.dumps(config,indent=2)+'\n',newline='\n')
 runtime=download(PYTHON_URL,args.python_embed.resolve() if args.python_embed else cache/'python-3.14.10-embed.zip',PYTHON_SHA)
 with zipfile.ZipFile(runtime) as archive:
  for item in archive.infolist():
   if Path(item.filename).name!=item.filename:raise ValueError('Unexpected bundled Python archive path.')
   (stage/'runtime'/item.filename).write_bytes(archive.read(item))
 (stage/'runtime/python314._pth').write_text('python314.zip\n.\n..\nLib/site-packages\n',newline='\n')
 vendor_pillow(stage,cache)
 compile_workers(stage,cache,args.cython)
 shutil.copy2(ROOT/'installer/launch-linux.sh',stage/'install-linux.sh')
 os.chmod(stage/'install-linux.sh',0o755)
 host_files=[]
 for path in sorted(stage.rglob('*')):
  if path.is_file() and 'payloads' not in path.parts and path.suffix not in ('.sh',):
   host_files.append((path.relative_to(stage).as_posix(),digest(path)))
 with tempfile.TemporaryDirectory(prefix='lp-setup-compile-') as temporary:
  generated=Path(temporary)/'Generated.h'
  rows=[]
  for component in components[1:]:
   deps='{'+','.join(json.dumps(x) for x in component['required'])+'}'
   rows.append('{'+json.dumps(component['id'])+','+json.dumps(component['label'])+','+deps+','+str(component['additional']).lower()+'}')
  hashes=','.join('{L'+json.dumps(name)+','+json.dumps(value)+'}' for name,value in host_files)
  generated.write_text('#pragma once\ninline constexpr wchar_t keyUrl[]=L'+json.dumps(config['keyUrl'])+';\ninline const lp::setup::Catalog catalog={'+','.join(rows)+'};\nstruct HostFile{const wchar_t* name;const char* hash;};\ninline const HostFile hostFiles[]={'+hashes+'};\n')
  resource=Path(temporary)/'setup.rc'
  resource.write_text('1 24 '+json.dumps((ROOT/'installer/setup.manifest').as_posix())+'\n')
  resource_object=Path(temporary)/'setup-res.o'
  subprocess.run([tool('windres'),'-i',str(resource),'-o',str(resource_object)],check=True)
  command=[tool('g++'),'-std=c++20','-O2','-Wall','-Wextra','-Werror','-municode','-mwindows','-static','-s','-I'+str(ROOT/'installer'),'-I'+temporary,str(ROOT/'installer/Main.cpp'),'-o',str(stage/'LibertyPatrol-Setup.exe'),'-lole32','-lshell32','-luuid','-lcomctl32','-lbcrypt','-lgdi32']
  command.insert(command.index('-o'),str(resource_object))
  subprocess.run(command,check=True)
 signed=False
 if args.self_sign or args.sign_cert:
  cert,key=create_signing_key(cache/'signing') if args.self_sign else (args.sign_cert.resolve(),args.sign_key.resolve())
  signed_exe=stage/'setup-signed.exe'
  subprocess.run([str(args.signer),'sign','-certs',str(cert),'-key',str(key),'-h','sha256','-n','Liberty Patrol Setup','-in',str(stage/'LibertyPatrol-Setup.exe'),'-out',str(signed_exe)],check=True)
  signed_exe.replace(stage/'LibertyPatrol-Setup.exe')
  subprocess.run([str(args.signer),'verify','-CAfile',str(cert),'-in',str(stage/'LibertyPatrol-Setup.exe')],check=True)
  shutil.copy2(cert,stage/'Installer-Signing-Certificate.pem');signed=True
 shutil.copy2(ROOT/'docs/distribution/Setup-README.txt',stage/'README.txt')
 for name in ('CUSTOMISATION.txt','CHANGELOG.txt'):(stage/name).write_bytes(documents[name])
 files=[p for p in sorted(stage.rglob('*')) if p.is_file()]
 inventory=[{'path':p.relative_to(stage).as_posix(),'sha256':digest(p),'bytes':p.stat().st_size} for p in files]
 (stage/'INSTALLER-INVENTORY.json').write_text(json.dumps(inventory,indent=2)+'\n',newline='\n')
 installer=output/f'LibertyPatrol-Setup-{CORE_VERSION}.zip'
 with zipfile.ZipFile(installer,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
  for path in sorted(stage.rglob('*')):
   if path.is_file():
    info=zipfile.ZipInfo.from_file(path,path.relative_to(stage.parent))
    # Windows has no execute bit, so mark the Linux launcher executable here.
    if path.suffix=='.sh':info.external_attr=0o100755<<16
    archive.writestr(info,path.read_bytes(),zipfile.ZIP_DEFLATED,9)
 with zipfile.ZipFile(installer) as archive:
  if archive.testzip():raise ValueError('Installer ZIP integrity failure.')
 report={'utc':datetime.now(timezone.utc).isoformat(),'selfSigned':signed,'nativeWindowsVerified':False,
  'archives':[{'file':installer.name,'bytes':installer.stat().st_size,'sha256':digest(installer)}],'components':components}
 (output/'installer-verification.json').write_text(json.dumps(report,indent=2)+'\n')
 (output/'SHA256SUMS.txt').write_text(''.join(row['sha256']+'  '+row['file']+'\n' for row in report['archives']))
 print(json.dumps(report,indent=2));return report


def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--source',type=Path,default=RELEASE,help='Directory containing the matching manual archives.')
 parser.add_argument('--lcp',type=Path,default=RELEASE/LCP_ARCHIVE,help='Optional LibertyCityPlates archive, checked against LCP_SHA.')
 parser.add_argument('--output',type=Path,default=RELEASE/'installer-candidate')
 parser.add_argument('--cache',type=Path,default=Path.home()/'.cache/libertypatrol-installer-build')
 parser.add_argument('--python-embed',type=Path)
 parser.add_argument('--self-sign',action='store_true')
 parser.add_argument('--cython',help='Cython 3.2 executable. Default: cython on PATH, then python -m cython.')
 parser.add_argument('--sign-cert',type=Path)
 parser.add_argument('--sign-key',type=Path)
 parser.add_argument('--signer',default='osslsigncode')
 args=parser.parse_args()
 if bool(args.sign_cert)!=bool(args.sign_key):parser.error('--sign-cert and --sign-key must be supplied together')
 try:build(args)
 except (OSError,ValueError,subprocess.CalledProcessError,zipfile.BadZipFile) as error:parser.exit(1,'Installer packaging failed: '+str(error)+'\n')

if __name__=='__main__':main()
