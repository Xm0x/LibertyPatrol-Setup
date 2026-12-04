"""Back up and replace files in a game folder. Used by Setup and by the deploy tools."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil

def digest(data):
    return hashlib.sha256(data).hexdigest()

# SHA256 of two callout scripts exactly as Core 0.6 shipped them. Only these
# unedited files in the official Callouts folder get replaced on upgrade.
_STOCK_CALLOUTS_06 = {
    'plugins/LibertyPatrol/Callouts/shots_fired.lua':
        '8f26bfeae82f7894168715af871849e3cb378f5c881476d86135a0d19e6123f3',
    'plugins/LibertyPatrol/Callouts/business_robbery.lua':
        '25c0cd6ce5a18cac4ff5fc24b62e97aef07ee764940299fcba123976306fd160',
}


def upgrade_stock_callout(name, original):
    expected = _STOCK_CALLOUTS_06.get(name)
    return expected is not None and digest(original) == expected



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


def write_synced(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as output:
        output.write(data)
        output.flush()
        os.fsync(output.fileno())
    if digest(path.read_bytes()) != digest(data):
        raise OSError(f'Staged hash mismatch: {path}')


def install_files(game, files):
    game = Path(game).resolve()
    destinations = {name: safe_destination(game, name) for name in files}
    if len({str(path).lower() for path in destinations.values()}) != len(files):
        raise ValueError('Case-insensitive destination collision')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    backup = game / 'plugins/LibertyPatrol/Backups' / ('runtime-06-' + stamp)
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
