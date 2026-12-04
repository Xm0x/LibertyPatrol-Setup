"""Original solid-colour DDS blocks in a minimal RSC5; no LCP artwork."""
import struct
import zlib


def wtd(colour=0xf800, missing=None, empty_font=False):
    virtual = bytearray(65536)
    physical = bytearray(4 * 1024 * 1024)
    textures = [(f'plate{i}_d', 128, 64, b'DXT1', True) for i in range(20)]
    textures += [(f'letters{i}_d', 1024, 512, b'DXT3', not (empty_font or i == 4)) for i in range(5)]
    textures += [('letters4_n', 1024, 512, b'DXT3', not empty_font)]
    textures = [row for row in textures if row[0] != missing]
    struct.pack_into('<IH', virtual, 0x18, 0x50000100, len(textures))
    pixel_at = 0
    for i, (name, width, height, compression, opaque) in enumerate(textures):
        at = 0x200 + i * 0x50
        name_at = 0x2000 + i * 64
        struct.pack_into('<I', virtual, 0x100 + i * 4, 0x50000000 + at)
        struct.pack_into('<I', virtual, at + 20, 0x50000000 + name_at)
        encoded = ('pack:/' + name + '.dds\0').encode()
        virtual[name_at:name_at + len(encoded)] = encoded
        struct.pack_into('<HH4s', virtual, at + 0x1c, width, height, compression)
        struct.pack_into('<I', virtual, at + 0x48, 0x60000000 + pixel_at)
        block = struct.pack('<HHI', colour, 0, 0)
        if compression == b'DXT3':
            block = (b'\xff' if opaque else b'\0') * 8 + block
        pixels = block * (width * height // 16)
        physical[pixel_at:pixel_at + len(pixels)] = pixels
        pixel_at += len(pixels)
    flags = 256 | (1024 << 15) | (4 << 26)
    return struct.pack('<III', 0x05435352, 8, flags) + zlib.compress(virtual + physical)
