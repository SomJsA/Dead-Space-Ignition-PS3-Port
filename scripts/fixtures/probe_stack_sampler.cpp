#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <dbghelp.h>
#include <tlhelp32.h>
#include <algorithm>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
#include <stdexcept>

// StackWalk64 uses a consistent captured stack after the target is resumed.
// https://learn.microsoft.com/windows/win32/api/dbghelp/nf-dbghelp-stackwalk64
struct Module { DWORD64 base; DWORD size; std::wstring path; };
struct Snapshot {
    CONTEXT context{}; DWORD64 stack_base=0; std::vector<unsigned char> stack;
    LONGLONG tick=0, cpu=-1, suspend_ticks=0; bool valid=false;
};
struct Row { Snapshot snapshot; std::vector<DWORD64> frames; };
static Snapshot* current_snapshot;
static std::vector<Module> modules;
static LONGLONG frequency;
static LONGLONG ticks() { LARGE_INTEGER n; QueryPerformanceCounter(&n); return n.QuadPart; }
static void require(bool value, const char* message) { if(!value) throw std::runtime_error(message); }
static std::string utf8(const std::wstring& value) {
    if(value.empty()) return {};
    int n=WideCharToMultiByte(CP_UTF8,0,value.data(),(int)value.size(),nullptr,0,nullptr,nullptr);
    std::string result(n,0); WideCharToMultiByte(CP_UTF8,0,value.data(),(int)value.size(),result.data(),n,nullptr,nullptr); return result;
}
static std::string quoted(const std::wstring& value) {
    std::string result="\"";
    for(char c:utf8(value)) { if(c=='\\'||c=='\"') result+='\\'; result+=c; }
    return result+'\"';
}
static std::wstring directory(const std::wstring& path) { return path.substr(0,path.find_last_of(L"\\/")); }
static void load_modules(DWORD pid) {
    HANDLE list=CreateToolhelp32Snapshot(TH32CS_SNAPMODULE|TH32CS_SNAPMODULE32,pid);
    require(list!=INVALID_HANDLE_VALUE,"module snapshot failed");
    MODULEENTRY32W item{};item.dwSize=sizeof(item);modules.clear();
    if(Module32FirstW(list,&item)) do { modules.push_back({(DWORD64)item.modBaseAddr,item.modBaseSize,item.szExePath}); } while(Module32NextW(list,&item));
    CloseHandle(list);require(!modules.empty(),"no target modules");
}
static const Module* module_for(DWORD64 address) {
    for(const auto& m:modules) if(address>=m.base && address-m.base<m.size) return &m;
    return nullptr;
}
static BOOL CALLBACK read_snapshot(HANDLE process,DWORD64 address,PVOID buffer,DWORD count,LPDWORD read) {
    *read=0;
    if(current_snapshot && address>=current_snapshot->stack_base && address-current_snapshot->stack_base<current_snapshot->stack.size()) {
        size_t offset=(size_t)(address-current_snapshot->stack_base);
        *read=(DWORD)std::min<size_t>(count,current_snapshot->stack.size()-offset);
        memcpy(buffer,current_snapshot->stack.data()+offset,*read);return TRUE;
    }
    const Module* module=module_for(address);
    if(!module || (DWORD64)count>module->size-(address-module->base)) return FALSE;
    SIZE_T copied=0;BOOL ok=ReadProcessMemory(process,(LPCVOID)address,buffer,count,&copied);*read=(DWORD)copied;return ok;
}
static BOOL CALLBACK symbols_callback(HANDLE process,ULONG action,ULONG64 data,ULONG64) {
    if(action!=CBA_READ_MEMORY) return FALSE;
    auto* request=(IMAGEHLP_CBA_READ_MEMORY*)data;
    return read_snapshot(process,request->addr,request->buf,request->bytes,request->bytesread);
}
static void initialize_symbols(HANDLE process,const std::wstring& search) {
    SymSetOptions(SYMOPT_DEFERRED_LOADS|SYMOPT_UNDNAME|SYMOPT_FAIL_CRITICAL_ERRORS|SYMOPT_NO_PROMPTS|SYMOPT_IGNORE_NT_SYMPATH);
    require(SymInitializeW(process,search.c_str(),TRUE)!=FALSE,"SymInitialize failed");
    require(SymRegisterCallback64(process,symbols_callback,0)!=FALSE,"SymRegisterCallback failed");
}
static Snapshot capture(HANDLE process,HANDLE thread) {
    Snapshot result;result.stack.resize(65536);result.context.ContextFlags=CONTEXT_FULL;
    LONGLONG before=ticks();
    DWORD previous=SuspendThread(thread);if(previous==DWORD(-1)) return result;
    try {
        result.valid=GetThreadContext(thread,&result.context)!=FALSE;
        result.tick=ticks();FILETIME created,exited,kernel,user;
        if(GetThreadTimes(thread,&created,&exited,&kernel,&user)) {
            ULARGE_INTEGER k,u;k.LowPart=kernel.dwLowDateTime;k.HighPart=kernel.dwHighDateTime;u.LowPart=user.dwLowDateTime;u.HighPart=user.dwHighDateTime;result.cpu=k.QuadPart+u.QuadPart;
        }
        if(result.valid) {
            MEMORY_BASIC_INFORMATION region{};result.stack_base=result.context.Rsp;
            if(VirtualQueryEx(process,(LPCVOID)result.stack_base,&region,sizeof(region))) {
                DWORD64 end=(DWORD64)region.BaseAddress+region.RegionSize;
                size_t bytes=(size_t)std::min<DWORD64>(result.stack.size(),end-result.stack_base);
                SIZE_T copied=0;
                if(ReadProcessMemory(process,(LPCVOID)result.stack_base,result.stack.data(),bytes,&copied)) result.stack.resize(copied);
                else result.stack.clear();
            } else result.stack.clear();
        }
    } catch(...) { ResumeThread(thread);throw; }
    require(ResumeThread(thread)!=DWORD(-1),"ResumeThread failed");result.suspend_ticks=ticks()-before;
    return result;
}
static std::vector<DWORD64> unwind(HANDLE process,HANDLE thread,Snapshot& snapshot) {
    std::vector<DWORD64> result;if(!snapshot.valid) return result;
    current_snapshot=&snapshot;CONTEXT context=snapshot.context;STACKFRAME64 frame{};
    frame.AddrPC={context.Rip,0,AddrModeFlat};frame.AddrStack={context.Rsp,0,AddrModeFlat};frame.AddrFrame={context.Rbp,0,AddrModeFlat};
    result.push_back(context.Rip);DWORD64 prior_pc=0,prior_sp=0;
    for(unsigned i=0;i<64;++i) {
        if(!StackWalk64(IMAGE_FILE_MACHINE_AMD64,process,thread,&frame,&context,read_snapshot,SymFunctionTableAccess64,SymGetModuleBase64,nullptr)) break;
        if(!frame.AddrPC.Offset || (frame.AddrPC.Offset==prior_pc && frame.AddrStack.Offset==prior_sp)) break;
        if(frame.AddrPC.Offset!=result.back()) result.push_back(frame.AddrPC.Offset);
        prior_pc=frame.AddrPC.Offset;prior_sp=frame.AddrStack.Offset;
    }
    current_snapshot=nullptr;return result;
}
static volatile LONG fixture_sink;
static HANDLE fixture_ready,fixture_release;
__declspec(noinline) static void fixture_c() { SetEvent(fixture_ready);WaitForSingleObject(fixture_release,2000);InterlockedIncrement(&fixture_sink); }
__declspec(noinline) static void fixture_b() { fixture_c();InterlockedIncrement(&fixture_sink); }
__declspec(noinline) static void fixture_a() { fixture_b();InterlockedIncrement(&fixture_sink); }
static DWORD WINAPI fixture_worker(void*) { fixture_a();return 0; }
static void self_test() {
    HANDLE process=GetCurrentProcess();load_modules(GetCurrentProcessId());
    wchar_t path[32768];GetModuleFileNameW(nullptr,path,32768);initialize_symbols(process,directory(path));
    fixture_ready=CreateEventW(nullptr,TRUE,FALSE,nullptr);fixture_release=CreateEventW(nullptr,TRUE,FALSE,nullptr);
    DWORD tid=0;HANDLE thread=CreateThread(nullptr,0,fixture_worker,nullptr,0,&tid);
    require(thread!=nullptr,"fixture thread failed");WaitForSingleObject(fixture_ready,2000);Sleep(10);
    Snapshot snapshot=capture(process,thread);
    SetEvent(fixture_release);require(WaitForSingleObject(thread,2000)==WAIT_OBJECT_0,"fixture thread did not exit");
    // The worker has exited: live stack memory is no longer a valid source.
    auto frames=unwind(process,thread,snapshot);bool a=false,b=false,c=false;
    for(auto pc:frames) {
        char storage[sizeof(SYMBOL_INFO)+1024]{};auto* symbol=(SYMBOL_INFO*)storage;symbol->SizeOfStruct=sizeof(SYMBOL_INFO);symbol->MaxNameLen=1024;DWORD64 offset;
        if(SymFromAddr(process,pc,&offset,symbol)) { std::string name=symbol->Name;a|=name.find("fixture_a")!=std::string::npos;b|=name.find("fixture_b")!=std::string::npos;c|=name.find("fixture_c")!=std::string::npos; }
    }
    CloseHandle(thread);CloseHandle(fixture_ready);CloseHandle(fixture_release);SymCleanup(process);
    require(snapshot.valid && a && b && c,"snapshot unwind did not recover fixture call chain after thread exit");
    printf("{\"self_test\":\"passed\",\"frames\":%zu,\"suspend_us\":%.3f}\n",frames.size(),snapshot.suspend_ticks*1e6/frequency);
}
static int sample(DWORD pid,DWORD tid,unsigned seconds,const std::wstring& expected,const std::wstring& prefix) {
    HANDLE process=OpenProcess(PROCESS_QUERY_INFORMATION|PROCESS_VM_READ,FALSE,pid);require(process!=nullptr,"OpenProcess failed");
    HANDLE thread=nullptr;bool symbols=false;
    try {
        wchar_t actual[32768];DWORD length=32768;require(QueryFullProcessImageNameW(process,0,actual,&length)!=FALSE,"target path unavailable");
        require(_wcsicmp(actual,expected.c_str())==0 && _wcsicmp(expected.substr(expected.find_last_of(L"\\/")+1).c_str(),L"DSIgnitionProbe.exe")==0,"target is not the expected Probe");
        thread=OpenThread(THREAD_QUERY_LIMITED_INFORMATION|THREAD_SUSPEND_RESUME|THREAD_GET_CONTEXT,FALSE,tid);require(thread && GetProcessIdOfThread(thread)==pid,"thread owner differs");
        load_modules(pid);initialize_symbols(process,directory(expected));symbols=true;
        DWORD64 image_base=0;for(const auto& m:modules) if(!_wcsicmp(m.path.c_str(),expected.c_str())) image_base=m.base;
        require(image_base!=0,"target image missing");LONGLONG start=ticks();
        FILE* ready=_wfopen((prefix+L".ready.json").c_str(),L"wb");require(ready!=nullptr,"ready file failed");
        fprintf(ready,"{\"pid\":%lu,\"tid\":%lu,\"started_timestamp\":%lld,\"timestamp_frequency\":%lld,\"mode\":\"snapshot-stack-unwind\"}",pid,tid,start,frequency);fclose(ready);
        struct Record { LONGLONG tick,cpu,suspended;DWORD64 rva,caller;std::wstring module;std::vector<DWORD64> frames; };
        std::vector<Record> records;
        while((ticks()-start)/(double)frequency<seconds) {
            DWORD exit_code=0;if(!GetExitCodeProcess(process,&exit_code)||exit_code!=STILL_ACTIVE) break;
            Snapshot snapshot=capture(process,thread);if(!snapshot.valid) break;
            auto frames=unwind(process,thread,snapshot);const Module* m=module_for(snapshot.context.Rip);DWORD64 caller=0;
            for(auto pc:frames) if(pc>=image_base && pc-image_base<0x10000000) { const Module* owner=module_for(pc);if(owner && owner->base==image_base) { caller=pc-image_base;break; } }
            records.push_back({snapshot.tick,snapshot.cpu,snapshot.suspend_ticks,m&&m->base==image_base?snapshot.context.Rip-image_base:0,caller,m?m->path:L"unmapped",std::move(frames)});
            Sleep(10);
        }
        FILE* timeline=_wfopen((prefix+L".timeline.csv").c_str(),L"wb");require(timeline!=nullptr,"timeline file failed");
        fprintf(timeline,"timestamp_ticks,thread_cpu_100ns,rva,external_caller_rva,module,suspend_ticks,stack\n");
        LONGLONG maximum=0;unsigned unwound=0,failures=0;
        for(const auto& r:records) {
            maximum=std::max(maximum,r.suspended);unwound+=r.frames.size()>1;failures+=r.cpu<0;
            std::wstring name=r.module.substr(r.module.find_last_of(L"\\/")+1);
            fprintf(timeline,"%lld,%lld,%llX,%llX,%s,%lld,",r.tick,r.cpu,r.rva,r.caller,utf8(name).c_str(),r.suspended);
            for(auto pc:r.frames)fprintf(timeline,"%llX;",pc);fputc('\n',timeline);
        }fclose(timeline);
        FILE* report=_wfopen((prefix+L".sampling.json").c_str(),L"wb");require(report!=nullptr,"sampling report failed");
        fprintf(report,"{\"pid\":%lu,\"tid\":%lu,\"seconds\":%u,\"samples\":%zu,\"timeline_file\":%s,\"timestamp_frequency\":%lld,\"started_timestamp\":%lld,\"cpu_time_query_failures\":%u,\"unwound_samples\":%u,\"max_suspend_ms\":%.6f,\"image_base\":\"%llX\",\"mode\":\"snapshot-stack-unwind\",\"modules\":[",pid,tid,seconds,records.size(),quoted(prefix+L".timeline.csv").c_str(),frequency,start,failures,unwound,maximum*1000.0/frequency,image_base);
        bool first=true;for(const auto& m:modules){if(!first)fputc(',',report);first=false;fprintf(report,"{\"base\":\"%llX\",\"size\":%lu,\"path\":%s}",m.base,m.size,quoted(m.path).c_str());}fprintf(report,"]}");fclose(report);
        SymCleanup(process);CloseHandle(thread);CloseHandle(process);return 0;
    } catch(...) { if(symbols)SymCleanup(process);if(thread)CloseHandle(thread);CloseHandle(process);throw; }
}
int wmain(int argc,wchar_t** argv) {
    LARGE_INTEGER f;QueryPerformanceFrequency(&f);frequency=f.QuadPart;
    try {
        if(argc==2 && !wcscmp(argv[1],L"--self-test")){self_test();return 0;}
        require(argc==7,"arguments: pid tid seconds expected-executable prefix --sample");
        unsigned seconds=wcstoul(argv[3],nullptr,10);require(seconds>=2&&seconds<=60&&!wcscmp(argv[6],L"--sample"),"invalid sample bounds");
        return sample(wcstoul(argv[1],nullptr,10),wcstoul(argv[2],nullptr,10),seconds,argv[4],argv[5]);
    }catch(const std::exception& error){fprintf(stderr,"probe-stack-sampler: %s (Win32=%lu)\n",error.what(),GetLastError());return 1;}
}
