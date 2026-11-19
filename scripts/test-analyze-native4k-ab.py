"""Hand-calculated checks for the benchmark window and tail definitions."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from PIL import Image

spec = importlib.util.spec_from_file_location('native_ab', Path(__file__).with_name('analyze-native4k-ab.py'))
analysis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(analysis)


class WindowTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.original_root = analysis.ROOT
        analysis.ROOT = self.root
        (self.root/'test.exe').write_bytes(b'synthetic test image identity')
        Image.new('1',(3840,2160)).save(self.root/'frame.png')
        flags = dict(D3D12_IGNITION_SCALE='3', SPU_FLOAT_RZ='1', SPU_MFC_LOOKUP_CACHE='1',
                     DSIGN_GEOMETRY_EXTRA='1', D3D12_FRAME_GAP_MS='1', D3D12_GPU_TIMESTAMPS='1')
        scene = dict(session=dict(flags=flags,max_fps=60,executable=str(self.root/'test.exe'),
            executable_sha256=hashlib.sha256((self.root/'test.exe').read_bytes()).hexdigest(),
            stderr=str(self.root/'stderr.log')), seconds=20,cpu_window_seconds=20.2,
            clock_start_ticks=1000000000000,clock_frequency=10000000,
            samples=[dict(speed=1,presents=999)],cpu_threads=[dict(average_cores=.5)],
            begin=dict(source=str(self.root/'frame.png'),path='frame.png'),
            end=dict(source=str(self.root/'frame.png'),path='frame.png'))
        (self.root/'scene.json').write_text(json.dumps(scene))
        (self.root/'wrapper.json').write_text(json.dumps(dict(outcome='verified',stress_input=True)))
        self.result = dict(measurement='scene.json',wrapper='wrapper.json',label='reference')

    def tearDown(self):
        analysis.ROOT = self.original_root
        self.temp.cleanup()

    def log(self, removed=(), missing_line=None):
        lines=['[NATIVE-RES] guest=1280x720 output=3840x2160 scale=3 geometry_rasterization=1']
        previous = 0
        for n in range(1,1011): # 20.2 seconds are recorded; only 20 may be analyzed.
            if n in removed:
                continue
            if n != missing_line:
                lines.append(f'[FRAME_GAP] gap_ms={(n-previous)*20:.3f} qpc_seconds={100000+n*.02:.6f} speed=1x present_ms=0.2 prior_fence_ms=0.1')
            previous = n
        lines += ['[GPU_BATCH] batch=1 gpu_ms=0.1 submit_qpc=100001.0 collect_qpc=100001.1',
                  '[GPU_TIMING] collected=1010 mean_ms=0.1 max_ms=0.1 invalid=0 skipped=0']
        (self.root/'stderr.log').write_text('\n'.join(lines)+'\n')

    def test_exact_twenty_seconds_not_reader_overshoot_or_display_buckets(self):
        self.log()
        r = analysis.analyze(self.result)
        self.assertEqual(r['actual_window_seconds'],20)
        self.assertEqual(r['present_count_in_window'],1000)
        self.assertEqual(r['mean_fps'],50)
        self.assertEqual(r['one_percent_low_fps'],50)
        self.assertEqual(r['worst_rolling_one_second_fps'],50)
        self.assertEqual(r['long_frames_50ms'],0)

    def test_one_200ms_stall_has_hand_calculated_tail(self):
        self.log(removed=range(251,260))
        r = analysis.analyze(self.result)
        self.assertEqual(r['present_count_in_window'],991)
        self.assertEqual(r['mean_fps'],49.55)
        self.assertAlmostEqual(r['one_percent_low_fps'],1000/38)
        self.assertEqual(r['frame_ms']['p99'],20)
        self.assertEqual(r['worst_rolling_one_second_fps'],41)
        self.assertEqual(r['long_frames_50ms'],1)

    def test_missing_frame_record_is_rejected(self):
        self.log(missing_line=100)
        with self.assertRaisesRegex(AssertionError,'Missing frame record'):
            analysis.analyze(self.result)

    def test_gpu_sum_requires_every_batch_in_the_present_interval(self):
        self.log()
        path=self.root/'stderr.log'
        original=path.read_text().splitlines()
        lines=[]
        n=0
        for line in original:
            if line.startswith('[FRAME_GAP]'):
                n+=1
                line+=f' batch={2*n} gpu_valid=1 gpu_batch={2*n-1} gpu_ms=1.5'
                if n!=100: # deliberately omit one current batch timestamp
                    lines.append(f'[GPU_BATCH] batch={2*n} gpu_ms=0.25 submit_qpc={100000+n*.02-.001:.6f} collect_qpc={100000+n*.02:.6f}')
            lines.append(line)
        path.write_text('\n'.join(lines)+'\n')
        r=analysis.analyze(self.result)
        self.assertEqual(r['observed_preceding_gpu_batch_ms']['mean'],1.5)
        self.assertEqual(r['complete_observed_gpu_sum_per_present_ms']['count'],998)
        self.assertEqual(r['complete_observed_gpu_sum_per_present_ms']['mean'],1.75)
        self.assertEqual(r['presents_without_complete_gpu_batch_coverage'],1)

    def test_background_cpu_subtracts_game_and_trims_at_twenty_seconds(self):
        samples=[dict(qpc_ticks=1000000000000+n*10000000,query_wall_ms=.01,
            system_kernel_100ns=n*30000000,system_user_100ns=n*10000000,
            system_idle_100ns=n*20000000,process_kernel_100ns=n*1000000,
            process_user_100ns=n*4000000,process_cycles=n*100000000,
            system_valid=True,process_valid=True,cycles_valid=True) for n in range(22)]
        scene=dict(clock_frequency=10000000,host_load=dict(samples=samples,
            logical_processors=4,processor_groups=1,limitations='synthetic'))
        r=analysis.summarize_host_load(scene,100000,100020,1000)
        self.assertEqual(r['status'],'recorded')
        self.assertEqual(r['covered_seconds'],20)
        self.assertEqual(r['system_cpu_percent']['mean'],50)
        self.assertEqual(r['game_cpu_percent']['mean'],12.5)
        self.assertEqual(r['estimated_background_cpu_percent']['mean'],37.5)
        self.assertEqual(r['game_cpu_ms_per_present'],10)
        self.assertEqual(r['game_raw_cycles_per_present'],2000000)

    def test_reverse_pair_order_and_mismatch_are_reported_without_dropping_trials(self):
        def row(label,mean,p90):
            return dict(label=label,profile=label,mean_fps=40 if label=='reference' else 44,
                one_percent_low_fps=30,long_frames_50ms=0,
                host_load=dict(status='recorded',covered_seconds=20,
                    estimated_background_cpu_percent=dict(mean=mean,p90=p90)))
        candidate,reference=row('candidate',30,40),row('reference',20,25)
        r=analysis.compare_pair(candidate,reference)
        self.assertEqual(r['order'],['candidate','reference'])
        self.assertAlmostEqual(r['mean_fps_change_percent'],10)
        self.assertEqual(r['host_load_check']['status'],'large-aggregate-cpu-mismatch')


if __name__ == '__main__':
    unittest.main()
