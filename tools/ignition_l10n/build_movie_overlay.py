"""Build explicit native-clock cue sidecars; movies and user workbooks stay read-only.

Chinese glyphs use Swei Shear Sans. Latin glyphs are copied from the game's
original subtitle FONT atlas, preserving the requested default English face.
Sample-derived timing is always flagged draft and requires an explicit opt-in.
"""
from __future__ import annotations
import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import struct

from PIL import Image, ImageDraw, ImageFont
try:
    from .audit_assets import decode_texture
    from .fonts import GLYPH_ALIASES, missing_font_characters
    from .formats import Bundle, align, read_fonts, read_images, sha
    from .movie_clock import movie_headers, signature
except ImportError:
    from audit_assets import decode_texture
    from fonts import GLYPH_ALIASES, missing_font_characters
    from formats import Bundle, align, read_fonts, read_images, sha
    from movie_clock import movie_headers, signature

ELF_SHA = '9b912b568c105e18b51b22199d4e37a61e9859ef7f903e47fee4c28082c4c140'


class MixedFace:
    def __init__(self, chinese: Path, native: Path):
        self.bundle = Bundle.read(native)
        self.font = next(f for f in read_fonts(self.bundle.ptex) if f['key'] == 0xE834FAFE)
        self.size = struct.unpack_from('>I', self.font['descriptor'], 20)[0]
        self.face = ImageFont.truetype(str(chinese), self.size)
        self.ascent = self.face.getmetrics()[0]
        self.original = {g[1]: g for g in self.font['glyphs']}
        frames, self.textures = read_images(self.bundle.ptex)
        self.frames = {f['key']: f for f in frames}
        self.pages, self.cache = {}, {}
        self.chinese_path = chinese

    def glyph(self, ch):
        if ch in self.cache:
            return self.cache[ch]
        code = ord(ch)
        if code in self.original:
            g = self.original[code]
            bearing_x, bearing_y = (v if v < 32768 else v - 65536 for v in (g[6], g[8]))
            tile = None
            if g[4] and g[5]:
                frame = self.frames[g[0]]
                points = struct.unpack('>8f', frame['points'])
                if points[0] != 0 or points[1] != 0:
                    raise ValueError('Native font frame origin differs; do not guess glyph crop')
                index = frame['texture']
                if index not in self.pages:
                    self.pages[index] = decode_texture(self.bundle, self.textures[index])
                page = self.pages[index]
                if g[2] + g[4] > page.width or g[3] + g[5] > page.height:
                    raise ValueError('Original Latin glyph exceeds its native page')
                tile = page.crop((g[2], g[3], g[2] + g[4], g[3] + g[5]))
            result = tile, bearing_x, bearing_y, g[7]
        else:
            char = chr(GLYPH_ALIASES.get(code, code))
            if ch.isspace():
                result = None, 0, 0, round(self.face.getlength(char))
            else:
                left, top, right, bottom = self.face.getbbox(char, stroke_width=1)
                tile = Image.new('RGBA', (right-left, bottom-top))
                ImageDraw.Draw(tile).text((-left, -top), char, font=self.face, fill='white', stroke_width=1, stroke_fill='black')
                result = tile, left, self.ascent-top, round(self.face.getlength(char))
        self.cache[ch] = result
        return result

    def render(self, text: str, width: int) -> Image.Image:
        codes = {ord(c) for c in text if c != '\n'} - self.original.keys()
        if missing_font_characters(self.chinese_path, codes):
            raise ValueError('Chosen Chinese font lacks a cue character')
        lines, current, advance = [], [], 0
        for ch in text:
            if ch == '\n':
                lines.append(current); current, advance = [], 0
                continue
            glyph = self.glyph(ch)
            if advance + glyph[3] > width - 36 and current:
                lines.append(current); current, advance = [], 0
            current.append((advance, glyph)); advance += glyph[3]
        lines.append(current)
        line_height = self.size + 14
        height = len(lines) * line_height + 16
        if height > 512:
            raise ValueError('Cue text exceeds bounded overlay tile height')
        image = Image.new('RGBA', (width, height), (0, 0, 0, 184))
        for row, line in enumerate(lines):
            baseline = 8 + self.ascent + row * line_height
            for x, (tile, bx, by, advance) in line:
                if tile:
                    position = (18 + x + bx, baseline - by)
                    if position[0] < 0 or position[1] < 0 or position[0]+tile.width > width or position[1]+tile.height > height:
                        raise ValueError('Cue glyph clips its tile; increase layout bounds')
                    image.alpha_composite(tile, position)
        return image


def encode(cues: list[dict], face: MixedFace) -> tuple[bytes, list[dict]]:
    if not 1 <= len(cues) <= 32:
        raise ValueError('Native immutable cue cache supports 1..32 records')
    data = bytearray(64 + len(cues) * 64)
    reports, combined = [], 0
    for i, cue in enumerate(cues):
        movie = cue['header']
        image = face.render(cue['translation'], movie['width'] - 40)
        offset = align(len(data), 64)
        data.extend(bytes(offset-len(data)))
        rgba = image.tobytes()
        data.extend(rgba)
        words = [*signature(movie), cue['first'], cue['end'], 20, 20,
                 image.width, image.height, offset, len(rgba), cue['flags'], 0]
        if not 0 <= cue['first'] < cue['end'] <= movie['frames']:
            raise ValueError('Cue interval exceeds original movie')
        struct.pack_into('<16I', data, 64+i*64, *words)
        combined |= cue['flags']
        reports.append({k: v for k, v in cue.items() if k != 'header'} | {
            'movie': movie['file'], 'header_signature': signature(movie),
            'tile_width': image.width, 'tile_height': image.height,
            'rgba_sha256': sha(rgba)})
    if len(data) > 64 * 1024 * 1024:
        raise ValueError('Cue binary exceeds bounded native parser size')
    struct.pack_into('<8s6I', data, 0, b'IGCUE001', len(data), len(cues), 64, 64, 64+len(cues)*64, combined)
    data[32:64] = bytes.fromhex(ELF_SHA)
    return bytes(data), reports


def build(review: Path, movies: Path, chinese: Path, english: Path, out: Path,
          allow_draft=False, probe_fixture=False) -> dict:
    if out.exists():
        raise FileExistsError('Existing cue builds and user edits are preserved')
    audited = json.loads(review.read_text(encoding='utf-8-sig'))
    headers = {h['file'].lower(): h for h in movie_headers(movies)}
    face = MixedFace(chinese, english)
    cues, retained, hashes = [], [], {}
    for rows in audited['review_sheets'].values():
        for row in rows:
            if not row['id'].startswith('VIDEO:'):
                continue
            name = Path(row['resource']).name.lower()
            if name not in headers or sha(row['source_display'].encode('utf-8')) != row['source_sha256']:
                raise ValueError('Review source or movie identity differs')
            if name not in hashes:
                with (movies / name).open('rb') as stream:
                    digest = hashlib.sha256()
                    for block in iter(lambda: stream.read(1024 * 1024), b''):
                        digest.update(block)
                    hashes[name] = digest.hexdigest()
            if hashes[name] != row['resource_sha256']:
                raise ValueError('Original movie changed after review extraction')
            if row['status'] in ('保留原图', '保留原文'):
                retained.append(row['id'])
                continue
            translated = row['human'] if row['status'] == '已校对' else row['machine']
            if not translated.strip() or '\0' in translated:
                raise ValueError('Movie translation missing or contains NUL')
            if not allow_draft:
                raise ValueError('2-fps sample boundaries are draft; use explicit --allow-draft for experimental output')
            times = [Fraction(str(t)) for t in row['sample_seconds']]
            if not times:
                raise ValueError('No source movie samples for timing candidate')
            h = headers[name]
            rate = Fraction(h['rate_numerator'], h['rate_denominator'])
            first = int(min(times) * rate)
            end = min(h['frames'], int((max(times) + Fraction(1, 2)) * rate))
            cues.append({'id': row['id'], 'header': h, 'first': first, 'end': end,
                         'translation': translated, 'translation_status': row['status'],
                         'source_resource_sha256': hashes[name], 'flags': 1,
                         'timing': 'Provisional nominal 2-fps sample span, not verified frame boundaries'})
    binary, reports = encode(cues, face)
    result = {'format': 1, 'scope': 'Experimental native-clock supplementary video labels; baked original pixels remain intact. Not all video artwork translated or visually accepted.',
              'review_sha256': sha(review.read_bytes()), 'chinese_font_sha256': sha(chinese.read_bytes()),
              'english': {'source_sha256': sha(english.read_bytes()), 'font_key': 'E834FAFE',
                          'font_height': face.size, 'glyphs': 'original native subtitle atlas and advances'},
              'binary_sha256': sha(binary), 'bytes': len(binary), 'cues': reports,
              'retained_original_artwork': retained, 'movie_resources_modified': False,
              'timing_approved': False, 'native_visual_acceptance': False}
    fixture = None
    if probe_fixture:
        fixture, fixture_reports = encode([{'id': 'SYNTHETIC:comic1_4-font-clock-test',
            'header': headers['comic1_4.bik'], 'first': 48, 'end': 480, 'flags': 2,
            'translation': '视频汉化同步测试\nID 已编码。F. Delille', 'timing': 'Synthetic probe fixture, never production translation'}], face)
        result['probe_fixture'] = {'binary_sha256': sha(fixture), 'cues': fixture_reports}
    out.mkdir(parents=True)
    (out / 'movie-cues.bin').write_bytes(binary)
    if fixture:
        (out / 'probe-fixture.bin').write_bytes(fixture)
    (out / 'manifest.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--review', type=Path, required=True)
    p.add_argument('--movies', type=Path, required=True)
    p.add_argument('--chinese-font', type=Path, required=True)
    p.add_argument('--english-resource', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--allow-draft', action='store_true')
    p.add_argument('--probe-fixture', action='store_true')
    a = p.parse_args()
    r = build(a.review, a.movies, a.chinese_font, a.english_resource, a.out, a.allow_draft, a.probe_fixture)
    print(json.dumps({'cues': len(r['cues']), 'retained_original': len(r['retained_original_artwork']), 'bytes': r['bytes'], 'sha256': r['binary_sha256']}))
