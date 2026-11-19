// Native C compute executor: leased slot/fence stress and real IA/VS/GS/PS consumption.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <d3d12.h>
#include <d3d12sdklayers.h>
#include <dxgi1_4.h>
#include <d3dcompiler.h>
#include <wrl/client.h>
#include <filesystem>
#include <fstream>
#include <vector>
#include <array>
#include <memory>
#include <cstring>
#include <cstdio>
#include <stdexcept>
#include <string>
#include <chrono>
#include "rsx_d3d12_vertex_compute.h"
#include "rsx_vertex_decode.h"
using Microsoft::WRL::ComPtr;
namespace fs=std::filesystem;
static uint64_t rejected=0,submissions=0,raster_refs=0,checked_words=0,gated=0,reuses=0,stale_checks=0;
static void require(HRESULT hr,const char* label) {
    if(FAILED(hr)){char message[256];std::snprintf(message,sizeof message,"%s hr=0x%08lX",label,(unsigned long)hr);throw std::runtime_error(message);}
}
static void expect(rsx_vertex_compute_status actual,rsx_vertex_compute_status wanted,const char* label) {
    if(actual!=wanted)throw std::runtime_error(std::string(label)+": "+rsx_vertex_compute_status_name(actual)+" expected "+rsx_vertex_compute_status_name(wanted));
    if(wanted!=RSX_COMPUTE_OK && wanted!=RSX_COMPUTE_GPU_REJECTED)++rejected;
}
template<class T> static std::vector<T> load(const fs::path& path,size_t limit) {
    const auto size=fs::file_size(path);if(size>limit || size%sizeof(T))throw std::runtime_error("Frozen input bounds invalid");
    std::vector<T> out((size_t)size/sizeof(T));std::ifstream file(path,std::ios::binary);
    file.read(reinterpret_cast<char*>(out.data()),(std::streamsize)size);if(!file)throw std::runtime_error("Frozen input incomplete");return out;
}
template<class T> static void save(const fs::path& path,const std::vector<T>& data) {
    if(fs::exists(path))throw std::runtime_error("Existing compute evidence is preserved");
    std::ofstream file(path,std::ios::binary);file.write(reinterpret_cast<const char*>(data.data()),(std::streamsize)(data.size()*sizeof(T)));
    if(!file)throw std::runtime_error("Could not preserve compute evidence");
}
static ComPtr<ID3D12Resource> buffer(ID3D12Device* device,size_t bytes,D3D12_HEAP_TYPE heap,D3D12_RESOURCE_STATES state) {
    D3D12_HEAP_PROPERTIES hp{};hp.Type=heap;D3D12_RESOURCE_DESC d{};d.Dimension=D3D12_RESOURCE_DIMENSION_BUFFER;d.Width=bytes;
    d.Height=d.DepthOrArraySize=d.MipLevels=d.SampleDesc.Count=1;d.Layout=D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
    ComPtr<ID3D12Resource> result;require(device->CreateCommittedResource(&hp,D3D12_HEAP_FLAG_NONE,&d,state,nullptr,IID_PPV_ARGS(&result)),"Buffer");return result;
}
static ComPtr<ID3DBlob> shader(const fs::path& file,const char* entry,const char* profile,const fs::path& output) {
    ComPtr<ID3DBlob> code,errors;
    const auto hr=D3DCompileFromFile(file.c_str(),nullptr,D3D_COMPILE_STANDARD_FILE_INCLUDE,entry,profile,
        D3DCOMPILE_IEEE_STRICTNESS|D3DCOMPILE_OPTIMIZATION_LEVEL3,0,&code,&errors);
    if(errors)std::fwrite(errors->GetBufferPointer(),1,errors->GetBufferSize(),stderr);require(hr,"Compile shader");
    const auto* p=(const uint8_t*)code->GetBufferPointer();save(output,std::vector<uint8_t>(p,p+code->GetBufferSize()));return code;
}
struct Dataset {
    std::vector<rsx_vertex_packet> packets;std::vector<uint8_t> raw;std::vector<rsx_vertex_job> jobs;
    std::vector<uint32_t> indices;std::vector<rsx_vertex_batch_draw> draws;
    std::vector<rsx_vertex_bits> unique,stream;
    Dataset(const fs::path& root,const char* mode) {
        const fs::path p=root/mode;
        packets=load<rsx_vertex_packet>(p/"valid/input-0.bin",1024*800);raw=load<uint8_t>(p/"valid/input-1.bin",2*1024*1024);
        jobs=load<rsx_vertex_job>(p/"valid/input-2.bin",16384*8);indices=load<uint32_t>(p/"remapped-indices.bin",65536*4);
        draws=load<rsx_vertex_batch_draw>(p/"draw-ranges.bin",1024*16);
        unique=load<rsx_vertex_bits>(p/"valid/gpu-actual.bin",16384*256);stream=load<rsx_vertex_bits>(p/"original-cpu-stream.bin",65536*256);
        if(packets.empty() || jobs.size()!=unique.size() || indices.size()!=stream.size() || draws.size()!=packets.size())throw std::runtime_error("Frozen dataset accounting differs");
    }
    rsx_vertex_batch batch() {
        rsx_vertex_batch b{};b.packets=packets.data();b.packet_capacity=b.packet_count=(u32)packets.size();b.raw=raw.data();b.raw_capacity=b.raw_count=(u32)raw.size();
        b.jobs=jobs.data();b.job_capacity=b.job_count=(u32)jobs.size();b.indices=indices.data();b.index_capacity=b.index_count=(u32)indices.size();
        b.draws=draws.data();b.draw_capacity=(u32)draws.size();return b;
    }
    void poison() {std::memset(packets.data(),0,packets.size()*800);std::fill(raw.begin(),raw.end(),0x5c);
        std::memset(jobs.data(),0xff,jobs.size()*8);std::fill(indices.begin(),indices.end(),UINT32_MAX);}
};
struct Graphics {
    ComPtr<ID3D12RootSignature> root;ComPtr<ID3D12PipelineState> pipeline;
    Graphics(ID3D12Device* device,const fs::path& source,const fs::path& output) {
        auto vs=shader(source,"VS","vs_5_0",output/"consumer-vs.dxbc");auto gs=shader(source,"GS","gs_5_0",output/"consumer-gs.dxbc");
        auto ps=shader(source,"PS","ps_5_0",output/"consumer-ps.dxbc");
        D3D12_ROOT_PARAMETER parameter{};parameter.ParameterType=D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;parameter.Constants.Num32BitValues=2;
        D3D12_ROOT_SIGNATURE_DESC rd{};rd.NumParameters=1;rd.pParameters=&parameter;rd.Flags=D3D12_ROOT_SIGNATURE_FLAG_ALLOW_INPUT_ASSEMBLER_INPUT_LAYOUT;
        ComPtr<ID3DBlob> signature,errors;require(D3D12SerializeRootSignature(&rd,D3D_ROOT_SIGNATURE_VERSION_1,&signature,&errors),"Serialize graphics root");
        require(device->CreateRootSignature(0,signature->GetBufferPointer(),signature->GetBufferSize(),IID_PPV_ARGS(&root)),"Graphics root");
        std::array<D3D12_INPUT_ELEMENT_DESC,16> elements{};
        for(UINT i=0;i<16;++i){auto& e=elements[i];e.SemanticName="TEXCOORD";e.SemanticIndex=i;e.Format=DXGI_FORMAT_R32G32B32A32_UINT;e.AlignedByteOffset=i*16;}
        D3D12_GRAPHICS_PIPELINE_STATE_DESC pd{};pd.pRootSignature=root.Get();pd.VS={vs->GetBufferPointer(),vs->GetBufferSize()};
        pd.GS={gs->GetBufferPointer(),gs->GetBufferSize()};pd.PS={ps->GetBufferPointer(),ps->GetBufferSize()};
        pd.InputLayout={elements.data(),16};pd.PrimitiveTopologyType=D3D12_PRIMITIVE_TOPOLOGY_TYPE_POINT;pd.NumRenderTargets=1;
        pd.RTVFormats[0]=DXGI_FORMAT_R32G32B32A32_UINT;pd.SampleDesc.Count=1;pd.SampleMask=UINT_MAX;
        pd.RasterizerState.FillMode=D3D12_FILL_MODE_SOLID;pd.RasterizerState.CullMode=D3D12_CULL_MODE_NONE;pd.RasterizerState.DepthClipEnable=TRUE;
        auto& blend=pd.BlendState.RenderTarget[0];blend.SrcBlend=blend.SrcBlendAlpha=D3D12_BLEND_ONE;
        blend.DestBlend=blend.DestBlendAlpha=D3D12_BLEND_ZERO;blend.BlendOp=blend.BlendOpAlpha=D3D12_BLEND_OP_ADD;
        blend.LogicOp=D3D12_LOGIC_OP_NOOP;blend.RenderTargetWriteMask=D3D12_COLOR_WRITE_ENABLE_ALL;
        pd.DepthStencilState.DepthFunc=D3D12_COMPARISON_FUNC_ALWAYS;pd.DepthStencilState.StencilReadMask=pd.DepthStencilState.StencilWriteMask=0xff;
        pd.DepthStencilState.FrontFace.StencilFailOp=pd.DepthStencilState.FrontFace.StencilDepthFailOp=pd.DepthStencilState.FrontFace.StencilPassOp=D3D12_STENCIL_OP_KEEP;
        pd.DepthStencilState.FrontFace.StencilFunc=D3D12_COMPARISON_FUNC_ALWAYS;pd.DepthStencilState.BackFace=pd.DepthStencilState.FrontFace;
        require(device->CreateGraphicsPipelineState(&pd,IID_PPV_ARGS(&pipeline)),"Graphics pipeline");
    }
};
struct Frame {
    ComPtr<ID3D12CommandAllocator> allocator;ComPtr<ID3D12GraphicsCommandList> list;
    ComPtr<ID3D12Resource> target,readback;ComPtr<ID3D12DescriptorHeap> rtv;
    D3D12_PLACED_SUBRESOURCE_FOOTPRINT footprint{};uint64_t bytes=0;uint32_t references=0,height=0;
    std::vector<rsx_vertex_bits> expected_stream,expected_unique;
    rsx_vertex_compute_lease lease{};rsx_vertex_compute_bindings bindings{};
    fs::path directory;uint32_t expected_mask=0;
    void begin(ID3D12Device* device,const fs::path& output,const Dataset& data) {
        if(!fs::create_directory(output))throw std::runtime_error("Existing frame evidence is preserved");directory=output;
        expected_stream=data.stream;expected_unique=data.unique;references=(u32)data.indices.size();expected_mask=0;
        if(!allocator) {
            require(device->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT,IID_PPV_ARGS(&allocator)),"Frame allocator");
            require(device->CreateCommandList(0,D3D12_COMMAND_LIST_TYPE_DIRECT,allocator.Get(),nullptr,IID_PPV_ARGS(&list)),"Frame list");
        } else {require(allocator->Reset(),"Reset completed allocator");require(list->Reset(allocator.Get(),nullptr),"Reset completed list");}
    }
    void consume(ID3D12Device* device,const Graphics& graphics) {
        height=((references+255)/256)*16;D3D12_HEAP_PROPERTIES hp{};hp.Type=D3D12_HEAP_TYPE_DEFAULT;
        D3D12_RESOURCE_DESC d{};d.Dimension=D3D12_RESOURCE_DIMENSION_TEXTURE2D;d.Width=256;d.Height=height;
        d.DepthOrArraySize=d.MipLevels=d.SampleDesc.Count=1;d.Format=DXGI_FORMAT_R32G32B32A32_UINT;d.Flags=D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET;
        D3D12_CLEAR_VALUE clear{};clear.Format=d.Format;
        require(device->CreateCommittedResource(&hp,D3D12_HEAP_FLAG_NONE,&d,D3D12_RESOURCE_STATE_RENDER_TARGET,&clear,IID_PPV_ARGS(&target)),"Integer RT");
        D3D12_DESCRIPTOR_HEAP_DESC hd{};hd.Type=D3D12_DESCRIPTOR_HEAP_TYPE_RTV;hd.NumDescriptors=1;
        require(device->CreateDescriptorHeap(&hd,IID_PPV_ARGS(&rtv)),"RTV heap");const auto handle=rtv->GetCPUDescriptorHandleForHeapStart();
        device->CreateRenderTargetView(target.Get(),nullptr,handle);device->GetCopyableFootprints(&d,0,1,0,&footprint,nullptr,nullptr,&bytes);
        readback=buffer(device,(size_t)bytes,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
        list->SetPipelineState(graphics.pipeline.Get());list->SetGraphicsRootSignature(graphics.root.Get());
        const uint32_t constants[]={references,height};list->SetGraphicsRoot32BitConstants(0,2,constants,0);
        const D3D12_VIEWPORT viewport{0,0,256,(float)height,0,1};const D3D12_RECT scissor{0,0,256,(LONG)height};
        list->RSSetViewports(1,&viewport);list->RSSetScissorRects(1,&scissor);list->OMSetRenderTargets(1,&handle,FALSE,nullptr);
        const float zeros[4]={0,0,0,0};list->ClearRenderTargetView(handle,zeros,0,nullptr);
        list->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_POINTLIST);list->IASetVertexBuffers(0,1,&bindings.vertices);list->IASetIndexBuffer(&bindings.indices);
        list->DrawIndexedInstanced(references,16,0,0,0);
        D3D12_RESOURCE_BARRIER barrier{};barrier.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;barrier.Transition.pResource=target.Get();
        barrier.Transition.Subresource=D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;barrier.Transition.StateBefore=D3D12_RESOURCE_STATE_RENDER_TARGET;barrier.Transition.StateAfter=D3D12_RESOURCE_STATE_COPY_SOURCE;
        list->ResourceBarrier(1,&barrier);D3D12_TEXTURE_COPY_LOCATION src{},dst{};src.pResource=target.Get();src.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
        dst.pResource=readback.Get();dst.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;dst.PlacedFootprint=footprint;list->CopyTextureRegion(&dst,0,0,0,&src,nullptr);
    }
    void verify_raster() {
        D3D12_RANGE range{0,(SIZE_T)bytes};void* mapped=nullptr;require(readback->Map(0,&range,&mapped),"Map raster readback");
        std::vector<uint8_t> full((const uint8_t*)mapped,(const uint8_t*)mapped+bytes);D3D12_RANGE empty{0,0};readback->Unmap(0,&empty);
        std::vector<rsx_vertex_bits> actual(references);
        for(uint32_t i=0;i<references;++i)for(uint32_t attr=0;attr<16;++attr) {
            const size_t at=footprint.Offset+(size_t)((i/256)*16+attr)*footprint.Footprint.RowPitch+(i%256)*16;
            std::memcpy(actual[i].component[attr],full.data()+at,16);
        }
        save(directory/"raster-readback.bin",full);save(directory/"raster-stream.bin",actual);save(directory/"cpu-expected-stream.bin",expected_stream);
        if(actual.size()!=expected_stream.size() || std::memcmp(actual.data(),expected_stream.data(),actual.size()*256)) {
            size_t diffs=0;for(size_t i=0;i<actual.size();++i)for(size_t a=0;a<16;++a)for(size_t k=0;k<4;++k)
                if(actual[i].component[a][k]!=expected_stream[i].component[a][k]){if(diffs++<12)std::fprintf(stderr,"IA DIFF index=%zu attr=%zu component=%zu cpu=%08x actual=%08x\n",i,a,k,expected_stream[i].component[a][k],actual[i].component[a][k]);}
            throw std::runtime_error("Graphics consumer stream differs");
        }
        raster_refs+=references;checked_words+=(uint64_t)references*64;
    }
};
struct Executor {
    rsx_vertex_compute* value=nullptr;
    ~Executor(){if(value){const auto status=rsx_vertex_compute_destroy(&value);if(status!=RSX_COMPUTE_OK)std::fprintf(stderr,"Retain executor after failed test: %s\n",rsx_vertex_compute_status_name(status));}}
};
// Declared after all GPU owners. On exceptions release all test queue gates,
// then drain queued work before their ordinary COM destructors run.
struct Drain {
    ID3D12Device* device;ID3D12CommandQueue* queue;std::vector<ComPtr<ID3D12Fence>>& gates;
    ~Drain(){for(auto& gate:gates)gate->Signal(1);ComPtr<ID3D12Fence> done;
        if(SUCCEEDED(device->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&done))) && SUCCEEDED(queue->Signal(done.Get(),1))) {
            HANDLE event=CreateEventW(nullptr,FALSE,FALSE,nullptr);if(event){if(SUCCEEDED(done->SetEventOnCompletion(1,event)))WaitForSingleObject(event,15000);CloseHandle(event);}
        }}
};
static rsx_vertex_compute_result complete(rsx_vertex_compute* c,Frame& frame,bool diagnostic) {
    rsx_vertex_compute_result result{};const auto wanted=frame.expected_mask?RSX_COMPUTE_GPU_REJECTED:RSX_COMPUTE_OK;
    auto status=RSX_COMPUTE_BUSY;auto started=std::chrono::steady_clock::now();
    do {status=rsx_vertex_compute_wait(c,frame.lease,1000,&result);
        if(std::chrono::steady_clock::now()-started>std::chrono::seconds(15))throw std::runtime_error("Executor completion watchdog expired");
    }while(status==RSX_COMPUTE_BUSY);
    expect(status,wanted,"Completion");if(result.failure_mask!=frame.expected_mask || result.guard_differences)throw std::runtime_error("Counter/guard result differs");
    rsx_vertex_compute_phase phase{};expect(rsx_vertex_compute_get_phase(c,frame.lease,&phase),RSX_COMPUTE_OK,"Complete phase");
    if(phase!=RSX_COMPUTE_COMPLETE)throw std::runtime_error("Completed phase was not published");
    rsx_vertex_compute_result again{};expect(rsx_vertex_compute_collect(c,frame.lease,&again),wanted,"Idempotent collect");
    if(std::memcmp(&result,&again,sizeof result))throw std::runtime_error("Repeated completion changed result");
    if(diagnostic) {
        size_t required=0;expect(rsx_vertex_compute_readback(c,frame.lease,nullptr,0,&required),RSX_COMPUTE_CAPACITY,"Snapshot size");
        std::array<uint8_t,4> snapshot_probe{0x5c,0x5c,0x5c,0x5c};size_t n=0;
        expect(rsx_vertex_compute_readback(c,frame.lease,snapshot_probe.data(),snapshot_probe.size(),&n),RSX_COMPUTE_CAPACITY,"Snapshot capacity");
        if(n!=required || snapshot_probe!=std::array<uint8_t,4>{0x5c,0x5c,0x5c,0x5c})throw std::runtime_error("Small readback target was changed");
        expect(rsx_vertex_compute_readback(c,frame.lease,(void*)(UINTPTR_MAX-4),required,&n),RSX_COMPUTE_INVALID,"Snapshot pointer wrap");
        std::vector<uint8_t> bytes(required);expect(rsx_vertex_compute_readback(c,frame.lease,bytes.data(),bytes.size(),&required),RSX_COMPUTE_OK,"Snapshot");
        save(frame.directory/"executor-readback.bin",bytes);save(frame.directory/"gpu-expected-jobs.bin",frame.expected_unique);
        if(std::memcmp(bytes.data()+256,frame.expected_unique.data(),frame.expected_unique.size()*256))throw std::runtime_error("Executor unique output differs");
    } else {size_t n=0;expect(rsx_vertex_compute_readback(c,frame.lease,nullptr,0,&n),RSX_COMPUTE_UNSUPPORTED,"No production full readback");}
    return result;
}
static void submit(rsx_vertex_compute* c,ID3D12CommandQueue* queue,Frame& frame) {
    require(frame.list->Close(),"Close combined compute/graphics list");ID3D12CommandList* lists[]={frame.list.Get()};queue->ExecuteCommandLists(1,lists);
    expect(rsx_vertex_compute_submitted(c,frame.lease,frame.list.Get()),RSX_COMPUTE_OK,"Notify submission");++submissions;
}
static int run(const fs::path& root,const fs::path& shader_file,const fs::path& graphics_file,const fs::path& output) {
    if(!fs::create_directory(output))throw std::runtime_error("Existing executor test output is preserved");
    ComPtr<ID3D12Debug> debug;require(D3D12GetDebugInterface(IID_PPV_ARGS(&debug)),"Require debug layer");debug->EnableDebugLayer();
    ComPtr<IDXGIFactory4> factory;require(CreateDXGIFactory1(IID_PPV_ARGS(&factory)),"DXGI factory");
    ComPtr<IDXGIAdapter1> adapter;ComPtr<ID3D12Device> device;DXGI_ADAPTER_DESC1 adapter_desc{};
    for(UINT i=0;factory->EnumAdapters1(i,&adapter)!=DXGI_ERROR_NOT_FOUND;++i) {
        adapter->GetDesc1(&adapter_desc);if(!(adapter_desc.Flags&DXGI_ADAPTER_FLAG_SOFTWARE) && SUCCEEDED(D3D12CreateDevice(adapter.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&device))))break;adapter.Reset();
    }
    if(!device)throw std::runtime_error("No hardware D3D12 device");
    D3D12_COMMAND_QUEUE_DESC q{};q.Type=D3D12_COMMAND_LIST_TYPE_DIRECT;ComPtr<ID3D12CommandQueue> queue;
    require(device->CreateCommandQueue(&q,IID_PPV_ARGS(&queue)),"DIRECT queue");
    auto cs=shader(shader_file,"main","cs_5_0",output/"vertex-compute.dxbc");Graphics graphics(device.Get(),graphics_file,output);
    {
        rsx_vertex_compute* invalid=nullptr;HRESULT error=S_OK;
        rsx_vertex_compute_config config{5,1024,2*1024*1024,16384,65536,0};
        expect(rsx_vertex_compute_create(&invalid,device.Get(),queue.Get(),&config,cs->GetBufferPointer(),cs->GetBufferSize(),&error),RSX_COMPUTE_INVALID,"Too many slots");
        config={4,4096,64*1024*1024,RSX_VERTEX_BATCH_MAX_JOBS,1u<<22,1};
        expect(rsx_vertex_compute_create(&invalid,device.Get(),queue.Get(),&config,cs->GetBufferPointer(),cs->GetBufferSize(),&error),RSX_COMPUTE_CAPACITY,"Resource-byte budget");
        config={1,1,4,1,1,0};ComPtr<ID3D12CommandQueue> copy_queue;D3D12_COMMAND_QUEUE_DESC copy_desc{};copy_desc.Type=D3D12_COMMAND_LIST_TYPE_COPY;
        require(device->CreateCommandQueue(&copy_desc,IID_PPV_ARGS(&copy_queue)),"COPY control queue");
        expect(rsx_vertex_compute_create(&invalid,device.Get(),copy_queue.Get(),&config,cs->GetBufferPointer(),cs->GetBufferSize(),&error),RSX_COMPUTE_INVALID,"Reject COPY executor queue");
        if(invalid)throw std::runtime_error("Rejected creation published an executor");
        Executor tiny;expect(rsx_vertex_compute_create(&tiny.value,device.Get(),queue.Get(),&config,cs->GetBufferPointer(),cs->GetBufferSize(),&error),RSX_COMPUTE_OK,"Tiny executor");
        Dataset data(root,"real");auto batch=data.batch();rsx_vertex_compute_lease untouched{17,19,23,29},saved=untouched;
        expect(rsx_vertex_compute_prepare(tiny.value,0,&batch,&untouched),RSX_COMPUTE_CAPACITY,"Valid batch exceeds tiny capacity");
        if(std::memcmp(&untouched,&saved,sizeof saved))throw std::runtime_error("Capacity failure published a partial lease");
        expect(rsx_vertex_compute_destroy(&tiny.value),RSX_COMPUTE_OK,"Destroy unused tiny executor");
    }
    std::ofstream cycles(output/"cycles.jsonl");rsx_vertex_compute_lease prior_context{};
    for(uint32_t diagnostic=0;diagnostic<2;++diagnostic) {
        Executor executor;std::array<std::unique_ptr<Frame>,2> frames;std::vector<ComPtr<ID3D12Fence>> gates;
        Drain drain{device.Get(),queue.Get(),gates};
        rsx_vertex_compute_config config{2,1024,2*1024*1024,16384,65536,diagnostic};HRESULT error=S_OK;
        expect(rsx_vertex_compute_create(&executor.value,device.Get(),queue.Get(),&config,cs->GetBufferPointer(),cs->GetBufferSize(),&error),RSX_COMPUTE_OK,"Create executor");
        if(error!=S_OK)throw std::runtime_error("Successful creation retained error");
        if(diagnostic){rsx_vertex_compute_result result{};expect(rsx_vertex_compute_collect(executor.value,prior_context,&result),RSX_COMPUTE_STALE,"Cross-context lease");++stale_checks;}
        std::array<rsx_vertex_compute_lease,2> old{};std::array<D3D12_GPU_VIRTUAL_ADDRESS,2> vb{},ib{};
        ComPtr<ID3D12Fence> gate;require(device->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&gate)),"Queue gate");gates.push_back(gate);
        require(queue->Wait(gate.Get(),1),"Gate DIRECT queue");
        for(uint32_t cycle=0;cycle<8;++cycle) {
            static const char* names[]={"normal","nofreq","runs","real"};const char* mode=names[cycle%4];const uint32_t slot=cycle%2;
            if(cycle>=2) {
                Frame& previous=*frames[slot];const auto result=complete(executor.value,previous,diagnostic!=0);previous.verify_raster();
                cycles<<"{\"diagnostic\":"<<diagnostic<<",\"cycle\":"<<cycle-2<<",\"slot\":"<<slot<<",\"generation\":"<<result.generation<<",\"fence\":"<<result.fence_value<<",\"raster_references\":"<<previous.references<<",\"failure_mask\":0,\"guard_differences\":0}\n";
            }
            Dataset data(root,mode);if(!frames[slot])frames[slot]=std::make_unique<Frame>();
            const std::string id=std::string(diagnostic?"diagnostic":"production")+"-"+std::to_string(cycle)+"-"+mode;
            frames[slot]->begin(device.Get(),output/id,data);Frame& frame=*frames[slot];auto batch=data.batch();
            if(cycle==0) {
                auto bad=batch;bad.raw=(u8*)(UINTPTR_MAX-4);rsx_vertex_compute_lease unchanged{17,19,23,29},saved=unchanged;
                expect(rsx_vertex_compute_prepare(executor.value,slot,&bad,&unchanged),RSX_COMPUTE_INVALID,"Source pointer wrap");
                bad=batch;bad.job_count=0;expect(rsx_vertex_compute_prepare(executor.value,slot,&bad,&unchanged),RSX_COMPUTE_INVALID,"Empty jobs");
                expect(rsx_vertex_compute_prepare(executor.value,2,&batch,&unchanged),RSX_COMPUTE_INVALID,"Invalid slot");
                if(std::memcmp(&unchanged,&saved,sizeof saved))throw std::runtime_error("Rejected prepare changed output lease");
            }
            expect(rsx_vertex_compute_prepare(executor.value,slot,&batch,&frame.lease),RSX_COMPUTE_OK,"Prepare copied batch");
            rsx_vertex_compute_phase phase{};expect(rsx_vertex_compute_get_phase(executor.value,frame.lease,&phase),RSX_COMPUTE_OK,"Prepared phase");
            if(phase!=RSX_COMPUTE_PREPARED)throw std::runtime_error("Prepared phase differs");
            if(cycle>=2){rsx_vertex_compute_result result{};expect(rsx_vertex_compute_collect(executor.value,old[slot],&result),RSX_COMPUTE_STALE,"Old slot lease");++stale_checks;}
            rsx_vertex_compute_lease untouched{};expect(rsx_vertex_compute_prepare(executor.value,slot,&batch,&untouched),RSX_COMPUTE_BUSY,"Prepared overwrite");
            expect(rsx_vertex_compute_submitted(executor.value,frame.lease,frame.list.Get()),RSX_COMPUTE_BAD_STATE,"Submission before recording");
            expect(rsx_vertex_compute_record(executor.value,frame.lease,frame.list.Get()),RSX_COMPUTE_OK,"Record compute");
            expect(rsx_vertex_compute_get_phase(executor.value,frame.lease,&phase),RSX_COMPUTE_OK,"Recorded phase");
            if(phase!=RSX_COMPUTE_RECORDED)throw std::runtime_error("Recorded phase differs");
            expect(rsx_vertex_compute_submitted(executor.value,frame.lease,nullptr),RSX_COMPUTE_BAD_STATE,"Wrong originating list");
            expect(rsx_vertex_compute_record(executor.value,frame.lease,frame.list.Get()),RSX_COMPUTE_BAD_STATE,"Double recording");
            expect(rsx_vertex_compute_cancel(executor.value,frame.lease),RSX_COMPUTE_BAD_STATE,"Cancel recorded work");
            expect(rsx_vertex_compute_get_bindings(executor.value,frame.lease,&frame.bindings),RSX_COMPUTE_OK,"Get graphics bindings");
            if(cycle>=2){if(vb[slot]!=frame.bindings.vertices.BufferLocation || ib[slot]!=frame.bindings.indices.BufferLocation)throw std::runtime_error("Slot resources were reallocated");++reuses;}
            vb[slot]=frame.bindings.vertices.BufferLocation;ib[slot]=frame.bindings.indices.BufferLocation;old[slot]=frame.lease;prior_context=frame.lease;
            data.poison();frame.consume(device.Get(),graphics);submit(executor.value,queue.Get(),frame);
            expect(rsx_vertex_compute_get_phase(executor.value,frame.lease,&phase),RSX_COMPUTE_OK,"In-flight phase");
            if(phase!=RSX_COMPUTE_IN_FLIGHT)throw std::runtime_error("In-flight phase differs");
            expect(rsx_vertex_compute_submitted(executor.value,frame.lease,frame.list.Get()),RSX_COMPUTE_BAD_STATE,"Duplicate submission notification");
            expect(rsx_vertex_compute_abandon(executor.value,frame.lease,frame.list.Get()),RSX_COMPUTE_BAD_STATE,"Abandon submitted work");
            expect(rsx_vertex_compute_prepare(executor.value,slot,&batch,&untouched),RSX_COMPUTE_BUSY,"In-flight overwrite");
            if(cycle<2) {
                rsx_vertex_compute_result result{};expect(rsx_vertex_compute_collect(executor.value,frame.lease,&result),RSX_COMPUTE_BUSY,"Gated completion");
                expect(rsx_vertex_compute_wait(executor.value,frame.lease,1,&result),RSX_COMPUTE_BUSY,"Gated timeout");
                expect(rsx_vertex_compute_wait(executor.value,frame.lease,15001,&result),RSX_COMPUTE_INVALID,"Bounded wait");
                size_t n=0;expect(rsx_vertex_compute_readback(executor.value,frame.lease,nullptr,0,&n),
                    diagnostic?RSX_COMPUTE_BAD_STATE:RSX_COMPUTE_UNSUPPORTED,"No in-flight readback");
                rsx_vertex_compute* pointer=executor.value;expect(rsx_vertex_compute_destroy(&executor.value),RSX_COMPUTE_BUSY,"Gated destroy");
                if(pointer!=executor.value)throw std::runtime_error("Busy destroy lost context");++gated;
            }
            if(cycle==1)require(gate->Signal(1),"Release queue gate");
        }
        for(uint32_t slot=0;slot<2;++slot) {
            Frame& frame=*frames[slot];const auto result=complete(executor.value,frame,diagnostic!=0);frame.verify_raster();
            cycles<<"{\"diagnostic\":"<<diagnostic<<",\"cycle\":"<<6+slot<<",\"slot\":"<<slot<<",\"generation\":"<<result.generation<<",\"fence\":"<<result.fence_value<<",\"raster_references\":"<<frame.references<<",\"failure_mask\":0,\"guard_differences\":0}\n";
        }
        if(diagnostic)for(uint32_t negative=0;negative<2;++negative)for(uint32_t repair=0;repair<2;++repair) {
            const uint32_t slot=negative;Dataset data(root,"real");Frame& frame=*frames[slot];
            frame.begin(device.Get(),output/("negative-"+std::to_string(negative)+"-repair-"+std::to_string(repair)),data);
            if(!repair) {
                frame.expected_mask=negative?2:4;
                if(negative){data.jobs[0].draw=UINT32_MAX;std::memset(&frame.expected_unique[0],0xa5,256);}
                else {data.packets[0].magic=0;for(size_t i=0;i<data.jobs.size();++i)if(data.jobs[i].draw==0)std::memset(&frame.expected_unique[i],0xa5,256);}
            }
            auto batch=data.batch();expect(rsx_vertex_compute_prepare(executor.value,slot,&batch,&frame.lease),RSX_COMPUTE_OK,"Adversarial/repair prepare");
            expect(rsx_vertex_compute_record(executor.value,frame.lease,frame.list.Get()),RSX_COMPUTE_OK,"Adversarial/repair record");
            expect(rsx_vertex_compute_get_bindings(executor.value,frame.lease,&frame.bindings),RSX_COMPUTE_OK,"Adversarial/repair bindings");
            data.poison();if(repair)frame.consume(device.Get(),graphics);submit(executor.value,queue.Get(),frame);
            const auto result=complete(executor.value,frame,true);if(repair)frame.verify_raster();
            cycles<<"{\"diagnostic\":1,\"negative\":"<<negative<<",\"repair\":"<<repair<<",\"slot\":"<<slot<<",\"generation\":"<<result.generation<<",\"fence\":"<<result.fence_value<<",\"raster_references\":"<<(repair?frame.references:0)<<",\"failure_mask\":"<<result.failure_mask<<",\"guard_differences\":0}\n";
        }
        // Prepared cancellation and recorded-list abandonment never submit work.
        Dataset data(root,"real");auto batch=data.batch();rsx_vertex_compute_lease canceled{};
        expect(rsx_vertex_compute_prepare(executor.value,0,&batch,&canceled),RSX_COMPUTE_OK,"Cancel preparation");
        expect(rsx_vertex_compute_cancel(executor.value,canceled),RSX_COMPUTE_OK,"Cancel unrecorded slot");
        rsx_vertex_compute_result result{};expect(rsx_vertex_compute_collect(executor.value,canceled,&result),RSX_COMPUTE_STALE,"Canceled lease");++stale_checks;
        Frame& frame=*frames[0];frame.begin(device.Get(),output/(diagnostic?"abandoned-diagnostic":"abandoned-production"),data);
        expect(rsx_vertex_compute_prepare(executor.value,0,&batch,&frame.lease),RSX_COMPUTE_OK,"Abandon preparation");
        expect(rsx_vertex_compute_record(executor.value,frame.lease,frame.list.Get()),RSX_COMPUTE_OK,"Abandon recording");
        expect(rsx_vertex_compute_destroy(&executor.value),RSX_COMPUTE_BUSY,"Recorded destroy");
        require(frame.list->Close(),"Close discarded list");require(frame.allocator->Reset(),"Reset never-submitted allocator");
        require(frame.list->Reset(frame.allocator.Get(),nullptr),"Discard recorded commands");
        expect(rsx_vertex_compute_abandon(executor.value,frame.lease,frame.list.Get()),RSX_COMPUTE_OK,"Abandon reset list");
        require(frame.list->Close(),"Close empty discarded list");
        expect(rsx_vertex_compute_destroy(&executor.value),RSX_COMPUTE_OK,"Destroy completed executor");
    }
    cycles.close();if(!cycles)throw std::runtime_error("Could not preserve cycle results");
    ComPtr<ID3D12InfoQueue> info;require(device.As(&info),"Debug info queue");unsigned debug_errors=0;
    std::ofstream messages(output/"d3d12-messages.log");
    for(UINT64 i=0;i<info->GetNumStoredMessagesAllowedByRetrievalFilter();++i) {
        SIZE_T bytes=0;info->GetMessage(i,nullptr,&bytes);std::vector<uint8_t> storage(bytes);auto* message=(D3D12_MESSAGE*)storage.data();
        require(info->GetMessage(i,message,&bytes),"Read debug message");messages<<(unsigned)message->Severity<<": "<<message->pDescription<<'\n';
        if(message->Severity<=D3D12_MESSAGE_SEVERITY_ERROR){++debug_errors;std::fprintf(stderr,"D3D12 ERROR %s\n",message->pDescription);}
    }
    std::printf("{\"vendor\":%u,\"device\":%u,\"software\":false,\"debug_layer\":true,\"debug_errors\":%u,"
        "\"submissions\":%llu,\"raster_references\":%llu,\"raster_words\":%llu,\"api_rejections\":%llu,"
        "\"gated_busy_checks\":%llu,\"resource_reuses\":%llu,\"stale_lease_checks\":%llu,\"producer_poisoned\":true,"
        "\"native_c_executor\":true,\"graphics_consumer_checked\":true,\"performance_validated\":false}\n",
        adapter_desc.VendorId,adapter_desc.DeviceId,debug_errors,submissions,raster_refs,checked_words,rejected,gated,reuses,stale_checks);
    return debug_errors?1:0;
}
int main(int argc,char** argv) {
    if(argc!=5){std::fprintf(stderr,"usage: compute-test FROZEN_BATCH_ROOT COMPUTE_HLSL CONSUMER_HLSL NEW_OUTPUT\n");return 2;}
    try{return run(argv[1],argv[2],argv[3],argv[4]);}catch(const std::exception& e){std::fprintf(stderr,"FAIL %s\n",e.what());return 1;}
}
