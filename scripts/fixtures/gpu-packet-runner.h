// Isolated compute test runner with guarded outputs and an explicit error UAV.
#ifndef IGNITION_GPU_PACKET_RUNNER_H
#define IGNITION_GPU_PACKET_RUNNER_H
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <d3d12.h>
#include <d3d12sdklayers.h>
#include <dxgi1_4.h>
#include <d3dcompiler.h>
#include <wrl/client.h>
#include <vector>
#include <array>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>
#include <cstring>
#include <cstdio>
#include <cstdint>

namespace packet_gpu {
using Microsoft::WRL::ComPtr;
inline void require(HRESULT hr, const char* step) {
    if (FAILED(hr)) {
        char text[200];std::snprintf(text,sizeof text,"%s HRESULT=0x%08lX",step,(unsigned long)hr);
        throw std::runtime_error(text);
    }
}
template<class T> inline void save(const std::filesystem::path& path, const std::vector<T>& bytes) {
    if(std::filesystem::exists(path))throw std::runtime_error("Existing GPU evidence is preserved");
    std::ofstream file(path,std::ios::binary);
    file.write(reinterpret_cast<const char*>(bytes.data()),std::streamsize(bytes.size()*sizeof(T)));
    if(!file)throw std::runtime_error("Could not preserve GPU evidence");
}
template<class T> inline std::vector<uint8_t> bytes(const std::vector<T>& input) {
    std::vector<uint8_t> out(input.size()*sizeof(T));
    if(!out.empty())std::memcpy(out.data(),input.data(),out.size());
    return out;
}
inline ComPtr<ID3D12Resource> buffer(ID3D12Device* device,size_t bytes,D3D12_HEAP_TYPE heap,
    D3D12_RESOURCE_STATES state,D3D12_RESOURCE_FLAGS flags=D3D12_RESOURCE_FLAG_NONE) {
    D3D12_HEAP_PROPERTIES hp{};hp.Type=heap;
    D3D12_RESOURCE_DESC desc{};desc.Dimension=D3D12_RESOURCE_DIMENSION_BUFFER;desc.Width=bytes;
    desc.Height=desc.DepthOrArraySize=desc.MipLevels=desc.SampleDesc.Count=1;
    desc.Layout=D3D12_TEXTURE_LAYOUT_ROW_MAJOR;desc.Flags=flags;
    ComPtr<ID3D12Resource> out;
    require(device->CreateCommittedResource(&hp,D3D12_HEAP_FLAG_NONE,&desc,state,nullptr,IID_PPV_ARGS(&out)),"CreateCommittedResource");
    return out;
}
struct Result {
    std::vector<uint8_t> actual;
    uint32_t failure_mask=0,vendor=0,device=0;
    size_t guard_differences=0;
    unsigned debug_errors=0;
    bool software=false,debug_layer=false;
};

inline Result dispatch(const std::filesystem::path& shader,const std::filesystem::path& directory,
    const std::vector<std::vector<uint8_t>>& inputs,const std::array<uint32_t,4>& constants,
    uint32_t job_count,size_t output_bytes,uint32_t stride,bool warp) {
    if(!job_count || job_count>65535u*64u || output_bytes!=(size_t)job_count*stride ||
       output_bytes>256u*1024u*1024u)throw std::runtime_error("Compute fixture bounds exceeded");
    if(!std::filesystem::create_directory(directory))throw std::runtime_error("Existing dispatch evidence is preserved");
    save(directory/"root-constants.bin",std::vector<uint32_t>(constants.begin(),constants.end()));
    std::ofstream(directory/"dispatch.json")<<"{\"jobs\":"<<job_count<<",\"output_bytes\":"<<output_bytes
        <<",\"stride\":"<<stride<<",\"requested_software\":"<<(warp?"true":"false")<<"}\n";
    for(size_t i=0;i<inputs.size();++i) {
        if(inputs[i].empty() || inputs[i].size()%4 || inputs[i].size()>UINT32_MAX)
            throw std::runtime_error("Compute fixture input bounds invalid");
        save(directory/("input-"+std::to_string(i)+".bin"),inputs[i]);
    }
    ComPtr<ID3D12Debug> debug;
    Result result;
    result.debug_layer=SUCCEEDED(D3D12GetDebugInterface(IID_PPV_ARGS(&debug)));
    if(result.debug_layer)debug->EnableDebugLayer();
    ComPtr<IDXGIFactory4> factory;
    require(CreateDXGIFactory1(IID_PPV_ARGS(&factory)),"CreateDXGIFactory1");
    ComPtr<IDXGIAdapter1> adapter;ComPtr<ID3D12Device> device;
    if(warp) {
        require(factory->EnumWarpAdapter(IID_PPV_ARGS(&adapter)),"EnumWarpAdapter");
        require(D3D12CreateDevice(adapter.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&device)),"Create WARP");
    } else {
        for(UINT i=0;factory->EnumAdapters1(i,&adapter)!=DXGI_ERROR_NOT_FOUND;++i) {
            DXGI_ADAPTER_DESC1 desc{};adapter->GetDesc1(&desc);
            if(!(desc.Flags&DXGI_ADAPTER_FLAG_SOFTWARE) &&
               SUCCEEDED(D3D12CreateDevice(adapter.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&device))))break;
            adapter.Reset();
        }
        if(!device)throw std::runtime_error("No hardware adapter; WARP is explicit only");
    }
    DXGI_ADAPTER_DESC1 desc{};require(adapter->GetDesc1(&desc),"GetDesc1");
    result.vendor=desc.VendorId;result.device=desc.DeviceId;
    result.software=(desc.Flags&DXGI_ADAPTER_FLAG_SOFTWARE)!=0;
    ComPtr<ID3DBlob> code,error,signature;
    HRESULT compiled=D3DCompileFromFile(shader.c_str(),nullptr,D3D_COMPILE_STANDARD_FILE_INCLUDE,"main","cs_5_0",
        D3DCOMPILE_IEEE_STRICTNESS|D3DCOMPILE_OPTIMIZATION_LEVEL3,0,&code,&error);
    if(error)std::fwrite(error->GetBufferPointer(),1,error->GetBufferSize(),stderr);
    require(compiled,"D3DCompileFromFile");
    std::vector<uint8_t> dxbc(code->GetBufferSize());std::memcpy(dxbc.data(),code->GetBufferPointer(),dxbc.size());
    save(directory/"shader.dxbc",dxbc);
    std::vector<D3D12_ROOT_PARAMETER> parameters(inputs.size()+3);
    for(size_t i=0;i<inputs.size();++i) {
        parameters[i].ParameterType=D3D12_ROOT_PARAMETER_TYPE_SRV;
        parameters[i].Descriptor.ShaderRegister=UINT(i);
    }
    for(size_t i=0;i<2;++i) {
        parameters[inputs.size()+i].ParameterType=D3D12_ROOT_PARAMETER_TYPE_UAV;
        parameters[inputs.size()+i].Descriptor.ShaderRegister=UINT(i);
    }
    parameters.back().ParameterType=D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;
    parameters.back().Constants.Num32BitValues=4;
    D3D12_ROOT_SIGNATURE_DESC root_desc{};root_desc.NumParameters=UINT(parameters.size());root_desc.pParameters=parameters.data();
    require(D3D12SerializeRootSignature(&root_desc,D3D_ROOT_SIGNATURE_VERSION_1,&signature,&error),"SerializeRootSignature");
    ComPtr<ID3D12RootSignature> root;
    require(device->CreateRootSignature(0,signature->GetBufferPointer(),signature->GetBufferSize(),IID_PPV_ARGS(&root)),"CreateRootSignature");
    D3D12_COMPUTE_PIPELINE_STATE_DESC pipeline_desc{};pipeline_desc.pRootSignature=root.Get();
    pipeline_desc.CS={code->GetBufferPointer(),code->GetBufferSize()};
    ComPtr<ID3D12PipelineState> pipeline;
    require(device->CreateComputePipelineState(&pipeline_desc,IID_PPV_ARGS(&pipeline)),"CreateComputePipelineState");
    D3D12_COMMAND_QUEUE_DESC queue_desc{};queue_desc.Type=D3D12_COMMAND_LIST_TYPE_DIRECT;
    ComPtr<ID3D12CommandQueue> queue;ComPtr<ID3D12CommandAllocator> allocator;ComPtr<ID3D12GraphicsCommandList> list;
    require(device->CreateCommandQueue(&queue_desc,IID_PPV_ARGS(&queue)),"CreateCommandQueue");
    require(device->CreateCommandAllocator(queue_desc.Type,IID_PPV_ARGS(&allocator)),"CreateCommandAllocator");
    require(device->CreateCommandList(0,queue_desc.Type,allocator.Get(),pipeline.Get(),IID_PPV_ARGS(&list)),"CreateCommandList");
    std::vector<ComPtr<ID3D12Resource>> source;
    D3D12_RANGE empty{0,0};void* mapped=nullptr;
    for(const auto& input:inputs) {
        auto resource=buffer(device.Get(),input.size(),D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
        require(resource->Map(0,&empty,&mapped),"Map input");std::memcpy(mapped,input.data(),input.size());resource->Unmap(0,nullptr);
        source.push_back(resource);
    }
    const size_t prefix=256,suffix=64*stride,guarded_bytes=prefix+output_bytes+suffix;
    auto out=buffer(device.Get(),guarded_bytes,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    auto failures=buffer(device.Get(),4,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
    auto readback=buffer(device.Get(),guarded_bytes+4,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
    auto poison=buffer(device.Get(),guarded_bytes+4,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
    require(poison->Map(0,&empty,&mapped),"Map poison");std::memset(mapped,0xa5,guarded_bytes+4);std::memset(mapped,0,4);poison->Unmap(0,nullptr);
    list->CopyBufferRegion(out.Get(),0,poison.Get(),4,guarded_bytes);
    list->CopyBufferRegion(failures.Get(),0,poison.Get(),0,4);
    D3D12_RESOURCE_BARRIER barriers[2]{};
    for(unsigned i=0;i<2;++i) {
        barriers[i].Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
        barriers[i].Transition.pResource=i?failures.Get():out.Get();
        barriers[i].Transition.Subresource=D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;
        barriers[i].Transition.StateBefore=D3D12_RESOURCE_STATE_COPY_DEST;
        barriers[i].Transition.StateAfter=D3D12_RESOURCE_STATE_UNORDERED_ACCESS;
    }
    list->ResourceBarrier(2,barriers);list->SetComputeRootSignature(root.Get());
    for(UINT i=0;i<source.size();++i)list->SetComputeRootShaderResourceView(i,source[i]->GetGPUVirtualAddress());
    list->SetComputeRootUnorderedAccessView(UINT(source.size()),out->GetGPUVirtualAddress()+prefix);
    list->SetComputeRootUnorderedAccessView(UINT(source.size()+1),failures->GetGPUVirtualAddress());
    list->SetComputeRoot32BitConstants(UINT(source.size()+2),4,constants.data(),0);
    list->Dispatch((job_count+63)/64,1,1);
    for(auto& barrier:barriers) {
        barrier.Transition.StateBefore=D3D12_RESOURCE_STATE_UNORDERED_ACCESS;
        barrier.Transition.StateAfter=D3D12_RESOURCE_STATE_COPY_SOURCE;
    }
    list->ResourceBarrier(2,barriers);list->CopyBufferRegion(readback.Get(),0,out.Get(),0,guarded_bytes);
    list->CopyBufferRegion(readback.Get(),guarded_bytes,failures.Get(),0,4);
    require(list->Close(),"Close command list");ID3D12CommandList* lists[]={list.Get()};queue->ExecuteCommandLists(1,lists);
    ComPtr<ID3D12Fence> fence;require(device->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)),"CreateFence");
    struct Event {HANDLE handle=CreateEventW(nullptr,FALSE,FALSE,nullptr);~Event(){if(handle)CloseHandle(handle);}} done;
    if(!done.handle)throw std::runtime_error("CreateEvent failed");
    require(queue->Signal(fence.Get(),1),"Signal fence");require(fence->SetEventOnCompletion(1,done.handle),"Fence completion");
    if(WaitForSingleObject(done.handle,15000)!=WAIT_OBJECT_0)throw std::runtime_error("GPU oracle watchdog expired");
    D3D12_RANGE range{0,guarded_bytes+4};require(readback->Map(0,&range,&mapped),"Map readback");
    const uint8_t* data=static_cast<uint8_t*>(mapped);
    std::vector<uint8_t> full(data,data+range.End);
    result.actual.assign(data+prefix,data+prefix+output_bytes);
    std::memcpy(&result.failure_mask,data+guarded_bytes,4);readback->Unmap(0,&empty);
    for(size_t i=0;i<guarded_bytes;++i)if((i<prefix||i>=prefix+output_bytes)&&full[i]!=0xa5)++result.guard_differences;
    save(directory/"gpu-actual.bin",result.actual);save(directory/"gpu-guarded-and-counter.bin",full);
    std::ofstream messages(directory/"d3d12-messages.log");
    ComPtr<ID3D12InfoQueue> info;
    if(SUCCEEDED(device.As(&info)))for(UINT64 i=0;i<info->GetNumStoredMessagesAllowedByRetrievalFilter();++i) {
        SIZE_T n=0;info->GetMessage(i,nullptr,&n);std::vector<uint8_t> storage(n);
        auto* message=reinterpret_cast<D3D12_MESSAGE*>(storage.data());
        if(SUCCEEDED(info->GetMessage(i,message,&n))) {
            messages<<unsigned(message->Severity)<<": "<<message->pDescription<<'\n';
            if(message->Severity<=D3D12_MESSAGE_SEVERITY_ERROR) {
                ++result.debug_errors;std::fprintf(stderr,"D3D12 ERROR: %s\n",message->pDescription);
            }
        }
    }
    return result;
}
}
#endif
