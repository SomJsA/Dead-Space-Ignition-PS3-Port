using System;
using System.Diagnostics;
using System.Runtime.InteropServices;

// Query-only counters. No thread suspension, affinity, priority or power change.
public sealed class IgnitionProbeHostLoad : IDisposable {
    [DllImport("kernel32.dll", SetLastError=true)] static extern IntPtr OpenProcess(uint access, bool inherit, uint pid);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
    [DllImport("kernel32.dll")] static extern uint GetProcessId(IntPtr handle);
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool GetSystemTimes(out ulong idle, out ulong kernel, out ulong user);
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool GetProcessTimes(IntPtr process, out ulong created, out ulong exited, out ulong kernel, out ulong user);
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool QueryProcessCycleTime(IntPtr process, out ulong cycles);
    [DllImport("kernel32.dll")] static extern uint GetActiveProcessorCount(ushort group);
    [DllImport("kernel32.dll")] static extern ushort GetActiveProcessorGroupCount();
    readonly IntPtr process;
    readonly uint pid;
    public readonly uint logical_processors;
    public readonly ushort processor_groups;

    public sealed class Sample {
        public long qpc_ticks {get;set;}
        public double query_wall_ms {get;set;}
        public ulong system_idle_100ns {get;set;}
        public ulong system_kernel_100ns {get;set;}
        public ulong system_user_100ns {get;set;}
        public ulong process_kernel_100ns {get;set;}
        public ulong process_user_100ns {get;set;}
        public ulong process_cycles {get;set;}
        public bool system_valid {get;set;}
        public bool process_valid {get;set;}
        public bool cycles_valid {get;set;}
    }

    public IgnitionProbeHostLoad(uint targetPid) {
        pid=targetPid;
        process=OpenProcess(0x1000,false,pid); // PROCESS_QUERY_LIMITED_INFORMATION
        if(process==IntPtr.Zero || GetProcessId(process)!=pid)
            throw new InvalidOperationException("Cannot query the owned Probe process");
        logical_processors=GetActiveProcessorCount(0xffff);
        processor_groups=GetActiveProcessorGroupCount();
    }

    public Sample Capture() {
        long begin=Stopwatch.GetTimestamp();
        ulong idle,kernel,user,created,exited,pkernel,puser,cycles;
        bool systemValid=GetSystemTimes(out idle,out kernel,out user);
        bool processValid=GetProcessTimes(process,out created,out exited,out pkernel,out puser);
        bool cyclesValid=QueryProcessCycleTime(process,out cycles);
        long end=Stopwatch.GetTimestamp();
        return new Sample {qpc_ticks=begin+(end-begin)/2,query_wall_ms=(end-begin)*1000.0/Stopwatch.Frequency,
            system_idle_100ns=idle,system_kernel_100ns=kernel,system_user_100ns=user,
            process_kernel_100ns=pkernel,process_user_100ns=puser,process_cycles=cycles,
            system_valid=systemValid,process_valid=processValid,cycles_valid=cyclesValid};
    }

    public void Dispose(){CloseHandle(process);}
}
