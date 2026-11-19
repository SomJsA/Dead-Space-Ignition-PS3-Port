"""Lossless DDS transport for native non-font BC1/2/3 texture pages.

This only moves already encoded blocks. It does not redraw images, translate
pixels, recompress unrelated pages, or change native atlas/frame/layout metadata.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct

try:
    from .formats import Bundle, read_fonts, read_images, sha, validate_relo
except ImportError:
    from formats import Bundle, read_fonts, read_images, sha, validate_relo


FOURCC = {0x86: b'DXT1', 0x87: b'DXT3', 0x88: b'DXT5'}


def read_bundle(path: Path) -> Bundle:
    if path.suffix.lower() == '.stz':
        return Bundle.read(path)
    if path.suffix.lower() == '.dat':
        return Bundle.read_raw(path)
    raise ValueError('Expected STZ or DAT/REL/GPU native resource')


def stream_hashes(bundle: Bundle) -> dict:
    return {name: sha(getattr(bundle, name))
            for name in ('original', 'ptex', 'relo', 'texture')}


def page_info(bundle: Bundle, index: int) -> dict:
    frames, textures = read_images(bundle.ptex)
    if not 0 <= index < len(textures):
        raise ValueError('Unknown native texture index')
    desc = textures[index]
    gcm = desc['gcm']
    fmt = gcm[0] & 0x9f
    if fmt not in FOURCC or gcm[1:4] != b'\x01\x02\x00':
        raise ValueError('Only native single-mip, 2D BC1/2/3 pages are supported')
    width, height, depth = struct.unpack_from('>HHH', gcm, 8)
    if not 0 < width <= 4096 or not 0 < height <= 4096 or depth != 1:
        raise ValueError('Unsupported native page dimensions/depth')
    if struct.unpack_from('>I', gcm, 16)[0] != 0:
        raise ValueError('Unexpected compressed native page pitch')
    size = ((width + 3) // 4) * ((height + 3) // 4) * (8 if fmt == 0x86 else 16)
    start = desc['offset']
    if start < 0 or start + size > len(bundle.texture):
        raise ValueError('Native compressed page exceeds texture stream')
    # Refuse aliases and overlapping pages, including a page starting inside
    # an earlier page. Unknown formats cannot provide a safe preceding extent.
    for other_index, other in enumerate(textures):
        if other_index == index:
            continue
        other_fmt = other['gcm'][0] & 0x9f
        ow, oh, od = struct.unpack_from('>HHH', other['gcm'], 8)
        if other['gcm'][1:4] != b'\x01\x02\x00' or not ow or not oh or od != 1:
            raise ValueError('Cannot establish independent single-mip page extents')
        if other_fmt in FOURCC:
            other_size = ((ow + 3) // 4) * ((oh + 3) // 4) * (8 if other_fmt == 0x86 else 16)
        elif other_fmt == 0x85 and other['gcm'][0] & 0x20:
            other_size = (struct.unpack_from('>I', other['gcm'], 16)[0] or ow * 4) * oh
        else:
            raise ValueError('Cannot establish independent page extents for this resource')
        if other['offset'] < 0 or other['offset'] + other_size > len(bundle.texture):
            raise ValueError('Adjacent native page exceeds texture stream')
        if max(start, other['offset']) < min(start + size, other['offset'] + other_size):
            raise ValueError('Native texture pages overlap or alias')
    glyph_keys = {glyph[0] for font in read_fonts(bundle.ptex) for glyph in font['glyphs']}
    associated = [frame for frame in frames if frame['texture'] == index]
    if any(frame['key'] in glyph_keys for frame in associated):
        raise ValueError('Font atlas pages are protected; use the font builder')
    return {'index': index, 'offset': start, 'bytes': size, 'width': width,
            'height': height, 'fourcc': FOURCC[fmt].decode('ascii'),
            'gcm_descriptor': gcm.hex(),
            'frame_keys': [f'{frame["key"]:08X}' for frame in associated],
            'payload_sha256': sha(bundle.texture[start:start + size]),
            'dds': f'page-{index:03d}.dds'}


def dds_header(page: dict) -> bytes:
    header = [124, 0x81007, page['height'], page['width'], page['bytes'], 0, 0] + [0] * 11
    header += [32, 4, int.from_bytes(page['fourcc'].encode('ascii'), 'little'), 0, 0, 0, 0, 0]
    header += [0x1000, 0, 0, 0, 0]
    return b'DDS ' + struct.pack('<31I', *header)


def dds_payload(data: bytes, page: dict) -> bytes:
    if len(data) != 128 + page['bytes'] or data[:4] != b'DDS ':
        raise ValueError('DDS length/magic differs; only a single encoded page is accepted')
    h = struct.unpack_from('<31I', data, 4)
    if (h[0] != 124 or h[1] & 0x81007 != 0x81007
            or h[2:5] != (page['height'], page['width'], page['bytes'])
            or h[5] not in (0, 1) or h[6] not in (0, 1)
            or h[18:21] != (32, 4, int.from_bytes(page['fourcc'].encode('ascii'), 'little'))
            or any(h[21:26]) or h[26] != 0x1000 or any(h[27:30])):
        raise ValueError('DDS dimensions/format/caps differ from the native single-page texture')
    return data[128:]


def export_pages(source: Path, output: Path, indices: list[int] | None = None) -> dict:
    source, output = source.resolve(), output.resolve()
    if output.exists():
        raise FileExistsError('Existing DDS exports are preserved; choose a new directory')
    if source.parent == output or source.parent in output.parents:
        raise ValueError('Export outside the native source resource directory')
    bundle = read_bundle(source)
    validate_relo(bundle.ptex, bundle.relo)
    frames, textures = read_images(bundle.ptex)
    if indices is None:
        glyphs = {g[0] for font in read_fonts(bundle.ptex) for g in font['glyphs']}
        protected = {f['texture'] for f in frames if f['key'] in glyphs}
        indices = [i for i, desc in enumerate(textures)
                   if i not in protected and desc['gcm'][0] & 0x9f in FOURCC]
    if not indices or len(indices) != len(set(indices)):
        raise ValueError('Select at least one distinct non-font compressed page')
    pages = [page_info(bundle, index) for index in sorted(indices)]
    result = {'format': 1, 'source': str(source), 'source_file': source.name,
              'container_type': 'stz' if bundle.header else 'raw',
              'source_stream_sha256': stream_hashes(bundle), 'pages': pages,
              'scope': 'Whole native texture pages. Every listed frame on an edited page is affected. Font pages are protected. This is encoded-block transport, not pixel translation or visual verification.'}
    output.mkdir(parents=True)
    for page in pages:
        payload = bundle.texture[page['offset']:page['offset'] + page['bytes']]
        (output / page['dds']).write_bytes(dds_header(page) + payload)
    (output / 'manifest.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return result


def import_pages(manifest: Path, output: Path) -> dict:
    manifest, output = manifest.resolve(), output.resolve()
    if output.exists():
        raise FileExistsError('Existing native outputs are preserved; choose a new directory')
    info = json.loads(manifest.read_text(encoding='utf-8-sig'))
    source = Path(info['source']).resolve()
    if source.parent == output or source.parent in output.parents:
        raise ValueError('Import outside the native source resource directory')
    bundle = read_bundle(source)
    if (info['format'] != 1 or info['source_file'] != source.name
            or info['container_type'] != ('stz' if bundle.header else 'raw')
            or stream_hashes(bundle) != info['source_stream_sha256']):
        raise ValueError('Native source or companion streams changed after DDS export')
    validate_relo(bundle.ptex, bundle.relo)
    indices = [page['index'] for page in info['pages']]
    if not indices or len(indices) != len(set(indices)):
        raise ValueError('Missing or duplicate page indices')
    texture = bytearray(bundle.texture)
    changed = []
    for page in info['pages']:
        if page != page_info(bundle, page['index']):
            raise ValueError('Native page identity, descriptor, frames or source payload changed')
        payload = dds_payload((manifest.parent / page['dds']).read_bytes(), page)
        if sha(payload) != page['payload_sha256']:
            changed.append(page['index'])
        texture[page['offset']:page['offset'] + page['bytes']] = payload
    texture = bytes(texture)
    encoded = bundle.encode(bundle.ptex, bundle.relo, texture) if bundle.header else bundle.ptex
    output.mkdir(parents=True)
    dest = output / source.name
    dest.write_bytes(encoded)
    if not bundle.header:
        dest.with_suffix('.rel').write_bytes(bundle.relo)
        dest.with_suffix('.gpu').write_bytes(texture)
    reopened = read_bundle(dest)
    if ((reopened.ptex, reopened.relo, reopened.texture) != (bundle.ptex, bundle.relo, texture)
            or len(texture) != len(bundle.texture)):
        raise ValueError('Native output did not reopen identically')
    report = {'format': 1, 'source': str(source), 'manifest_sha256': sha(manifest.read_bytes()),
              'source_stream_sha256': stream_hashes(bundle), 'output_stream_sha256': stream_hashes(reopened),
              'changed_texture_indices': changed, 'metadata_and_layout_identical': True,
              'reopened_and_verified': True, 'pixel_translation_performed': False,
              'visual_verification': 'pending', 'output': str(dest)}
    (output / 'texture-import-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    exp = sub.add_parser('export')
    exp.add_argument('source', type=Path)
    exp.add_argument('--out', type=Path, required=True)
    exp.add_argument('--texture-index', type=int, action='append')
    imp = sub.add_parser('import')
    imp.add_argument('manifest', type=Path)
    imp.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'export':
        result = export_pages(args.source, args.out, args.texture_index)
        print(json.dumps({'source': result['source_file'], 'pages': len(result['pages'])}))
    else:
        result = import_pages(args.manifest, args.out)
        print(json.dumps({key: result[key] for key in ('output', 'changed_texture_indices', 'reopened_and_verified')}))
