"""A decoder cue must never be silently associated with the wrong movie."""
from copy import deepcopy
from pathlib import Path
import struct
import tempfile
import unittest

try:
    from .movie_clock import map_observation, movie_headers
except ImportError:
    from movie_clock import map_observation, movie_headers


class MovieClockTests(unittest.TestCase):
    def setUp(self):
        self.movie = dict(file='comic1_4.bik', width=1280, height=720, frames=1527,
                          rate_numerator=24, rate_denominator=1, file_bytes_minus_8=31823160)
        words = [1280, 720, 1527, 801, 800, 24, 1, 0, 1024, 0, 31823160] + [0] * 21
        self.sample = dict(wall_seconds=0.0, active=1, handle='0x15E589C0', speed='1', header_words=words)

    def test_identity_rate_and_position_come_from_native_words(self):
        last = deepcopy(self.sample)
        last.update(wall_seconds=2.0)
        last['header_words'][3:5] = [849, 848]
        mapped = map_observation({'records': [self.sample, last]}, [self.movie])
        self.assertEqual(mapped['records'][0]['movie'], 'comic1_4.bik')
        self.assertAlmostEqual(mapped['records'][0]['decoder_position_seconds'], 800 / 24)
        self.assertEqual(mapped['observed_decoder_frames_per_wall_second'], 24)
        self.assertFalse(mapped['host_timer_used_for_cue_position'])
        self.assertFalse(mapped['presented_frame_alignment_verified'])

    def test_paused_and_accelerated_samples_do_not_use_speed_as_elapsed_position(self):
        first = deepcopy(self.sample)
        first['speed'] = '2'
        last = deepcopy(first)
        last['wall_seconds'] = 2.0
        paused = map_observation({'records': [first, last]}, [self.movie])
        self.assertEqual(paused['observed_decoder_frames_per_wall_second'], 0)
        self.assertEqual(paused['records'][0]['decoder_position_seconds'], paused['records'][1]['decoder_position_seconds'])
        last['header_words'][3:5] = [897, 896]
        fast = map_observation({'records': [first, last]}, [self.movie])
        self.assertEqual(fast['observed_decoder_frames_per_wall_second'], 48)
        self.assertAlmostEqual(fast['records'][1]['decoder_position_seconds'], 896 / 24)

    def test_unknown_ambiguous_truncated_and_impossible_frames_are_rejected(self):
        with self.assertRaises(ValueError):
            map_observation({'records': [self.sample]}, [])
        with self.assertRaises(ValueError):
            map_observation({'records': [self.sample]}, [self.movie, dict(self.movie, file='different.bik')])
        for words in ([1], self.sample['header_words'][:3] + [9999] + self.sample['header_words'][4:]):
            with self.assertRaises(ValueError):
                map_observation({'records': [dict(self.sample, header_words=words)]}, [self.movie])

    def test_inactive_handle_is_not_interpreted(self):
        sample = {key: self.sample[key] for key in ('wall_seconds', 'handle', 'speed')}
        sample['active'] = 0
        mapped = map_observation({'records': [sample]}, [self.movie])
        self.assertNotIn('movie', mapped['records'][0])
        self.assertIsNone(mapped['observed_decoder_frames_per_wall_second'])

    def test_original_header_magic_file_length_and_nonzero_rate_are_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'test.bik'
            header = [int.from_bytes(b'BIKi', 'little'), 32, 48, 0, 48, 1280, 720, 24, 1, 0]
            path.write_bytes(struct.pack('<10I', *header))
            self.assertEqual(movie_headers(path.parent)[0]['frames'], 48)
            for index, value in ((0, 0), (1, 31), (7, 0), (8, 0)):
                bad = header.copy()
                bad[index] = value
                path.write_bytes(struct.pack('<10I', *bad))
                with self.assertRaises(ValueError):
                    movie_headers(path.parent)


if __name__ == '__main__':
    unittest.main()
