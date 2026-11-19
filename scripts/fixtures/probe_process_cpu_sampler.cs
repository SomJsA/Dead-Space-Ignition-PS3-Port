using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;

// CPU counters only: never suspend a thread, request its context, or read memory.
public static class IgnitionProbeProcessCpuSampler {
    [DllImport("kernel32.dll", SetLastError=true)] static extern IntPtr OpenThread(uint access, bool inherit, uint tid);
    [DllImport("kernel32.dll")] static extern uint GetProcessIdOfThread(IntPtr thread);
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool GetThreadTimes(IntPtr thread, out long created, out long exited, out long kernel, out long user);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
    sealed class Tracked {
        public uint Id; public IntPtr Handle; public int Failures;
        public int State=-1, Wait=-1; public long StateTick; public ulong StartAddress;
        public readonly List<long[]> Rows = new List<long[]>();
    }
    public static object Sample(int pid, int seconds, string prefix) {
        using (Process process = Process.GetProcessById(pid)) {
            if (!String.Equals(process.ProcessName, "DSIgnitionProbe", StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("Only DSIgnitionProbe is allowed");
            var threads = new Dictionary<uint, Tracked>();
            var summaries = new List<object>();
            long frequency = Stopwatch.Frequency, started = Stopwatch.GetTimestamp();
            double elapsed = 0, nextRefresh = 0;
            process.Refresh(); double processBefore = process.TotalProcessorTime.TotalSeconds;
            var watch = Stopwatch.StartNew();
            try {
                while (watch.Elapsed.TotalSeconds < seconds && !process.HasExited) {
                    if (watch.Elapsed.TotalSeconds >= nextRefresh) {
                        process.Refresh();
                        foreach (ProcessThread item in process.Threads) {
                            uint id = (uint)item.Id;
                            Tracked tracked;
                            if (!threads.TryGetValue(id, out tracked)) {
                                IntPtr handle = OpenThread(0x0800, false, id); // query-limited only
                                if (handle == IntPtr.Zero) continue;
                                if (GetProcessIdOfThread(handle) != (uint)pid) { CloseHandle(handle); continue; }
                                tracked = new Tracked { Id=id, Handle=handle };
                                try { tracked.StartAddress=(ulong)item.StartAddress.ToInt64(); } catch { }
                                threads.Add(id, tracked);
                            }
                            try {
                                tracked.State=(int)item.ThreadState;
                                tracked.Wait=item.ThreadState==System.Diagnostics.ThreadState.Wait ? (int)item.WaitReason : -1;
                                tracked.StateTick=Stopwatch.GetTimestamp();
                            } catch { tracked.State=-1; tracked.Wait=-1; }
                        }
                        nextRefresh = watch.Elapsed.TotalSeconds + .1;
                    }
                    foreach (Tracked item in threads.Values) {
                        long created, exited, kernel, user;
                        long tick = Stopwatch.GetTimestamp(), cpu = -1;
                        if (GetThreadTimes(item.Handle, out created, out exited, out kernel, out user)) cpu = kernel + user;
                        else item.Failures++;
                        item.Rows.Add(new long[] { tick, cpu, item.State, item.Wait, item.StateTick });
                    }
                    if (!File.Exists(prefix + ".ready.json"))
                        File.WriteAllText(prefix + ".ready.json", "{\"pid\":" + pid + ",\"started_timestamp\":" + started + ",\"timestamp_frequency\":" + frequency + ",\"mode\":\"cpu-only-no-suspend\"}");
                    Thread.Sleep(5);
                }
                elapsed = watch.Elapsed.TotalSeconds;
                foreach (Tracked item in threads.Values) {
                    string path = prefix + "-thread-" + item.Id + ".csv";
                    using (var output = new StreamWriter(path, false)) {
                        output.WriteLine("timestamp_ticks,thread_cpu_100ns,rva,external_caller_rva,module,thread_state,wait_reason,state_observed_ticks");
                        foreach (long[] row in item.Rows) output.WriteLine(row[0] + "," + row[1] + ",0,0,cpu-only," + row[2] + "," + row[3] + "," + row[4]);
                    }
                    summaries.Add(new { tid=item.Id, samples=item.Rows.Count, timeline_file=path,
                        cpu_time_query_failures=item.Failures, start_address=item.StartAddress.ToString("X") });
                }
            } finally { foreach (Tracked item in threads.Values) CloseHandle(item.Handle); }
            process.Refresh(); double processAfter = process.TotalProcessorTime.TotalSeconds;
            return new { pid, seconds, actual_elapsed_seconds=elapsed, timestamp_frequency=frequency,
                image_base=((ulong)process.MainModule.BaseAddress.ToInt64()).ToString("X"), image_bytes=process.MainModule.ModuleMemorySize,
                started_timestamp=started, threads=summaries,
                process_cpu_seconds=processAfter-processBefore,
                mode="cpu-only-no-suspend", scope="GetThreadTimes cumulative CPU; no instruction/context samples" };
        }
    }
}
