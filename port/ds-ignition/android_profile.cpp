/* Optional Android runnable-thread PC sampler. No work except a bounded
 * lock-free append happens in the signal handler. Symbol lookup and logging
 * stay on the sampler thread. Disabled for ordinary launches. */
#include <atomic>
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dirent.h>
#include <dlfcn.h>
#include <pthread.h>
#include <signal.h>
#include <sys/syscall.h>
#include <ucontext.h>
#include <unistd.h>
#include <unordered_map>
#include <vector>

namespace {
constexpr unsigned capacity = 32768;
struct Sample { uintptr_t pc; int tid; };
Sample samples[capacity];
std::atomic<unsigned> next{0};
std::atomic<bool> collecting{false};
int sample_signal;

void capture(int, siginfo_t*, void* context) {
    if (!collecting.load(std::memory_order_relaxed)) return;
    auto* uc = static_cast<ucontext_t*>(context);
    unsigned at = next.fetch_add(1, std::memory_order_relaxed);
    if (at < capacity) {
        samples[at].pc = uc->uc_mcontext.pc;
        samples[at].tid = static_cast<int>(syscall(SYS_gettid));
    }
}

struct Key {
    uintptr_t pc;
    int tid;
    bool operator==(const Key& b) const { return pc == b.pc && tid == b.tid; }
};
struct Hash { size_t operator()(const Key& k) const { return (k.pc >> 6) ^ (size_t(k.tid) << 16); } };

void report() {
    const unsigned count = std::min(next.load(std::memory_order_relaxed), capacity);
    std::unordered_map<Key, unsigned, Hash> bins;
    for (unsigned i = 0; i < count; ++i) ++bins[{samples[i].pc & ~uintptr_t(63), samples[i].tid}];
    std::vector<std::pair<Key, unsigned>> sorted(bins.begin(), bins.end());
    std::sort(sorted.begin(), sorted.end(), [](const auto& a, const auto& b) { return a.second > b.second; });
    fprintf(stderr, "[android-profile] runnable samples=%u (64-byte PC buckets, excludes sleeping threads)\n", count);
    for (unsigned i = 0; i < sorted.size() && i < 24; ++i) {
        const auto& b = sorted[i];
        Dl_info module{};
        dladdr(reinterpret_cast<void*>(b.first.pc), &module);
        const char* name = module.dli_fname ? strrchr(module.dli_fname, '/') : nullptr;
        name = name ? name + 1 : (module.dli_fname ? module.dli_fname : "unknown");
        uintptr_t relative = b.first.pc - reinterpret_cast<uintptr_t>(module.dli_fbase);
        fprintf(stderr, "[android-profile] tid=%d hits=%u pc=0x%llx module=%s symbol=%s\n",
                b.first.tid, b.second, static_cast<unsigned long long>(relative), name,
                module.dli_sname ? module.dli_sname : "?");
    }
}

void* run(void*) {
    pthread_setname_np(pthread_self(), "IgnitionProfile");
    const int own = static_cast<int>(syscall(SYS_gettid));
    const int pid = getpid();
    for (;;) {
        next.store(0, std::memory_order_relaxed);
        collecting.store(true, std::memory_order_relaxed);
        for (int tick = 0; tick < 1000; ++tick) {
            DIR* tasks = opendir("/proc/self/task");
            if (tasks) {
                while (dirent* entry = readdir(tasks)) {
                    const int tid = atoi(entry->d_name);
                    if (!tid || tid == own) continue;
                    char path[96], line[512];
                    snprintf(path, sizeof path, "/proc/self/task/%d/stat", tid);
                    FILE* f = fopen(path, "r");
                    if (!f) continue;
                    bool read = fgets(line, sizeof line, f) != nullptr;
                    fclose(f);
                    const char* end = read ? strrchr(line, ')') : nullptr;
                    if (end && end[1] == ' ' && end[2] == 'R') syscall(SYS_tgkill, pid, tid, sample_signal);
                }
                closedir(tasks);
            }
            usleep(10000);
        }
        collecting.store(false, std::memory_order_relaxed);
        usleep(20000);
        report();
    }
}
}

extern "C" void dsign_android_profile_start() {
    static bool started;
    if (started) return;
    static_assert(std::atomic<unsigned>::is_always_lock_free, "signal counter must be lock free");
    static_assert(std::atomic<bool>::is_always_lock_free, "signal switch must be lock free");
    sample_signal = SIGRTMIN + 3;
    struct sigaction action{}, previous{};
    if (sigaction(sample_signal, nullptr, &previous) != 0 || previous.sa_handler != SIG_DFL) {
        fprintf(stderr, "[android-profile] sampling signal unavailable\n");
        return;
    }
    action.sa_sigaction = capture;
    action.sa_flags = SA_SIGINFO | SA_RESTART;
    sigemptyset(&action.sa_mask);
    if (sigaction(sample_signal, &action, nullptr) != 0) return;
    pthread_t worker;
    if (pthread_create(&worker, nullptr, run, nullptr) == 0) {
        pthread_detach(worker);
        started = true;
        fprintf(stderr, "[android-profile] enabled interval=10ms, runnable threads only\n");
    }
}
