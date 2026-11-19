// Three-way CPU materialization replay against frozen original CPU and hardware GPU outputs.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <filesystem>
#include <fstream>
#include <vector>
#include <array>
#include <cstring>
#include <cstdio>
#include <cfenv>
#include <stdexcept>
#include <xmmintrin.h>
#include "rsx_vertex_decode.h"
namespace fs=std::filesystem;
template<class T> static std::vector<T> read(const fs::path& path,size_t limit) {
    const auto size=fs::file_size(path);
    if(size>limit || size%sizeof(T))throw std::runtime_error("Invalid materialization input size");
    std::vector<T> data((size_t)size/sizeof(T));std::ifstream f(path,std::ios::binary);
    f.read(reinterpret_cast<char*>(data.data()),(std::streamsize)size);
    if(!f)throw std::runtime_error("Incomplete materialization input");return data;
}
template<class T> static void save(const fs::path& path,const std::vector<T>& data) {
    if(fs::exists(path))throw std::runtime_error("Existing materialization evidence is preserved");
    std::ofstream f(path,std::ios::binary);f.write(reinterpret_cast<const char*>(data.data()),(std::streamsize)(data.size()*sizeof(T)));
    if(!f)throw std::runtime_error("Could not preserve materialization result");
}
struct Materialized {std::vector<rsx_vertex_bits> vertices;std::vector<uint32_t> indices,keys;};
static uint64_t env_checks=0,range_checks=0;
static Materialized materialize(const rsx_vertex_batch& batch,const rsx_vertex_batch_draw& range) {
    std::vector<rsx_vertex_bits> vertices((size_t)range.job_count+2);std::memset(vertices.data(),0xa5,vertices.size()*256);
    std::vector<uint32_t> indices((size_t)range.index_count+128,0xa5a5a5a5u),keys((size_t)range.job_count+128,0xa5a5a5a5u);
    fenv_t before{},after{};if(std::fegetenv(&before))throw std::runtime_error("Read caller FP environment failed");
    const auto mxcsr=_mm_getcsr();
    auto status=rsx_vertex_batch_materialize(&batch,&range,vertices.data()+1,range.job_count,
        indices.data()+64,range.index_count,keys.data()+64,range.job_count);
    if(status!=RSX_DECODE_OK)throw std::runtime_error(std::string("CPU materialization rejected: ")+rsx_vertex_decode_status_name(status));
    if(std::fegetenv(&after) || std::memcmp(&before,&after,sizeof before) || mxcsr!=_mm_getcsr())
        throw std::runtime_error("Caller FP environment changed");++env_checks;
    const auto* bytes=reinterpret_cast<const uint8_t*>(vertices.data());
    for(size_t k=0;k<256;++k)if(bytes[k]!=0xa5 || bytes[(vertices.size()-1)*256+k]!=0xa5)throw std::runtime_error("VB guard overwritten");
    for(size_t k=0;k<64;++k)if(indices[k]!=0xa5a5a5a5u || indices[indices.size()-64+k]!=0xa5a5a5a5u ||
        keys[k]!=0xa5a5a5a5u || keys[keys.size()-64+k]!=0xa5a5a5a5u)throw std::runtime_error("IB/key guard overwritten");
    Materialized out;out.vertices.assign(vertices.begin()+1,vertices.end()-1);
    out.indices.assign(indices.begin()+64,indices.end()-64);out.keys.assign(keys.begin()+64,keys.end()-64);++range_checks;return out;
}
static void require_equal(const void* a,const void* b,size_t bytes,const char* label) {
    if(std::memcmp(a,b,bytes))throw std::runtime_error(std::string("Materialization differs: ")+label);
}
static int run(const fs::path& input,const fs::path& output) {
    if(!fs::create_directory(output))throw std::runtime_error("Existing replay directory is preserved");
    uint64_t total_refs=0,total_jobs=0;std::ofstream details(output/"results.jsonl");
    for(const char* mode:{"normal","nofreq","runs","real"}) {
        const fs::path directory=input/mode,valid=directory/"valid",target=output/mode;
        if(!fs::create_directory(target))throw std::runtime_error("Existing replay mode is preserved");
        auto packets=read<rsx_vertex_packet>(valid/"input-0.bin",1024*800);
        auto raw=read<uint8_t>(valid/"input-1.bin",16*1024*1024);
        auto jobs=read<rsx_vertex_job>(valid/"input-2.bin",65536*8);
        auto indices=read<uint32_t>(directory/"remapped-indices.bin",65536*4);
        auto chunks=read<rsx_vertex_batch_draw>(directory/"draw-ranges.bin",1024*16);
        auto plans=read<rsx_vertex_batch_draw>(directory/"draw-plan.bin",1024*16);
        auto original=read<rsx_vertex_bits>(directory/"original-cpu-stream.bin",65536*256);
        auto gpu=read<rsx_vertex_bits>(valid/"gpu-actual.bin",65536*256);
        auto constants=read<uint32_t>(valid/"root-constants.bin",16);
        if(packets.empty() || packets.size()!=chunks.size() || jobs.size()!=gpu.size() || original.size()!=indices.size() ||
           constants!=std::vector<uint32_t>{(u32)jobs.size(),(u32)packets.size(),(u32)raw.size(),(u32)(jobs.size()*8)})
            throw std::runtime_error("Frozen batch accounting differs");
        rsx_vertex_batch batch{};batch.packets=packets.data();batch.packet_count=batch.packet_capacity=(u32)packets.size();
        batch.raw=raw.data();batch.raw_count=batch.raw_capacity=(u32)raw.size();
        batch.jobs=jobs.data();batch.job_count=batch.job_capacity=(u32)jobs.size();
        batch.indices=indices.data();batch.index_count=batch.index_capacity=(u32)indices.size();
        batch.draws=chunks.data();batch.draw_capacity=(u32)chunks.size();
        if(std::fesetround(FE_TOWARDZERO) || std::feclearexcept(FE_ALL_EXCEPT) ||
           std::feraiseexcept(FE_INVALID|FE_DIVBYZERO|FE_INEXACT))throw std::runtime_error("Set test FP environment failed");
        const rsx_vertex_batch_draw full={0,batch.index_count,0,batch.job_count};
        auto result=materialize(batch,full);
        require_equal(result.vertices.data(),gpu.data(),gpu.size()*256,"full VB vs hardware GPU");
        require_equal(result.indices.data(),indices.data(),indices.size()*4,"full IB");
        std::vector<rsx_vertex_bits> expanded;expanded.reserve(indices.size());
        for(size_t i=0;i<result.indices.size();++i) {
            if(result.indices[i]>=result.vertices.size())throw std::runtime_error("Materialized IB out of range");
            expanded.push_back(result.vertices[result.indices[i]]);
        }
        require_equal(expanded.data(),original.data(),original.size()*256,"full stream vs original CPU");
        for(size_t slot=0;slot<jobs.size();++slot) {
            const auto& job=jobs[slot];if(job.draw>=packets.size())throw std::runtime_error("Frozen job invalid");
            const auto& p=packets[job.draw];const size_t address=(size_t)p.raw_base+p.index_offset+(size_t)job.ordinal*4;
            if(job.ordinal>=p.vertex_count || address+4>raw.size())throw std::runtime_error("Frozen key range invalid");
            uint32_t expected;std::memcpy(&expected,raw.data()+address,4);
            if(result.keys[slot]!=expected)throw std::runtime_error("Materialized original key differs");
        }
        size_t planned_indices=0,planned_jobs=0;
        const int rounds[]={FE_TONEAREST,FE_DOWNWARD,FE_UPWARD,FE_TOWARDZERO};
        for(size_t i=0;i<plans.size();++i) {
            const auto& p=plans[i];if(p.first_index!=planned_indices || p.first_job!=planned_jobs ||
                (size_t)p.first_index+p.index_count>original.size() || (size_t)p.first_job+p.job_count>gpu.size())
                throw std::runtime_error("Frozen draw plan does not partition output");
            if(std::fesetround(rounds[(i+1)%4]))throw std::runtime_error("Set per-draw FP mode failed");
            auto part=materialize(batch,p);require_equal(part.vertices.data(),gpu.data()+p.first_job,p.job_count*256,"per-draw VB");
            for(size_t k=0;k<part.indices.size();++k) {
                if(part.indices[k]>=part.vertices.size() || part.indices[k]+p.first_job!=indices[p.first_index+k])
                    throw std::runtime_error("Local draw IB differs");
                require_equal(&part.vertices[part.indices[k]],&original[p.first_index+k],256,"per-draw reconstructed CPU stream");
            }
            require_equal(part.keys.data(),result.keys.data()+p.first_job,p.job_count*4,"per-draw keys");
            planned_indices+=p.index_count;planned_jobs+=p.job_count;
        }
        if(planned_indices!=indices.size() || planned_jobs!=jobs.size())throw std::runtime_error("Frozen plan totals differ");
        save(target/"cpu-vertices.bin",result.vertices);save(target/"cpu-indices.bin",result.indices);
        save(target/"cpu-keys.bin",result.keys);save(target/"cpu-reconstructed-stream.bin",expanded);
        details<<"{\"mode\":\""<<mode<<"\",\"packets\":"<<packets.size()<<",\"references\":"<<indices.size()
            <<",\"jobs\":"<<jobs.size()<<",\"draw_ranges\":"<<plans.size()<<",\"bit_differences\":0}\n";
        total_refs+=indices.size();total_jobs+=jobs.size();
    }
    details.close();if(!details)throw std::runtime_error("Could not save replay details");
    std::printf("{\"mode_count\":4,\"index_references\":%llu,\"unique_jobs\":%llu,\"components\":%llu,"
        "\"materialized_ranges\":%llu,\"fenv_checks\":%llu,\"bit_differences\":0,\"guards_passed\":true,"
        "\"original_cpu_and_gpu_equal\":true,\"performance_validated\":false}\n",total_refs,total_jobs,total_refs*64,range_checks,env_checks);return 0;
}
int main(int argc,char**argv) {
    if(argc!=3){std::fprintf(stderr,"usage: materialization-replay FROZEN_BATCH_ORACLE NEW_OUTPUT\n");return 2;}
    try{return run(argv[1],argv[2]);}catch(const std::exception& e){std::fprintf(stderr,"FAIL %s\n",e.what());return 1;}
}
