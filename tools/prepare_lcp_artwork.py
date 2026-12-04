#!/usr/bin/env python3
"""Export LCP's installed plate faces and glyph atlases for its optional HUD adapter.

Requires Pillow. Reads the user's WTD; never bundles third-party artwork.
"""
import argparse
import io
from pathlib import Path
import re
import struct
import zlib
from PIL import Image, ImageChops, ImageDraw


def render(source):
    """Decode and validate the whole dictionary before returning runtime PNGs."""
    with Path(source).open('rb') as stream:
        resource = stream.read(32 * 1024 * 1024 + 1)
    if len(resource) < 12 or len(resource) > 32 * 1024 * 1024:
        raise ValueError('Invalid WTD size')
    magic, kind, flags = struct.unpack_from('<III', resource)
    if magic != 0x05435352 or kind != 8:
        raise ValueError('Expected GTA IV RSC5 texture dictionary')
    virtual_size = (flags & 2047) << (((flags >> 11) & 15) + 8)
    physical_size = ((flags >> 15) & 2047) << (((flags >> 26) & 15) + 8)
    size = virtual_size + physical_size
    if virtual_size < 0x20 or size > 64 * 1024 * 1024:
        raise ValueError('WTD exceeds decoded size limit')
    decoder = zlib.decompressobj()
    data = decoder.decompress(resource[12:], size + 1)
    if len(data) != size or not decoder.eof or decoder.unused_data:
        raise ValueError('Invalid compressed WTD extent')
    virtual, physical = memoryview(data)[:virtual_size], memoryview(data)[virtual_size:]

    def pointer(at, length=1):
        value = struct.unpack_from('<I', virtual, at)[0]
        offset = value & 0xfffffff
        if value >> 28 != 5 or offset + length > virtual_size:
            raise ValueError('Invalid WTD virtual pointer')
        return offset

    count = struct.unpack_from('<H', virtual, 0x1c)[0]
    if not 0 < count <= 512:
        raise ValueError('Invalid WTD texture count')
    array = pointer(0x18, count * 4)
    images, glyphs, masks = {}, {}, {}
    for index in range(count):
        texture = pointer(array + index * 4, 0x50)
        name_at = pointer(texture + 20)
        name = bytes(virtual[name_at:min(name_at + 192, virtual_size)]).split(b'\0', 1)[0]
        match = re.fullmatch(rb'pack:/plate(\d+)_d\.dds', name)
        letters = re.fullmatch(rb'pack:/letters(\d+)_(d|n)\.dds', name)
        if not match and not letters:
            continue
        plate = int((match or letters)[1])
        selected = images if match else masks if letters[2] == b'n' else glyphs
        if plate >= (20 if match else 5) or plate in selected:
            raise ValueError('Unsupported or duplicate LCP artwork')
        width, height, compression = struct.unpack_from('<HH4s', virtual, texture + 0x1c)
        if not 0 < width <= 4096 or not 0 < height <= 4096 or compression != (b'DXT1' if match else b'DXT3'):
            raise ValueError('Unsupported LCP texture layout')
        if letters and (width, height) != (1024, 512):
            raise ValueError('Unsupported LCP glyph atlas')
        graphics = struct.unpack_from('<I', virtual, texture + 0x48)[0]
        start = graphics & 0xfffffff
        length = ((width + 3) // 4) * ((height + 3) // 4) * (8 if match else 16)
        if graphics >> 28 != 6 or start + length > physical_size:
            raise ValueError('Invalid LCP plate pixel extent')
        selected[plate] = Image.frombytes('RGBA', (width, height), bytes(physical[start:start + length]), 'bcn', 1 if match else 2)
    if set(images) != set(range(20)) or set(glyphs) != set(range(5)):
        raise ValueError('Expected twenty plate faces and five glyph atlases')
    for plate, image in sorted(images.items()):
        # The mesh clips its narrow opaque bevel; a HUD quad does not.
        # Inset the rounded silhouette, never colour-key bolts or dark plates.
        width, height = image.size
        inset = min(width, height) // 64
        inner_width, inner_height = width - inset * 2, height - inset * 2
        mask = Image.new('L', (inner_width * 4, inner_height * 4), 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            (0, 0, inner_width * 4 - 1, inner_height * 4 - 1),
            radius=min(width, height) / 4, fill=255)
        mask = mask.resize((inner_width, inner_height), Image.Resampling.LANCZOS)
        silhouette = Image.new('L', image.size, 0)
        silhouette.paste(mask, (inset, inset))
        image.putalpha(ImageChops.multiply(image.getchannel('A'), silhouette))
        images[plate] = image
    for index, image in sorted(glyphs.items()):
        # The special government font carries its coverage in the normal atlas.
        if not image.getchannel('A').getbbox():
            mask = masks.get(index)
            if mask is None or not mask.getchannel('A').getbbox():
                raise ValueError(f'Missing LCP glyph coverage for font {index}')
            image.putalpha(mask.getchannel('A'))
    result = {}
    for prefix, collection in (('plate', images), ('letters', glyphs)):
        for index, image in sorted(collection.items()):
            encoded = io.BytesIO()
            image.save(encoded, format='PNG')
            result[f'{prefix}{index}.png'] = encoded.getvalue()
    return result


def export(source, output, replace=False):
    images = render(source)
    output = Path(output)
    for name, data in images.items():
        path = output / name
        if path.is_symlink() or path.exists() and not replace and path.read_bytes() != data:
            raise FileExistsError(f'Existing artwork preserved: {path}; use --replace only to replace it explicitly')
    output.mkdir(parents=True, exist_ok=True)
    for name, data in images.items():
        path = output / name
        if not path.exists() or path.read_bytes() != data:
            path.write_bytes(data)
    return 20


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wtd', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True, help='Assets/UI/plates/lcp output directory')
    parser.add_argument('--replace', action='store_true', help='Explicitly replace existing artwork (Setup always preserves it)')
    args = parser.parse_args()
    try:
        count = export(args.wtd, args.output, replace=args.replace)
    except (OSError, ValueError, struct.error, zlib.error) as error:
        parser.exit(1, f'LCP artwork export failed: {error}\n')
    print(f'Exported {count} LCP plate faces and five glyph atlases to {args.output}')


if __name__ == '__main__':
    main()
