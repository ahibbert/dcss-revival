"""Package the notices supplied with the exact source tree, fonts and libraries."""
from pathlib import Path
import argparse
import hashlib
import json
import struct

PORTS = ('sdl2', 'sdl2-image', 'freetype', 'libpng', 'zlib', 'libjpeg-turbo',
         'libwebp', 'brotli', 'bzip2')

def font_license(path):
    """OpenType name table, Windows Unicode English license description."""
    data = path.read_bytes()
    def u16(offset):
        return struct.unpack_from('>H', data, offset)[0]
    tables = range(12, 12 + 16 * u16(4), 16)
    name = next(struct.unpack_from('>I', data, i+8)[0] for i in tables
                if data[i:i+4] == b'name')
    for i in range(name+6, name+6+12*u16(name+2), 12):
        platform, encoding, language, key, size, offset = struct.unpack_from('>6H', data, i)
        if (platform == 3 and encoding in (1, 10) and language == 0x409 and key == 13):
            start = name + u16(name+4) + offset
            text = data[start:start+size].decode('utf-16-be')
            if len(data[start:start+size]) == size and 'Bitstream' in text and 'Permission' in text:
                return text.encode('utf-8')
    raise ValueError(f'No valid English license description in {path.name}')

def notices(src, deps):
    game = src/'crawl-ref'/'source'
    docs = {'DCSS-LICENSE.txt': (src/'LICENSE').read_bytes(),
            'RLTiles.txt': (game/'rltiles'/'license.txt').read_bytes(),
            'Lua.txt': (src/'crawl-ref'/'docs'/'license'/'lualicense.txt').read_bytes()}
    for port in PORTS:
        docs[port+'.txt'] = (deps/'share'/port/'copyright').read_bytes()
    for font in ('DejaVuSans','DejaVuSansMono'):
        docs[font+'.txt'] = font_license(game/'contrib'/'fonts'/(font+'.ttf'))
    for name,data in docs.items():
        if not data.strip():
            raise ValueError('Empty notice '+name)
    return docs

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('dependencies',type=Path)
    p.add_argument('destination',type=Path)
    args = p.parse_args()
    docs = notices(args.source, args.dependencies)
    target = args.destination
    target.mkdir(exist_ok=False)
    hashes = {}
    for name,data in sorted(docs.items()):
        path = target/name
        path.write_bytes(data)
        if path.read_bytes() != data:
            raise IOError('Notice mismatch '+name)
        hashes[name] = hashlib.sha256(data).hexdigest()
    (target/'SHA256.json').write_text(json.dumps(hashes,indent=2)+'\n',encoding='utf-8')
    print(f'{len(docs)} source and dependency notices verified')

if __name__=='__main__':
    main()
