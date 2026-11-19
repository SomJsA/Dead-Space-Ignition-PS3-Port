using System;
using System.Runtime.InteropServices;
public static class IgnitionProbeThreadNames {
    [DllImport("kernel32.dll")] static extern IntPtr OpenThread(uint access,bool inherit,uint id);
    [DllImport("kernel32.dll")] static extern uint GetProcessIdOfThread(IntPtr thread);
    [DllImport("kernel32.dll")] static extern int GetThreadDescription(IntPtr thread,out IntPtr description);
    [DllImport("kernel32.dll")] static extern IntPtr LocalFree(IntPtr memory);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
    public static string Name(uint tid,uint pid) {
        IntPtr h=OpenThread(0x800,false,tid);if(h==IntPtr.Zero)return "";
        try{if(GetProcessIdOfThread(h)!=pid)return "";IntPtr text;
            if(GetThreadDescription(h,out text)<0)return "";
            try{return Marshal.PtrToStringUni(text)??"";}finally{LocalFree(text);}
        }finally{CloseHandle(h);}
    }
}
