#!/usr/bin/env python3
"""Build Setup (C# WPF) and its ZIP for Windows and Linux through Wine."""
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
# The window is a framework-dependent single file that starts on Microsoft's
# Windows Desktop runtime in runtime/dotnet (AppHostRelativeDotNet).
# installer/wpf/global.json pins the SDK, which fixes the reference and apphost pack versions.
WPF=ROOT/'installer/wpf'
DOTNET_SDK=json.loads((WPF/'global.json').read_text())['sdk']['version']
DOTNET_RUNTIME='10.0.16'
# The .NET runtime (host, base libraries, licence) and the Windows Desktop runtime (WPF), SHA-512 from
# https://builds.dotnet.microsoft.com/dotnet/release-metadata/10.0/releases.json
DOTNET_ARCHIVES=(
 (f'https://builds.dotnet.microsoft.com/dotnet/Runtime/{DOTNET_RUNTIME}/dotnet-runtime-{DOTNET_RUNTIME}-win-x64.zip',
  '49d59abed15d08c1369a9b8b4441dc472ef95a915d38c0c1090d0b2d6b5fa9e430cf4e6a410629afeab54dac4b3b0d102ebcdc07ae3930f5954dcf8fe0c30858'),
 (f'https://builds.dotnet.microsoft.com/dotnet/WindowsDesktop/{DOTNET_RUNTIME}/windowsdesktop-runtime-{DOTNET_RUNTIME}-win-x64.zip',
  '081637c3a6da892d79d44b7590bbfb5d773788999b91b56dc3a944bc292f5c52a158861b3d71f685037702604aec89e48b2d938407d44b582eb80513de361a76'))
DOTNET_FOLDER='runtime/dotnet'
WORKERS=(('backend','installer/backend.py'),('discovery','installer/discovery.py'),
         ('deployment_transaction','tools/deployment_transaction.py'),
         ('prepare_lcp_artwork','tools/prepare_lcp_artwork.py'))
SETUP='LibertyPatrol-Setup.exe'
LAUNCHER='install-linux.sh'
LABELS={
 'lp.cevls':'CEVLS: lights and sirens','lp.patrol':'Patrol and vehicle configuration',
 'lp.records':'Records: identities and reports','lp.encounters':'Encounters: stops and custody',
 'lp.progression':'Progression: career and ranks','lp.mdt':'MDT computer',
 'lp.radar':'Radar and ALPR','lp.driving':'Pursuit driving',
 'lp.dispatch':'Dispatch, partners and backup','lp.services':'EMS, fire, coroner and recovery',
 'lp.callouts':'Callouts and authored sites',
}
ORDER=('lp.patrol','lp.records','lp.encounters','lp.driving','lp.dispatch','lp.services','lp.callouts','lp.cevls','lp.progression','lp.mdt','lp.radar')
CORE_VERSION='0.6.4'
RUNTIME_VERSION='0.6'
RELEASE=ROOT/'build/releases'/CORE_VERSION
LCP_ARCHIVE='LibertyPatrol-LibertyCityPlates-0.1.2.zip'
LCP_SHA='6c2a48cc969ecee1e035f2104b6c63869f47c10f9290ebd39f8c33cb7e19f36a'


def digest(path):
 with path.open('rb') as source:return hashlib.file_digest(source,'sha256').hexdigest()


def download(url,path,expected=None,algorithm='sha256'):
 if not path.exists():
  request=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'})
  with urllib.request.urlopen(request,timeout=30) as response,path.open('xb') as target:shutil.copyfileobj(response,target)
 if expected:
  with path.open('rb') as source:actual=hashlib.file_digest(source,algorithm).hexdigest()
  if actual!=expected:raise ValueError('Cached download hash mismatch: '+path.name)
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


def dotnet_command(path):
 """The pinned Microsoft .NET SDK. Fedora's packaged SDK lacks the Windows Desktop SDK that WPF needs."""
 path=Path(path).expanduser()
 if not path.is_file():
  raise ValueError(f'.NET SDK {DOTNET_SDK} not found at {path}. Install it with dotnet-install.sh --version {DOTNET_SDK} '
   '--install-dir ~/.cache/lp-dotnet (dotnet-install.ps1 -Version on Windows) or pass --dotnet.')
 version=subprocess.run([str(path),'--version'],cwd=WPF,capture_output=True,text=True,env=dotnet_environment()).stdout.strip()
 if version!=DOTNET_SDK:raise ValueError(f'{path} is .NET SDK {version or "unknown"}; installer/wpf/global.json pins {DOTNET_SDK}.')
 return str(path)


def dotnet_environment():
 return {**os.environ,'DOTNET_CLI_TELEMETRY_OPTOUT':'1','DOTNET_NOLOGO':'1','DOTNET_SKIP_FIRST_TIME_EXPERIENCE':'1',
  'DOTNET_GENERATE_ASPNET_CERTIFICATE':'false','MSBUILDDISABLENODEREUSE':'1'}


def stage_dotnet(stage,cache):
 """Microsoft's hash-pinned .NET and Windows Desktop runtimes with their licence and notices."""
 target=stage/DOTNET_FOLDER
 for url,expected in DOTNET_ARCHIVES:
  archive=download(url,cache/url.rsplit('/',1)[1],expected,'sha512')
  with zipfile.ZipFile(archive) as runtime:
   for info in runtime.infolist():
    path=Path(info.filename)
    if path.is_absolute() or '..' in path.parts or '\\' in info.filename or ':' in info.filename:raise ValueError('Unsafe .NET runtime archive member.')
    if info.is_dir():continue
    # dotnet.exe only runs `dotnet app.dll`; the apphosts load hostfxr directly.
    if info.filename=='dotnet.exe':continue
    (target/path).parent.mkdir(parents=True,exist_ok=True)
    with runtime.open(info) as source,(target/path).open('xb') as output:shutil.copyfileobj(source,output)
 for name in ('host/fxr/'+DOTNET_RUNTIME+'/hostfxr.dll','shared/Microsoft.NETCore.App/'+DOTNET_RUNTIME,'shared/Microsoft.WindowsDesktop.App/'+DOTNET_RUNTIME,'LICENSE.txt','ThirdPartyNotices.txt'):
  if not (target/name).exists():raise ValueError('The .NET runtime archive lacks '+name+'.')


def publish(dotnet,project,generated,output,artifacts,properties=()):
 """One framework-dependent single-file program; bin and obj stay outside the source tree."""
 subprocess.run([dotnet,'publish',str(WPF/project),'-c','Release','--artifacts-path',str(artifacts),
  '-p:LpGenerated='+str(generated),*('-p:'+p for p in properties),'-o',str(output),'-nologo','-v','quiet'],cwd=WPF,check=True,env=dotnet_environment())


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


def compile_workers(stage,cache,cython,workers=WORKERS):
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
  for name,relative in workers:
   source=ROOT/relative
   shutil.copy2(source,folder/(name+'.py'))
   subprocess.run([*cython,'-3','--no-docstrings','-X','emit_code_comments=False',name+'.py','-o',name+'.c'],cwd=folder,check=True)
   subprocess.run([gcc,'-O2','-shared','-static-libgcc','-s',
    '-I'+str(folder/'tools/include'),str(folder/(name+'.c')),str(folder/'tools/libs/python314.lib'),
    '-o',str(stage/(name+'.pyd'))],check=True)


def core_archives():
 """(id, file, required ids) of the Runtime and the official modules, in Setup's order."""
 return [('runtime',f'LibertyPatrol-Runtime-{RUNTIME_VERSION}.zip',[])]+[(name,'LibertyPatrol-'+name+'-0.1.zip',sorted(REQUIRES[name])) for name in ORDER]


def prepare(args,output,name):
 """Check the toolchain, then create the empty staging folder output/name with runtime/."""
 output=output.resolve();cache=args.cache.resolve()
 cache.mkdir(parents=True,exist_ok=True);output.mkdir(parents=True,exist_ok=True)
 tool('gcc')
 cython_command(args.cython)
 dotnet=dotnet_command(args.dotnet)
 stage=output/name
 if stage.exists():raise ValueError('Output staging folder already exists; use a new output directory.')
 stage.mkdir();(stage/'runtime').mkdir()
 return stage,cache,dotnet


def stage_runtimes(stage,cache,args,workers):
 """The pinned Python with Pillow, the compiled workers and the .NET runtime, with their licences."""
 runtime=download(PYTHON_URL,args.python_embed.resolve() if args.python_embed else cache/'python-3.14.10-embed.zip',PYTHON_SHA)
 with zipfile.ZipFile(runtime) as archive:
  for item in archive.infolist():
   if Path(item.filename).name!=item.filename:raise ValueError('Unexpected bundled Python archive path.')
   (stage/'runtime'/item.filename).write_bytes(archive.read(item))
 (stage/'runtime/python314._pth').write_text('python314.zip\n.\n..\nLib/site-packages\n',newline='\n')
 vendor_pillow(stage,cache)
 compile_workers(stage,cache,args.cython,workers)
 stage_dotnet(stage,cache)
 (stage/'runtime/Barlow-OFL.txt').write_bytes((WPF/'Ui/Fonts/OFL.txt').read_bytes())


def launcher(stage,name,program,title):
 """installer/launch-linux.sh set to start program."""
 script=(ROOT/'installer/launch-linux.sh').read_text()
 for old,new in (('PROGRAM=LibertyPatrol-Setup.exe\n','PROGRAM='+program+'\n'),("TITLE='Liberty Patrol Setup'\n",f"TITLE='{title}'\n")):
  if script.count(old)!=1:raise ValueError('installer/launch-linux.sh lacks its PROGRAM or TITLE line.')
  script=script.replace(old,new)
 (stage/name).write_text(script,newline='\n')
 os.chmod(stage/name,0o755)


def host_files(stage):
 """Files each worker run checks first. Payloads, launchers and the .NET runtime are left out: the
 program checking them already runs on that runtime, and the inventory lists its hashes."""
 return [(path.relative_to(stage).as_posix(),digest(path)) for path in sorted(stage.rglob('*'))
  if path.is_file() and 'payloads' not in path.parts and path.suffix!='.sh' and not path.relative_to(stage).as_posix().startswith(DOTNET_FOLDER+'/')]


def signing(args):
 """(certificate, key) to sign with, or None."""
 if args.self_sign:return create_signing_key(args.cache.resolve()/'signing')
 if args.sign_cert:return args.sign_cert.resolve(),args.sign_key.resolve()
 return None


def build_program(args,dotnet,stage,project,program,title,members,files,properties=()):
 """Publish project with a Generated.cs of members (C# source lines) and the host-file hashes, then sign it."""
 hashes=',\n  '.join(f'new({json.dumps(name)}, {json.dumps(value)})' for name,value in files)
 with tempfile.TemporaryDirectory(prefix='lp-'+project.lower()+'-compile-') as temporary:
  temporary=Path(temporary)
  generated=temporary/'Generated.cs'
  generated.write_text(f'// Written by tools/{Path(sys.argv[0]).name} for one build.\nnamespace LibertyPatrol.Setup;\n\nstatic class Generated\n{{\n'
   +''.join(' '+line+'\n' for line in members)+f' public static readonly HostFile[] HostFiles =\n [\n  {hashes}\n ];\n}}\n',newline='\n')
  publish(dotnet,project,generated,temporary/project,temporary/'artifacts',properties)
  shutil.copy2(temporary/project/program,stage/program)
 identity=signing(args)
 if identity:
  cert,key=identity;signed_exe=stage/'signed.exe'
  subprocess.run([str(args.signer),'sign','-certs',str(cert),'-key',str(key),'-h','sha256','-n',title,'-in',str(stage/program),'-out',str(signed_exe)],check=True)
  signed_exe.replace(stage/program)
  subprocess.run([str(args.signer),'verify','-CAfile',str(cert),'-in',str(stage/program)],check=True)
  shutil.copy2(cert,stage/'Installer-Signing-Certificate.pem')
 return identity is not None


def finish(stage,archive_path,report_name,signed,extra=None):
 """Write the inventory, the ZIP of stage, its verification report and SHA256SUMS.txt."""
 files=[p for p in sorted(stage.rglob('*')) if p.is_file()]
 inventory=[{'path':p.relative_to(stage).as_posix(),'sha256':digest(p),'bytes':p.stat().st_size} for p in files]
 (stage/'INSTALLER-INVENTORY.json').write_text(json.dumps(inventory,indent=2)+'\n',newline='\n')
 with zipfile.ZipFile(archive_path,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
  for path in sorted(stage.rglob('*')):
   if path.is_file():
    info=zipfile.ZipInfo.from_file(path,path.relative_to(stage.parent))
    # Windows has no execute bit, so mark the Linux launcher executable here.
    if path.suffix=='.sh':info.external_attr=0o100755<<16
    archive.writestr(info,path.read_bytes(),zipfile.ZIP_DEFLATED,9)
 with zipfile.ZipFile(archive_path) as archive:
  if archive.testzip():raise ValueError('ZIP integrity failure: '+archive_path.name)
 output=archive_path.parent
 report={'utc':datetime.now(timezone.utc).isoformat(),'selfSigned':signed,'nativeWindowsVerified':False,
  'archives':[{'file':archive_path.name,'bytes':archive_path.stat().st_size,'sha256':digest(archive_path)}],**(extra or {})}
 (output/report_name).write_text(json.dumps(report,indent=2)+'\n')
 (output/'SHA256SUMS.txt').write_text(''.join(row['sha256']+'  '+row['file']+'\n' for row in report['archives']))
 print(json.dumps(report,indent=2));return report


def build(args):
 source=args.source.resolve()
 release=RELEASE.resolve();output=args.output.resolve()
 if output!=release and release not in output.parents:raise ValueError(f'Keep installers under {RELEASE.relative_to(ROOT)}.')
 stage,cache,dotnet=prepare(args,output,'LibertyPatrol-Setup')
 (stage/'payloads').mkdir();(stage/'defaults').mkdir()
 components=[]
 names=core_archives()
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
 site=DOWNLOAD_BASE_URL.removesuffix('/api/v1')
 config={'coreVersion':CORE_VERSION,'runtimeVersion':RUNTIME_VERSION,'keyUrl':site+'/key',
  'downloadBaseUrl':DOWNLOAD_BASE_URL,
  'runtime':components[0],'components':components[1:],'defaultsSha256':hashlib.sha256(defaults).hexdigest()}
 (stage/'setup-manifest.json').write_text(json.dumps(config,indent=2)+'\n',newline='\n')
 stage_runtimes(stage,cache,args,WORKERS)
 launcher(stage,LAUNCHER,SETUP,'Liberty Patrol Setup')
 catalog=',\n  '.join(f'new({json.dumps(c["id"])}, {json.dumps(c["label"])}, [{", ".join(json.dumps(x) for x in c["required"])}], {str(c["additional"]).lower()})'
  for c in components[1:])
 signed=build_program(args,dotnet,stage,'Setup',SETUP,'Liberty Patrol Setup',
  [f'public const string KeyUrl = {json.dumps(config["keyUrl"])};',f'public static readonly Component[] Catalog =\n [\n  {catalog}\n ];'],host_files(stage))
 shutil.copy2(ROOT/'docs/distribution/Setup-README.txt',stage/'README.txt')
 for name in ('CUSTOMISATION.txt','CHANGELOG.txt'):(stage/name).write_bytes(documents[name])
 return finish(stage,output/f'LibertyPatrol-Setup-{CORE_VERSION}.zip','installer-verification.json',signed,{'components':components})


def add_options(parser):
 """Options both packagers take."""
 parser.add_argument('--cache',type=Path,default=Path.home()/'.cache/libertypatrol-installer-build')
 parser.add_argument('--python-embed',type=Path)
 parser.add_argument('--self-sign',action='store_true')
 parser.add_argument('--cython',help='Cython 3.2 executable. Default: cython on PATH, then python -m cython.')
 parser.add_argument('--dotnet',type=Path,default=Path.home()/'.cache/lp-dotnet'/('dotnet.exe' if os.name=='nt' else 'dotnet'),
  help=f'.NET SDK {DOTNET_SDK} dotnet executable (default: ~/.cache/lp-dotnet).')
 parser.add_argument('--sign-cert',type=Path)
 parser.add_argument('--sign-key',type=Path)
 parser.add_argument('--signer',default='osslsigncode')


def run(parser,build):
 args=parser.parse_args()
 if bool(args.sign_cert)!=bool(args.sign_key):parser.error('--sign-cert and --sign-key must be supplied together')
 try:build(args)
 except (OSError,ValueError,subprocess.CalledProcessError,zipfile.BadZipFile) as error:parser.exit(1,'Packaging failed: '+str(error)+'\n')


def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--source',type=Path,default=RELEASE,help='Directory containing the matching manual archives.')
 parser.add_argument('--lcp',type=Path,default=RELEASE/LCP_ARCHIVE,help='Optional LibertyCityPlates archive, checked against LCP_SHA.')
 parser.add_argument('--output',type=Path,default=RELEASE/'installer-candidate')
 add_options(parser)
 run(parser,build)

if __name__=='__main__':main()
