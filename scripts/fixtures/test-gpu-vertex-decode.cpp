// Isolated D3D12 compute oracle. It does not alter the game's renderer.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <d3d12.h>
#include <d3d12sdklayers.h>
#include <dxgi1_4.h>
#include <d3dcompiler.h>
#include <wrl/client.h>
#include <array>
#include <vector>
#include <filesystem>
#include <fstream>
#include <cstring>
#include <cstdio>
#include <cfenv>
#include <cstdint>
#include <stdexcept>
#include "rsx_vertex_fetch.h"
using Microsoft::WRL::ComPtr;
using u32x4 = std::array<uint32_t, 4>;

extern "C" {
u8* vm_base = nullptr;
u32 cellGcmResolveOffset(u32 off) { return off; }
u32 cellGcmResolveLocated(int, u32 off) { return off; }
}

struct Case { u32x4 raw, defaults, meta; };
static_assert(sizeof(Case) == 48, "HLSL record ABI");
static uint64_t seed = 0x8bd61fa7c3a529e1ull;
static uint32_t rng() { seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17; return (uint32_t)seed; }
static void be16(Case& c, unsigned k, uint16_t value) {
    auto* p = reinterpret_cast<uint8_t*>(c.raw.data()) + k * 2;
    p[0] = uint8_t(value >> 8); p[1] = uint8_t(value);
}
static void be32(Case& c, unsigned k, uint32_t value) {
    auto* p = reinterpret_cast<uint8_t*>(c.raw.data()) + k * 4;
    p[0] = uint8_t(value >> 24); p[1] = uint8_t(value >> 16); p[2] = uint8_t(value >> 8); p[3] = uint8_t(value);
}
static Case make_case(uint32_t type, uint32_t size, uint32_t enabled, uint32_t rounding) {
    Case c{};
    for (unsigned k = 0; k < 4; ++k) { c.raw[k] = rng(); c.defaults[k] = rng(); }
    c.meta = {type, size, enabled, rounding};
    return c;
}
static std::vector<Case> corpus() {
    std::vector<Case> cases;
    cases.reserve(800000);
    const uint32_t edges[] = {0,0x80000000u,1,0x007fffff,0x00800000,0x7f7fffff,0x7f800000,
        0xff800000,0x7f800001,0x7fc12345,0xffc54321,0x3f800000,0xbf800000};
    for (uint32_t mode = 0; mode < 4; ++mode) {
        // Exhaust every half encoding and preserve its subnormal/NaN bit rules.
        for (uint32_t h = 0; h < 65536; ++h) {
            Case c = make_case(3, 4, 1, mode);
            for (unsigned k = 0; k < 4; ++k) be16(c, k, uint16_t(h ^ (k * 0x5555)));
            cases.push_back(c);
        }
        // Exhaust signed-16 values for normalized and integer formats.
        for (uint32_t type : {1u, 5u}) for (uint32_t i = 0; i < 65536; i += 4) {
            Case c = make_case(type, 4, 1, mode);
            for (unsigned k = 0; k < 4; ++k) be16(c, k, uint16_t(i + k));
            cases.push_back(c);
        }
        for (uint32_t type : {4u, 7u}) for (uint32_t i = 0; i < 256; ++i) {
            Case c = make_case(type, 4, 1, mode);
            auto* bytes = reinterpret_cast<uint8_t*>(c.raw.data());
            for (unsigned k = 0; k < 4; ++k) bytes[k] = uint8_t(i + k * 17);
            cases.push_back(c);
        }
        for (uint32_t i = 0; i < 32768; ++i) {
            Case c = make_case(6, i % 8, 1, mode);
            // Also cover all extrema of each packed signed component.
            uint32_t word = i < 2048 ? ((i & 2047) | (((2047 - i) & 2047) << 11) | ((i & 1023) << 22)) : rng();
            be32(c, 0, word); cases.push_back(c);
        }
        // Mixed defaults, disabled arrays, unknown-format fallback, and widths 0..7.
        for (uint32_t i = 0; i < 32768; ++i) {
            Case c = make_case(i % 10, (i / 10) % 8, (i / 80) % 5 != 0, mode);
            if (i < 4096) for (unsigned k = 0; k < 4; ++k) be32(c, k, edges[(i + k) % (sizeof(edges)/sizeof(*edges))]);
            if (i % 13 == 0) c.defaults = {0x7f800001, 0x80000000u, 0x7fc12345, 1};
            cases.push_back(c);
        }
    }
    // Exercise a partial final thread group and a non-monotonic rounding-mode
    // transition. Remaining dispatched lanes must not write output guards.
    Case tail = make_case(1, 3, 1, 2);
    be16(tail, 0, 0x8000); be16(tail, 1, 0x7fff); be16(tail, 2, 1);
    tail.defaults[3] = 0x7f800001;
    cases.push_back(tail);
    return cases;
}

static void require(HRESULT hr, const char* step) {
    if (FAILED(hr)) {
        char message[200]; std::snprintf(message, sizeof message, "%s failed HRESULT=0x%08lX", step, (unsigned long)hr);
        throw std::runtime_error(message);
    }
}
template<class T> static void binary(const std::filesystem::path& path, const std::vector<T>& data) {
    if (std::filesystem::exists(path)) throw std::runtime_error("Existing raw oracle evidence is preserved");
    std::ofstream file(path, std::ios::binary);
    file.write(reinterpret_cast<const char*>(data.data()), std::streamsize(data.size() * sizeof(T)));
    if (!file) throw std::runtime_error("Could not preserve raw oracle data");
}
static ComPtr<ID3D12Resource> buffer(ID3D12Device* device, uint64_t bytes,
    D3D12_HEAP_TYPE heap, D3D12_RESOURCE_STATES state, D3D12_RESOURCE_FLAGS flags = D3D12_RESOURCE_FLAG_NONE) {
    D3D12_HEAP_PROPERTIES hp{}; hp.Type = heap;
    D3D12_RESOURCE_DESC desc{}; desc.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER; desc.Width = bytes;
    desc.Height = desc.DepthOrArraySize = desc.MipLevels = desc.SampleDesc.Count = 1;
    desc.Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR; desc.Flags = flags;
    ComPtr<ID3D12Resource> resource;
    require(device->CreateCommittedResource(&hp, D3D12_HEAP_FLAG_NONE, &desc, state, nullptr,
        IID_PPV_ARGS(&resource)), "CreateCommittedResource");
    return resource;
}

static int run(const std::filesystem::path& shader_path, const std::filesystem::path& output, bool warp) {
    auto cases = corpus();
    std::vector<u32x4> expected(cases.size());
    static rsx_state state{};
    const int modes[] = {FE_TONEAREST, FE_DOWNWARD, FE_UPWARD, FE_TOWARDZERO};
    int current = -1;
    for (size_t i = 0; i < cases.size(); ++i) {
        auto& c = cases[i];
        if (current != int(c.meta[3])) { current = int(c.meta[3]); if (std::fesetround(modes[current])) throw std::runtime_error("fesetround failed"); }
        auto& attr = state.vertex_attribs[0];
        attr.enabled = c.meta[2]; attr.type = c.meta[0]; attr.size = c.meta[1];
        attr.stride = 16; attr.offset = 0x80000000u; attr.frequency = 1;
        std::memcpy(state.vertex_data4f[0], c.defaults.data(), 16);
        vm_base = reinterpret_cast<u8*>(c.raw.data());
        float values[4]; rsx_fetch_attrib(&state, 0, 0, values);
        std::memcpy(expected[i].data(), values, 16);
    }
    std::fesetround(FE_TONEAREST);
    binary(output / "input-cases.bin", cases);
    binary(output / "cpu-expected.bin", expected);

    ComPtr<ID3D12Debug> debug;
    bool debug_enabled = SUCCEEDED(D3D12GetDebugInterface(IID_PPV_ARGS(&debug)));
    if (debug_enabled) debug->EnableDebugLayer();
    ComPtr<IDXGIFactory4> factory;
    require(CreateDXGIFactory1(IID_PPV_ARGS(&factory)), "CreateDXGIFactory1");
    ComPtr<IDXGIAdapter1> adapter;
    ComPtr<ID3D12Device> device;
    if (warp) {
        require(factory->EnumWarpAdapter(IID_PPV_ARGS(&adapter)), "EnumWarpAdapter");
        require(D3D12CreateDevice(adapter.Get(), D3D_FEATURE_LEVEL_11_0, IID_PPV_ARGS(&device)), "D3D12CreateDevice WARP");
    } else {
        for (UINT i = 0; factory->EnumAdapters1(i, &adapter) != DXGI_ERROR_NOT_FOUND; ++i) {
            DXGI_ADAPTER_DESC1 desc{}; adapter->GetDesc1(&desc);
            if (!(desc.Flags & DXGI_ADAPTER_FLAG_SOFTWARE) &&
                SUCCEEDED(D3D12CreateDevice(adapter.Get(), D3D_FEATURE_LEVEL_11_0, IID_PPV_ARGS(&device)))) break;
            adapter.Reset();
        }
        if (!device) throw std::runtime_error("No hardware D3D12 adapter; WARP must be explicitly requested");
    }
    DXGI_ADAPTER_DESC1 desc{}; require(adapter->GetDesc1(&desc), "GetDesc1");
    std::printf("Adapter vendor=%04x device=%04x software=%u\n",desc.VendorId,desc.DeviceId,(desc.Flags & DXGI_ADAPTER_FLAG_SOFTWARE) != 0);

    ComPtr<ID3DBlob> code, errors, signature;
    HRESULT compiled = D3DCompileFromFile(shader_path.c_str(), nullptr, nullptr, "main", "cs_5_0",
        D3DCOMPILE_IEEE_STRICTNESS | D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, &code, &errors);
    if (errors) std::fwrite(errors->GetBufferPointer(), 1, errors->GetBufferSize(), stderr);
    require(compiled, "D3DCompileFromFile");
    // Save the exact shader consumed by the pipeline, including driver-independent bytecode.
    std::vector<uint8_t> compiled_bytes(code->GetBufferSize());
    std::memcpy(compiled_bytes.data(), code->GetBufferPointer(), compiled_bytes.size());
    binary(output / "shader.dxbc", compiled_bytes);

    D3D12_ROOT_PARAMETER params[3]{};
    params[0].ParameterType = D3D12_ROOT_PARAMETER_TYPE_SRV; params[0].Descriptor.ShaderRegister = 0;
    params[1].ParameterType = D3D12_ROOT_PARAMETER_TYPE_UAV; params[1].Descriptor.ShaderRegister = 0;
    params[2].ParameterType = D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS; params[2].Constants.Num32BitValues = 1;
    D3D12_ROOT_SIGNATURE_DESC rd{}; rd.NumParameters = 3; rd.pParameters = params;
    require(D3D12SerializeRootSignature(&rd, D3D_ROOT_SIGNATURE_VERSION_1, &signature, &errors), "SerializeRootSignature");
    ComPtr<ID3D12RootSignature> root;
    require(device->CreateRootSignature(0, signature->GetBufferPointer(), signature->GetBufferSize(), IID_PPV_ARGS(&root)), "CreateRootSignature");
    D3D12_COMPUTE_PIPELINE_STATE_DESC pd{}; pd.pRootSignature = root.Get(); pd.CS = {code->GetBufferPointer(), code->GetBufferSize()};
    ComPtr<ID3D12PipelineState> pso;
    require(device->CreateComputePipelineState(&pd, IID_PPV_ARGS(&pso)), "CreateComputePipelineState");
    D3D12_COMMAND_QUEUE_DESC qd{}; qd.Type = D3D12_COMMAND_LIST_TYPE_DIRECT;
    ComPtr<ID3D12CommandQueue> queue;
    require(device->CreateCommandQueue(&qd, IID_PPV_ARGS(&queue)), "CreateCommandQueue");
    ComPtr<ID3D12CommandAllocator> allocator;
    require(device->CreateCommandAllocator(qd.Type, IID_PPV_ARGS(&allocator)), "CreateCommandAllocator");
    ComPtr<ID3D12GraphicsCommandList> list;
    require(device->CreateCommandList(0, qd.Type, allocator.Get(), pso.Get(), IID_PPV_ARGS(&list)), "CreateCommandList");
    auto upload = buffer(device.Get(), cases.size() * sizeof(Case), D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
    const size_t prefix = 256, suffix = 64 * 16, output_bytes = expected.size() * 16;
    const size_t guarded_bytes = prefix + output_bytes + suffix;
    auto decoded = buffer(device.Get(), guarded_bytes, D3D12_HEAP_TYPE_DEFAULT, D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    auto readback = buffer(device.Get(), guarded_bytes, D3D12_HEAP_TYPE_READBACK, D3D12_RESOURCE_STATE_COPY_DEST);
    auto poison = buffer(device.Get(), guarded_bytes, D3D12_HEAP_TYPE_UPLOAD, D3D12_RESOURCE_STATE_GENERIC_READ);
    void* mapped = nullptr; D3D12_RANGE empty{0,0};
    require(upload->Map(0, &empty, &mapped), "Map upload");
    std::memcpy(mapped, cases.data(), cases.size() * sizeof(Case)); upload->Unmap(0, nullptr);
    require(poison->Map(0, &empty, &mapped), "Map output guards");
    std::memset(mapped, 0xa5, guarded_bytes); poison->Unmap(0, nullptr);
    list->CopyBufferRegion(decoded.Get(), 0, poison.Get(), 0, guarded_bytes);
    D3D12_RESOURCE_BARRIER initialize{}; initialize.Type = D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
    initialize.Transition.pResource = decoded.Get(); initialize.Transition.StateBefore = D3D12_RESOURCE_STATE_COPY_DEST;
    initialize.Transition.StateAfter = D3D12_RESOURCE_STATE_UNORDERED_ACCESS;
    initialize.Transition.Subresource = D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;
    list->ResourceBarrier(1, &initialize);
    list->SetComputeRootSignature(root.Get());
    list->SetComputeRootShaderResourceView(0, upload->GetGPUVirtualAddress());
    list->SetComputeRootUnorderedAccessView(1, decoded->GetGPUVirtualAddress() + prefix);
    list->SetComputeRoot32BitConstant(2, UINT(cases.size()), 0);
    list->Dispatch(UINT((cases.size() + 63) / 64), 1, 1);
    D3D12_RESOURCE_BARRIER barrier{}; barrier.Type = D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
    barrier.Transition.pResource = decoded.Get(); barrier.Transition.StateBefore = D3D12_RESOURCE_STATE_UNORDERED_ACCESS;
    barrier.Transition.StateAfter = D3D12_RESOURCE_STATE_COPY_SOURCE; barrier.Transition.Subresource = D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;
    list->ResourceBarrier(1, &barrier);
    list->CopyBufferRegion(readback.Get(), 0, decoded.Get(), 0, guarded_bytes);
    require(list->Close(), "Close command list");
    ID3D12CommandList* lists[] = {list.Get()}; queue->ExecuteCommandLists(1, lists);
    ComPtr<ID3D12Fence> fence;
    require(device->CreateFence(0, D3D12_FENCE_FLAG_NONE, IID_PPV_ARGS(&fence)), "CreateFence");
    HANDLE done = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    if (!done) throw std::runtime_error("CreateEventW failed");
    require(queue->Signal(fence.Get(), 1), "Signal fence");
    require(fence->SetEventOnCompletion(1, done), "SetEventOnCompletion");
    DWORD waited = WaitForSingleObject(done, 15000); CloseHandle(done);
    if (waited != WAIT_OBJECT_0) throw std::runtime_error("GPU completion watchdog expired");
    D3D12_RANGE range{0, guarded_bytes};
    require(readback->Map(0, &range, &mapped), "Map readback");
    auto* raw_output = static_cast<uint8_t*>(mapped);
    std::vector<uint8_t> guarded(raw_output, raw_output + guarded_bytes);
    std::vector<u32x4> actual(expected.size()); std::memcpy(actual.data(), raw_output + prefix, output_bytes);
    readback->Unmap(0, &empty);
    binary(output / "gpu-actual.bin", actual);
    binary(output / "gpu-guarded-output.bin", guarded);
    size_t guard_differences = 0;
    for (size_t i = 0; i < guarded.size(); ++i)
        if ((i < prefix || i >= prefix + output_bytes) && guarded[i] != 0xa5) ++guard_differences;
    size_t differences = 0;
    for (size_t i = 0; i < cases.size(); ++i) for (unsigned k = 0; k < 4; ++k) if (actual[i][k] != expected[i][k]) {
        if (differences < 24) std::fprintf(stderr,"DIFF case=%zu component=%u type=%u size=%u enabled=%u round=%u expected=%08x actual=%08x\n",
            i,k,cases[i].meta[0],cases[i].meta[1],cases[i].meta[2],cases[i].meta[3],expected[i][k],actual[i][k]);
        ++differences;
    }
    unsigned debug_errors = 0;
    ComPtr<ID3D12InfoQueue> info;
    if (SUCCEEDED(device.As(&info))) for (UINT64 i = 0; i < info->GetNumStoredMessagesAllowedByRetrievalFilter(); ++i) {
        SIZE_T size = 0; info->GetMessage(i, nullptr, &size); std::vector<uint8_t> bytes(size);
        auto* message = reinterpret_cast<D3D12_MESSAGE*>(bytes.data());
        if (SUCCEEDED(info->GetMessage(i, message, &size)) && message->Severity <= D3D12_MESSAGE_SEVERITY_ERROR) {
            ++debug_errors; std::fprintf(stderr,"D3D12 ERROR: %s\n",message->pDescription);
        }
    }
    std::printf("{\"kind\":\"standalone GPU vertex decode oracle\",\"cases\":%zu,\"components\":%zu,\"bit_differences\":%zu,\"guard_differences\":%zu,\"partial_thread_group\":true,\"rounding_modes\":4,\"exhaustive_half\":true,\"exhaustive_s16\":true,\"vendor_id\":%u,\"device_id\":%u,\"software\":%s,\"debug_layer\":%s,\"debug_errors\":%u,\"gameplay_performance_validated\":false}\n",
        cases.size(),cases.size()*4,differences,guard_differences,desc.VendorId,desc.DeviceId,warp?"true":"false",debug_enabled?"true":"false",debug_errors);
    return differences || debug_errors || guard_differences ? 1 : 0;
}

int main(int argc, char** argv) {
    if (argc < 3 || argc > 4) { std::fprintf(stderr,"usage: gpu-vertex-oracle shader.hlsl evidence-directory [--warp]\n"); return 2; }
    try { return run(std::filesystem::path(argv[1]), std::filesystem::path(argv[2]), argc == 4 && std::strcmp(argv[3],"--warp") == 0); }
    catch (const std::exception& error) { std::fprintf(stderr,"FAIL %s\n",error.what()); return 1; }
}
