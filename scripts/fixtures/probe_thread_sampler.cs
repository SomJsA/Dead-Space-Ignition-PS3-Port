using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;

public static class IgnitionProbeThreadSampler {
    [DllImport("kernel32.dll", SetLastError=true)] static extern IntPtr OpenThread(uint access, bool inherit, uint tid);
    [DllImport("kernel32.dll")] static extern uint GetProcessIdOfThread(IntPtr thread);
    [DllImport("kernel32.dll", SetLastError=true)] static extern uint SuspendThread(IntPtr thread);
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool GetThreadContext(IntPtr thread, IntPtr context);
    // THREAD_QUERY_LIMITED_INFORMATION is already included in 0x080A below.
    // FILETIME kernel/user values are cumulative 100-nanosecond CPU units:
    // https://learn.microsoft.com/windows/win32/api/processthreadsapi/nf-processthreadsapi-getthreadtimes
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool GetThreadTimes(IntPtr thread, out long created, out long exited, out long kernel, out long user);
    [DllImport("kernel32.dll", SetLastError=true)] static extern uint ResumeThread(IntPtr thread);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
    [DllImport("kernel32.dll", SetLastError=true)] static extern IntPtr OpenProcess(uint access, bool inherit, int pid);
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool ReadProcessMemory(IntPtr process, IntPtr address, byte[] buffer, UIntPtr size, out UIntPtr read);

    public static object Sample(int pid, uint tid, int seconds, string path) {
        using (Process process = Process.GetProcessById(pid)) {
            if (!String.Equals(process.ProcessName, "DSIgnitionProbe", StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("Only DSIgnitionProbe is allowed");
            ulong imageBase = (ulong)process.MainModule.BaseAddress.ToInt64();
            ulong imageEnd = imageBase + (uint)process.MainModule.ModuleMemorySize;
            List<ulong[]> codeRanges = new List<ulong[]>();
            using (BinaryReader pe = new BinaryReader(File.Open(process.MainModule.FileName, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))) {
                pe.BaseStream.Position = 0x3C; uint header = pe.ReadUInt32();
                pe.BaseStream.Position = header;
                if (pe.ReadUInt32() != 0x4550) throw new InvalidDataException("Expected PE image");
                pe.BaseStream.Position = header + 6; ushort count = pe.ReadUInt16();
                pe.BaseStream.Position = header + 20; ushort optional = pe.ReadUInt16();
                for (int i = 0; i < count; ++i) {
                    long section = header + 24 + optional + i * 40;
                    pe.BaseStream.Position = section + 8; uint size = pe.ReadUInt32(); uint rva = pe.ReadUInt32();
                    pe.BaseStream.Position = section + 36; uint flags = pe.ReadUInt32();
                    if ((flags & 0x20000000) != 0) codeRanges.Add(new ulong[] { imageBase + rva, imageBase + rva + size });
                }
            }
            List<ProcessModule> modules = new List<ProcessModule>();
            foreach (ProcessModule module in process.Modules) modules.Add(module);
            Dictionary<string, int> moduleSamples = new Dictionary<string, int>();
            List<ulong> rvas = new List<ulong>();
            List<ulong> externalCallers = new List<ulong>();
            List<long> timestamps = new List<long>();
            List<long> cpuTimes = new List<long>();
            List<string> sampledModules = new List<string>();
            List<long> suspendTicks = new List<long>();
            int cpuQueryFailures = 0;
            long startedTimestamp = 0;
            string startedUtc = null;
            double actualElapsedSeconds = 0;
            IntPtr memory = OpenProcess(0x0010, false, pid); // read-only stack snapshots
            if (memory == IntPtr.Zero) throw new System.ComponentModel.Win32Exception();
            byte[] stack = new byte[4096];
            IntPtr thread = OpenThread(0x080A, false, tid); // query, suspend and context only
            if (thread == IntPtr.Zero) { CloseHandle(memory); throw new System.ComponentModel.Win32Exception(); }
            IntPtr allocation = Marshal.AllocHGlobal(1232 + 16);
            IntPtr context = new IntPtr((allocation.ToInt64() + 15) & ~15L);
            try {
                if (GetProcessIdOfThread(thread) != (uint)pid)
                    throw new InvalidOperationException("Thread does not belong to the validated Probe");
                Stopwatch watch = Stopwatch.StartNew();
                startedTimestamp = Stopwatch.GetTimestamp() - watch.ElapsedTicks;
                startedUtc = DateTime.UtcNow.ToString("O");
                File.WriteAllText(path + ".ready.json", "{\"pid\":" + pid + ",\"tid\":" + tid + ",\"started_timestamp\":" + startedTimestamp + ",\"timestamp_frequency\":" + Stopwatch.Frequency + "}");
                while (watch.Elapsed.TotalSeconds < seconds && !process.HasExited) {
                    Marshal.WriteInt32(context, 48, 0x00100001); // AMD64 CONTEXT_CONTROL
                    long suspendStarted = Stopwatch.GetTimestamp(), suspendedTicks = 0;
                    if (SuspendThread(thread) == UInt32.MaxValue) break;
                    ulong rip = 0;
                    ulong externalCaller = 0;
                    bool read = false;
                    long timestamp = 0, cpuTime = -1;
                    try {
                        read = GetThreadContext(thread, context);
                        if (read) {
                            timestamp = Stopwatch.GetTimestamp();
                            long created, exited, kernel, user;
                            if (GetThreadTimes(thread, out created, out exited, out kernel, out user))
                                cpuTime = kernel + user;
                            else cpuQueryFailures++;
                            rip = (ulong)Marshal.ReadInt64(context, 248);
                            if (rip < imageBase || rip >= imageEnd) {
                                UIntPtr bytes;
                                IntPtr rsp = new IntPtr(Marshal.ReadInt64(context, 152));
                                if (ReadProcessMemory(memory, rsp, stack, (UIntPtr)stack.Length, out bytes)) {
                                    for (int i = 0; i + 8 <= (int)bytes.ToUInt64(); i += 8) {
                                        ulong value = BitConverter.ToUInt64(stack, i);
                                        foreach (ulong[] range in codeRanges) {
                                            if (value >= range[0] && value < range[1]) {
                                                externalCaller = value - imageBase; break;
                                            }
                                        }
                                        if (externalCaller != 0) break;
                                    }
                                }
                            }
                        }
                    }
                    finally {
                        if (ResumeThread(thread) == UInt32.MaxValue)
                            throw new System.ComponentModel.Win32Exception();
                        suspendedTicks = Stopwatch.GetTimestamp() - suspendStarted;
                    }
                    if (read) {
                        rvas.Add(rip >= imageBase && rip < imageEnd ? rip - imageBase : 0);
                        externalCallers.Add(externalCaller);
                        string name = "unmapped";
                        foreach (ProcessModule module in modules) {
                            ulong begin = (ulong)module.BaseAddress.ToInt64();
                            if (rip >= begin && rip - begin < (uint)module.ModuleMemorySize) {
                                name = module.ModuleName; break;
                            }
                        }
                        if (!moduleSamples.ContainsKey(name)) moduleSamples[name] = 0;
                        moduleSamples[name]++;
                        timestamps.Add(timestamp);
                        cpuTimes.Add(cpuTime);
                        sampledModules.Add(name);
                        suspendTicks.Add(suspendedTicks);
                    }
                    Thread.Sleep(5);
                }
                actualElapsedSeconds = watch.Elapsed.TotalSeconds;
            }
            finally { Marshal.FreeHGlobal(allocation); CloseHandle(thread); CloseHandle(memory); }
            using (StreamWriter output = new StreamWriter(path, false)) {
                output.WriteLine("# 0 ms");
                foreach (ulong rva in rvas) output.WriteLine(rva.ToString("X"));
                output.WriteLine("# " + (seconds * 1000) + " ms"); // closes prior block
            }
            using (StreamWriter output = new StreamWriter(path + ".external-callers.txt", false)) {
                output.WriteLine("# 0 ms");
                foreach (ulong rva in externalCallers) output.WriteLine(rva.ToString("X"));
                output.WriteLine("# " + (seconds * 1000) + " ms");
            }
            using (StreamWriter output = new StreamWriter(path + ".timeline.csv", false)) {
                output.WriteLine("timestamp_ticks,thread_cpu_100ns,rva,external_caller_rva,module,suspend_ticks");
                for (int i = 0; i < rvas.Count; ++i) {
                    output.WriteLine(timestamps[i] + "," + cpuTimes[i] + "," + rvas[i].ToString("X") + "," + externalCallers[i].ToString("X") + ",\"" + sampledModules[i].Replace("\"", "\"\"") + "\"," + suspendTicks[i]);
                }
            }
            return new { pid, tid, seconds, samples=rvas.Count, modules=moduleSamples,
                timeline_file=path + ".timeline.csv", timestamp_frequency=Stopwatch.Frequency,
                started_timestamp=startedTimestamp, started_utc=startedUtc,
                actual_elapsed_seconds=actualElapsedSeconds,
                cpu_time_query_failures=cpuQueryFailures,
                timeline_scope="Monotonic wall timestamps and cumulative thread CPU time; CPU deltas are valid only within this thread, not instruction-snapshot percentages",
                possible_external_caller_file=path + ".external-callers.txt",
                external_caller_scope="Heuristic first address within an executable PE section on sampled stack; not an unwound stack or CPU-time attribution",
                scope="Single-thread instruction snapshots including waits; not CPU time or gameplay FPS" };
        }
    }
}
