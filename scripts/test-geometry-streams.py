"""Exercise mixed native chunk records, alignment and corrupt-stream rejection."""
import importlib.util
from pathlib import Path
import struct
import unittest
import zlib

spec = importlib.util.spec_from_file_location('geometry_streams', Path(__file__).with_name('predecode-geometry.py'))
codec = importlib.util.module_from_spec(spec)
spec.loader.exec_module(codec)


class GeometryStreams(unittest.TestCase):
    def test_mixed_compressed_and_raw_preserves_boundaries(self):
        chunks = [bytes([i]) * codec.CHUNK for i in range(9)] + [b'last chunk']
        records = []
        for i, chunk in enumerate(chunks):
            if i % 2:
                records.append((len(chunk), chunk))
            else:
                compressor = zlib.compressobj(wbits=-15)
                packed = compressor.compress(chunk) + compressor.flush()
                records.append((len(packed) | 0x80000000, packed))
        original = codec.pack_records(records, sum(map(len, chunks)))
        decoded = codec.decode(original)
        raw = codec.encode_raw(decoded['chunks'])
        reopened = codec.decode(raw)
        self.assertEqual(reopened['chunks'], chunks)
        self.assertEqual(reopened['compressed_chunks'], 0)
        self.assertGreater(len(reopened['groups']), 1)
        self.assertEqual(reopened['groups'][1]['offset'], codec.GROUP)

    def test_nonzero_group_padding_is_rejected(self):
        packed = bytearray(codec.encode_raw([b'A' * codec.CHUNK] * 9))
        groups = codec.decode(packed)['groups']
        packed[groups[0]['offset'] + groups[0]['bytes']] = 1
        with self.assertRaisesRegex(ValueError, 'padding'):
            codec.decode(packed)

    def test_truncation_trailing_bytes_and_false_size_are_rejected(self):
        packed = codec.encode_raw([b'geometry'])
        for bad in (packed[:-1], packed + b'\0', struct.pack('>I', 2) + packed[4:]):
            with self.subTest(data=bad), self.assertRaises(ValueError):
                codec.decode(bad)

    def test_invalid_deflate_and_chunk_overflow_are_rejected(self):
        malformed = struct.pack('>3I', 5, 1, 0x80000002) + b'xx'
        with self.assertRaises((ValueError, zlib.error)):
            codec.decode(malformed)
        with self.assertRaises(ValueError):
            codec.encode_raw([bytes(codec.CHUNK + 1)])


if __name__ == '__main__':
    unittest.main()
