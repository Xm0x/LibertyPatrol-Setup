"""Back up and replace files in a game folder. Used by Setup and by the deploy tools."""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil

def digest(data):
    return hashlib.sha256(data).hexdigest()

# SHA256 of every stock copy an earlier release shipped (0.1 to 0.6.3, and the
# first LibertyCityPlates 0.1.2 build) that differs from the current file.
# Existing scripts and tools are kept on upgrade unless they still match one of
# these exactly. When a release changes one of them, add the replaced copy here.
_EARLIER_STOCK = {
    'plugins/LibertyPatrol/Callouts/armed_carjacking.lua': frozenset((
        'b0ad13784998e1fedafd4560a993ca9f4b51b9536729cf6f1bc80ef32996f44c',
        '4a34321f94e33de2fce37ec3c4916a0f07f1891a6624ecb23bab18909955ccf3',
        '548e5b5bc4a0bb4f2099bf1e6b6764a41bd2d1dc1787003dc991631a157dac43',
        '9b36eaa05c59bf640df254ce3d3fac73b08a554ff8f200386ab27e5236820f04',
    )),
    'plugins/LibertyPatrol/Callouts/armoured_truck_robbery.lua': frozenset((
        '10305848a65868e3c3e7fc7e7b407392c956b2e8877f78e62886256145d4c078',
        '532563e9aa2f2a5c018f8a3d35511e4337c80011a0cd9af5b323db81f31c92ce',
    )),
    'plugins/LibertyPatrol/Callouts/bar_fight.lua': frozenset((
        '351f5b541576763cc5b12e027932413edd1025838614878586f7234719295109',
        '068174e13ba4edd56bc806f80b2892606d7a8235cbcb8a256eb333d2778aab33',
        '5e1f225b22d569f9d1e1c9eb1fd34c5b5a97eb91aa52e3dadf6289c5fe06a316',
        '7ea2100a2a7b570ee5c33c7b33514f2d8b19d190044d31bc79300db6c92d0982',
        'a11d5e39ea223ae421b924ac605fc7c3d59f488c740363de24a19a4988675e18',
        'e2f4429b6846e85b34d4745d71f571579a955a1abb622d72bf7a79a5a9896261',
    )),
    'plugins/LibertyPatrol/Callouts/business_robbery.lua': frozenset((
        '461572be2a124d159128a42e9b670f2622c7b9add084b25256b6249ccd60d85d',
        '0052091991b89b23cf841704eb0a6adfdd13767463a4556fec06f11679ebc891',
        '1b28ce65161ed69018eba39b6ad65dc66f90eebc894b6df2d3cc94cfa7d39b76',
        '25c0cd6ce5a18cac4ff5fc24b62e97aef07ee764940299fcba123976306fd160',
        '38608def4e5ce875bc8da4ee35091bc93ab2a5c175bd99188f2b6708e73b3013',
        '51df8e800d49288f2abcb767990ac4af508543cf7a975bfa3ac957bbb72f3a40',
        'eef7a91fdd4bb38789740cce75c28ad873d98783f844d1483159ef93a729f03a',
    )),
    'plugins/LibertyPatrol/Callouts/domestic_disturbance.lua': frozenset((
        'eda55a42101ee883f3d938a299a67b013f956ccc64b481c1b943f66efee97774',
        '26f0820b4c78a74373a3b3e6af50940d5de4bc6f0364e1992971061919ec43ac',
        '7a84ae421e5e2266abefbc759003c4e1068270d367ae76a0c209e51c0c066a15',
        '876de877c8577b094553b0fcef823446b36170c21e4c02ce209757b1f6730922',
        '9e5b6b572629d377aecfeb883d1a1c67fe47d0095338c5b5c68212287b9613cf',
        'a439e8713a628ac9db210b89bfdf8dd3a0ab1c0a88025e648159bbe9bba69575',
    )),
    'plugins/LibertyPatrol/Callouts/drug_deal.lua': frozenset((
        '7ec66f6e6f6d22fca4d09c008994bd3a4eefc09995f030bbedbd1b6d59fb7d70',
        '23ae9e989a8eac5cb71de479738f8a9751b4732e83ba89d6e37c9d10e823d5ae',
        '58b24380fbf190536ae120516c6d5c887b633a19795447bd509ae93ba93e2ccc',
        '6ea63c3071b9a10631f0d2365f84fdcaad9cbe40a583446174fe255491b3e164',
    )),
    'plugins/LibertyPatrol/Callouts/drunk_disorderly.lua': frozenset((
        'b30286bea4c135a00ef46f028f6087784435c3aa3d42b56b027405bfeaa3283c',
        '3a792bad0efb145b66be84e4c5bbffc16b610c37366f156fc9a16c58135e8c36',
        '4399605257e76c1b1ed78269ab69974a628c62ae3c39d91f898a99abfc20b501',
        'e9f364a599731a95d94625e7552256e2a19e81fe5035f23a9a4eef81711d642d',
        'fc1c3576d024733dd55484ee39c1b4b2ed0ef1cfdf6883d579d428df44bfd745',
    )),
    'plugins/LibertyPatrol/Callouts/fight_in_progress.lua': frozenset((
        'fa2aaae23349534623304c4752f1b027951123198d265ab5af32c0af5dd7b5be',
        '4ae192f9bf12b1b1e7d18da0bc0a36c53b2c70f9c87f25a8cf3cdfeb5dcc6eb1',
        '7e1b41c8c0a672a33c411bff63b3d75a4d7816751b97ebfdcfbbff86562360f1',
        '9bf8536440869324e986358bc0dd1f540d0464d11b8b778ac4e633b458e90b99',
        'be656a20f182e19c675e7ed6ffe00089cee2dfe8006430abe13c6b761e2f1578',
    )),
    'plugins/LibertyPatrol/Callouts/homeless_camp.lua': frozenset((
        'e88594b14231922cecf008a033d234fb423e5f47759b6f74c93755731a43a8b5',
        '3c5fdf397834df1891990fdcf753586bc0882e45f17d283321f017189d17e372',
    )),
    'plugins/LibertyPatrol/Callouts/kidnapping.lua': frozenset((
        '5cbd39444eed408cf95e8ff6f0edfc5219b841ee82f8c6c7667e953f4b380785',
        '03396b47daf587c231421223c96eb4770e2733c1dbc80410c9356cbe34e18a4f',
        '3ba1c201a4d193d046ebe347ca352dd4c0aa765c21afd8b661e91469649f5b2c',
        'd1abc640d4e529052c81f06486d54d891290559a691dc84877ae390703dc0c25',
    )),
    'plugins/LibertyPatrol/Callouts/noise_complaint.lua': frozenset((
        'b78f95e5d404931ad8540e1b8306b3336d89d38bace7a7a1cc2d27f2d8494c72',
        '09f7dbcca4f8464bf390a2b7025f1f279f7aeb55b863fcfd447a1b585223d0dc',
        'a2e0aebab9ab3686f2eaee0af31d2d6f41beba6506cb6adae5ad284540232d75',
        'a4e751ca6824b282a0570eb6d61d1219e56e686f11ea7dd3cf0cb7902f4fa282',
    )),
    'plugins/LibertyPatrol/Callouts/officer_assistance.lua': frozenset((
        '49bcc89c3dedac9682e5ee110a7d76a646437c0363fcde3889a1b2409a0179bc',
        '647a72b7fd625a022668bf53b38eb00a3fc04e87fcb264670005186d49b09835',
        '781156e683e874f21d5bd8be0067bc38ce218141e28f5422ebf03832020b89be',
        'e03f07510195ddd09bb497081bfce2c0f7f388c58508ed4399027893e1a0b8a5',
    )),
    'plugins/LibertyPatrol/Callouts/officer_down.lua': frozenset((
        'b320d97036d9258dcffed6b54a8095338b3751854b6f83d5e49f3207689a3dbc',
        '43021cb86b7af578a4a0384a8bf9d0f9e609edf7c3e33ba598442a0495ac72f5',
        '93affbc26b031a74297754596f5d7d595dab84b4fdfe1a8bc4c6541237964c16',
        'b977ad8d36c5fb2ccd3332fbce568696a18159dfabd9ad66e2d3183631059c0d',
    )),
    'plugins/LibertyPatrol/Callouts/prisoner_escape.lua': frozenset((
        '219070f73b91aa91bed63db688de234ede43207c24c963a83c49df8cbb61d591',
        '14083954647c0edc81305ee50c1ade89e60bca5e636bd4e52b796b47abf346c7',
        '5085d92eafd31a8c00b210e5f3e182060b987c5ca0eeaccb1165abbcbbd7b0f2',
        'e9d188fc62f9842b4e2918d909c4783e7740f8de0c757f6cb1e2663554647e76',
    )),
    'plugins/LibertyPatrol/Callouts/property_damage.lua': frozenset((
        '52e399c200ce18b755d93cf172adcc7d0a9fa741672fb78c2ee06968fc01e5bd',
        '1adfeb36aab3fc80af37e47e2a372301a7354508cc86bd5c43cf7f776677f6bd',
        '8fed09dbf8d8c3aa0c59ef6b943e46b0ad008d1e235f8343e8050cff77efb169',
        'c8a679fe736260379180e1950734804b21849b9614ee1574c4155dc4c6d41e9b',
    )),
    'plugins/LibertyPatrol/Callouts/shots_fired.lua': frozenset((
        'c1a265678a039d90cba050000e725329e4da5da7fc179f4dc740b501b2058e02',
        '6f908713deff8b59b813055d03b4b06c73a7de703cc294b87deb0a3dd709c734',
        '892e3f3684491700bfdff1b8e2778f697b834f2bf55f92cedef85b88afc7f498',
        '8f26bfeae82f7894168715af871849e3cb378f5c881476d86135a0d19e6123f3',
        '93666283690e1da67ec6ca9e1d9bfd21489297a07bfc0e396700fac5b32c4789',
        'a6f413a57e715cb3a0f7d14b545590163820e6ea4727ed4e6b41287ce5dc46fa',
        'aa9417166d415c8e98bc262e2f4a5b5f0e5f4fc64b16f93d4f7bd2b9583b421e',
        'af3b808011497d2306c8cffc6d2dad2916e2b6e37a306af61d779472b6255d4a',
    )),
    'plugins/LibertyPatrol/Callouts/stolen_vehicle.lua': frozenset((
        '5864588e0d6e4b573f5acdcf2fd21d716bb3af2d4577a96261ab6cd592d5eb35',
        '0b4c971de0c697effd33cf6b3f9dff787a62342b30e8fe77a4fbd5b8b565ce80',
        '11a44787c2f0ad75c3f0f9268fcb431dc48df6680f9cb551b945e72fe8fb7507',
        '5be63b50ae4f6dfaa3e018b88d6042f751867d8883881b6fbbb0e635ec71af47',
        'c1efb7e767a349c56c143cfd8dda3e5db5aec75053888dfa40e2d1208b00e977',
    )),
    'plugins/LibertyPatrol/Callouts/street_takeover.lua': frozenset((
        'f7c10dec7b288d2c6bde30df17c3478b2346889763dceda2fbb3a4d2b713507d',
        '051ef5683202c81b107b36d23c4a75afff333ab51b394b232d34324fe73052ce',
        '332813d78e5bc468f9e3d9ed2214dc8a456bff8e8aee3063662a5a10c62e6d17',
        '8f4bde7c59cac868f1b39c1c44abd4f3ca737a6962439f1c0f08cb0af2c8024f',
    )),
    'plugins/LibertyPatrol/Callouts/supervisor_assistance.lua': frozenset((
        'f46cc166ed4714bd8b4c15adf447af2830a32072b9316426c90208fbdb77250b',
        '372817284ed7c6a4efdb0ed69d38c302e541e1e55d99918bccd99a9d6404eba4',
        '6d2f6892e4b7b7f9ee68819962510f0e1efb9951e9a4e26fb87ffe543084d0e7',
        '910300404e2e5ccf228a565c0fd989648775a78436e3d893fb98991049af5905',
        'dce46608d2db89e0f585cdfeedcc7123642a522429b4fa8847b1c35ca5bbea6f',
    )),
    'plugins/LibertyPatrol/Callouts/suspicious_person.lua': frozenset((
        'aae4f6221d182d454ce710a529306b6d9a98a75d6d659be0947e9f10b61fd5a5',
        '4ce4245ba1ff771225bd36f68401087064886d4e9c9c9d5ea7f9527eaea2f1dd',
        '4f9cc7aa345e478def7955c51b99848bfed13ab87dd4502a64f51a26d7f4502a',
        '747078c4bcc1f6c7cb78420e8959fa09c5420262c71d3a54bf4c9b68345a9e48',
        '8f438d37b9a2ec569d3b551082dfb94b4c7dbdfcbc211097b0bbc16acbcece3a',
        'eded277bea0bb38eebfb2e76d372b6887b9a2dbfb0c166cfe505a10f61251ce2',
    )),
    'plugins/LibertyPatrol/Callouts/traffic_collision.lua': frozenset((
        'adf794dd7f256dbfd0720d61c11ceb782447502326afa3c35a6ba7a58c4ca17a',
        '2f54dadc28bd57f112a4d192f070c9e9b93f5c4f460382aeb51c9387f9941dac',
        '45cab5bb22cba4c6fa3dc0f205d362c8e39e93d9b79dc10eb8e9c380290131fb',
        '5e9c898593018e0092ed52fa819ae19cf06875fb466a45959ba6bf7d63fa8e59',
        'a867f7c4b016f59967afcd347460825ed9521101711767ba6065c5da53a4e909',
    )),
    'plugins/LibertyPatrol/Callouts/trespass_complaint.lua': frozenset((
        'e43325038c6354b0412a14a012d1e21c5636b2cafa8fce0e1920a1c66a50abf8',
        '026f00591f1a85a3b07756518269b4211563a54a2f20ac93be9900c620e185ae',
        '10ea6e046a8f9d93047989c13e9225a4ddcf712b44162b1fe60889dd8ff6030e',
        '60322ae9ae08d1117007862bba613439754f02e15a8dae73dbbfa43348336672',
    )),
    'plugins/LibertyPatrol/Callouts/vehicle_fire.lua': frozenset((
        'e316af9e0728e4b036fcc4c7b3f906a06a341e5353e174d602475628b7cd9d4a',
        '3f426ef2bd3d0720c27ded25de9a87b58357d2f0c10371d6b03c1e862d019171',
        'bb6543707cd972a54fe24f943177c5c91391169992c72fd385f98272f1d9061c',
        'fb6cbf48d221cc989e11dfe3109cdb568a74c0e588ddcf6a81fead9f40a912a3',
    )),
    'plugins/LibertyPatrol/Callouts/welfare_check.lua': frozenset((
        '310906b46f9d673c6878a77df9862155e9f2368f09031ff4d2b229b76bcecc34',
        '2cb2517446da8d1180352f572f39a245d3599e25b8e98b96e88b479b0f798ba7',
        'bdcedbc834c2f0d2033a719530662a76b5bc6ac8b567740e62c6d2f1b14299ce',
        'f883f7c5214afb211fb109e5c7309a5f2224f511edc05ac8d303fae11f280fc5',
    )),
    'plugins/LibertyPatrol/Tools/prepare_lcp_artwork.py': frozenset((
        '3a18bc843d7069d14d4916560f675c6db3841133a765f6c586d9a502232eb59f',
    )),
}


def upgrade_stock_file(name, original):
    return digest(original) in _EARLIER_STOCK.get(name, ())

# FusionFix's Overloader reads update/ subfolders in name order and the first one wins,
# so the folder name starts with 1. Releases before 0.6.4 used update/LibertyPatrol.
OVERLAY = 'update/1LibertyPatrol/'
LEGACY_OVERLAY = 'update/LibertyPatrol/'
OVERLAY_IMAGES = ('LibertyPatrol-Equipment.img', 'LibertyPatrol-Fleet.img', 'LibertyPatrol-Addons.img')


def overlay_name(name):
    """Package member path in the current overlay folder; older archives use the legacy one."""
    return OVERLAY + name[len(LEGACY_OVERLAY):] if name.startswith(LEGACY_OVERLAY) else name


def overlay_migration(game):
    """Files that move Liberty Patrol's IMGs out of the legacy overlay folder, and the
    other files left there. A copy already in the new folder wins; the old one is
    removed (install_files backs it up). Other mods' files are never touched."""
    old = Path(game) / LEGACY_OVERLAY
    files, foreign = {}, []
    if not old.is_dir() or old.is_symlink():
        return files, foreign
    for path in sorted(old.iterdir()):
        if path.is_file() and path.name in OVERLAY_IMAGES:
            if not (Path(game) / OVERLAY / path.name).exists():
                files[OVERLAY + path.name] = path.read_bytes()
            files[LEGACY_OVERLAY + path.name] = None
        else:
            foreign.append(LEGACY_OVERLAY + path.name)
    return files, foreign


def remove_empty_legacy_overlay(game):
    old = Path(game) / LEGACY_OVERLAY
    if old.is_dir() and not old.is_symlink() and not any(old.iterdir()):
        old.rmdir()



def retire_emergency_style(data):
    """Remove the old AmbulanceStyle setting, and [PoliceDriving] if nothing else is left in it."""
    bom = b'\xef\xbb\xbf' if data.startswith(b'\xef\xbb\xbf') else b''
    lines = data[len(bom):].splitlines(keepends=True)
    result = []
    index = 0
    while index < len(lines):
        header = lines[index].strip().lower()
        if not header.startswith(b'[policedriving]'):
            result.append(lines[index])
            index += 1
            continue
        end = index + 1
        while end < len(lines) and not lines[end].lstrip().startswith(b'['):
            end += 1
        body = lines[index + 1:end]
        kept = [line for line in body if line.partition(b'=')[0].strip().lower() != b'ambulancestyle']
        if len(kept) == len(body) or any(line.strip() and not line.lstrip().startswith((b';', b'#')) for line in kept):
            result.append(lines[index])
            result.extend(kept)
        index = end
    return bom + b''.join(result)


def relative_path(name):
    path = PurePosixPath(name)
    if not name or '\\' in name or ':' in name or path.is_absolute() or '..' in path.parts:
        raise ValueError(f'Unsafe deployment path: {name}')
    parts = tuple(part.lower() for part in path.parts)
    if parts[:2] == ('plugins', 'libertypatrol') and len(parts) > 2 and parts[2] in ('data', 'logs', 'backups'):
        raise ValueError(f'Protected deployment path: {name}')
    return Path(*path.parts)


def reject_links(game, destination):
    for component in (destination, *destination.parents):
        if component == game:
            break
        if component.is_symlink() or component.exists() and getattr(component.lstat(), 'st_file_attributes', 0) & 0x400:
            raise ValueError(f'Linked/reparse deployment destination: {destination}')


def safe_destination(game, name):
    destination = game / relative_path(name)
    reject_links(game, destination)
    return destination


@contextmanager
def game_lock(game):
    """Hold the game folder from planning through writing, so two programs never change it at once.
    The operating system drops the lock when its holder exits or is killed."""
    game = Path(game).resolve()
    path = game / 'plugins/LibertyPatrol/Backups/.lock'
    reject_links(game, path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as handle:
        handle.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError('Another Liberty Patrol program is changing this game folder. Let it finish, then retry.') from None
        try:
            yield
        finally:
            if os.name == 'nt':
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def write_synced(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as output:
        output.write(data)
        output.flush()
        os.fsync(output.fileno())
    if digest(path.read_bytes()) != digest(data):
        raise OSError(f'Staged hash mismatch: {path}')


def install_files(game, files, purpose='runtime-06'):
    game = Path(game).resolve()
    destinations = {name: safe_destination(game, name) for name in files}
    if len({str(path).lower() for path in destinations.values()}) != len(files):
        raise ValueError('Case-insensitive destination collision')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    backup = game / 'plugins/LibertyPatrol/Backups' / (purpose + '-' + stamp)
    reject_links(game, backup)
    backup.mkdir(parents=True, exist_ok=False)
    original, staged, activated = {}, {}, []
    receipt = {'status': 'preparing', 'files': []}
    try:
        for index, (name, destination) in enumerate(destinations.items()):
            old = destination.read_bytes() if destination.exists() else None
            original[name] = old
            if old is not None:
                write_synced(backup / name, old)
            if files[name] is not None:
                pending = backup / '.staged' / str(index)
                write_synced(pending, files[name])
                staged[name] = pending
            receipt['files'].append({'path': name, 'before': digest(old) if old is not None else None,
                                     'after': digest(files[name]) if files[name] is not None else None})
        (backup / 'deployment.json').write_text(json.dumps(receipt, indent=2) + '\n')
        for name, destination in destinations.items():
            current = destination.read_bytes() if destination.exists() else None
            if current != original[name]:
                raise OSError(f'Destination changed during staging: {name}')
            if files[name] is None:
                destination.unlink(missing_ok=True)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                os.replace(staged[name], destination)
            activated.append(name)
            current = destination.read_bytes() if destination.exists() else None
            if current != files[name]:
                raise OSError(f'Activated hash mismatch: {name}')
        receipt['status'] = 'installed'
    except BaseException:
        failures = []
        for index, name in enumerate(reversed(activated)):
            destination = destinations[name]
            try:
                if original[name] is None:
                    destination.unlink()
                else:
                    pending = backup / '.rollback' / str(index)
                    write_synced(pending, original[name])
                    os.replace(pending, destination)
                current = destination.read_bytes() if destination.exists() else None
                if current != original[name]:
                    raise OSError('Rollback hash mismatch')
            except OSError as error:
                failures.append({'path': name, 'error': str(error)})
        receipt.update(status='rollback-failed' if failures else 'rolled-back', rollbackFailures=failures)
        (backup / 'deployment.json').write_text(json.dumps(receipt, indent=2) + '\n')
        if failures:
            raise OSError(f'Rollback incomplete; originals and receipt retained at {backup}')
        raise
    finally:
        shutil.rmtree(backup / '.staged', ignore_errors=True)
        shutil.rmtree(backup / '.rollback', ignore_errors=True)
    (backup / 'deployment.json').write_text(json.dumps(receipt, indent=2) + '\n')
    return backup


def game_running(game):
    target = str(game / 'GTAIV.exe').encode()
    for proc in Path('/proc').iterdir():
        if not proc.name.isdecimal():
            continue
        try:
            if (proc / 'comm').read_text().strip().lower() != 'gtaiv.exe':
                continue
            fields = (proc / 'stat').read_text().split(') ', 1)[1].split()
            command = (proc / 'cmdline').read_bytes()
            parent = (Path('/proc') / fields[1] / 'cmdline').read_bytes()
            # A zombie main thread can still have live Wine or DXVK threads.
            live = fields[0] != 'Z' or len(list((proc / 'task').iterdir())) > 1
            if live and (target in command or target in parent or str(game / 'GTAIV.exe') in (proc / 'maps').read_text()):
                return True
        except OSError:
            continue
    return False
