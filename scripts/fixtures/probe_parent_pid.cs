using System;
using System.Runtime.InteropServices;

// Read only the parent PID of a candidate already checked by executable path.
// https://learn.microsoft.com/windows/win32/api/tlhelp32/ns-tlhelp32-processentry32w
public static class IgnitionProbeParentPid {
    [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)]
    struct Entry {
        public uint Size, Usage, Id; public UIntPtr Heap;
        public uint Module, Threads, Parent; public int Priority; public uint Flags;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst=260)] public string Name;
    }
    [DllImport("kernel32.dll", SetLastError=true)] static extern IntPtr CreateToolhelp32Snapshot(uint flags, uint pid);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)] static extern bool Process32FirstW(IntPtr snapshot, ref Entry entry);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)] static extern bool Process32NextW(IntPtr snapshot, ref Entry entry);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
    public static uint Get(uint pid) {
        IntPtr snapshot = CreateToolhelp32Snapshot(2, 0);
        if (snapshot == new IntPtr(-1)) throw new System.ComponentModel.Win32Exception();
        try {
            var entry = new Entry { Size=(uint)Marshal.SizeOf(typeof(Entry)) };
            if (Process32FirstW(snapshot, ref entry)) do {
                if (entry.Id == pid) return entry.Parent;
            } while (Process32NextW(snapshot, ref entry));
            return 0;
        } finally { CloseHandle(snapshot); }
    }
}
