// Replay immutable live-draw packets through the independently tested GPU decoder.
#include "gpu-packet-runner.h"
#include "rsx_vertex_packet.h"
#include <algorithm>
namespace fs=std::filesystem;
struct Job {uint32_t draw,ordinal;};
static std::vector<uint8_t> load(const fs::path& path,size_t limit) {
    const auto size=fs::file_size(path);
    if(!size || size>limit)throw std::runtime_error("Capture file exceeds replay bounds");
    std::vector<uint8_t> data((size_t)size);std::ifstream f(path,std::ios::binary);
    f.read(reinterpret_cast<char*>(data.data()),(std::streamsize)data.size());
    if(!f)throw std::runtime_error("Incomplete capture file");return data;
}
int main(int argc,char**argv) {
    try {
        if(argc!=4)throw std::runtime_error("Usage: replay SHADER CAPTURE_DIRECTORY NEW_OUTPUT_DIRECTORY");
        const fs::path shader=argv[1],capture=argv[2],output=argv[3];
        if(!fs::create_directory(output))throw std::runtime_error("Existing replay evidence is preserved");
        std::vector<fs::path> samples;
        for(const auto& item:fs::directory_iterator(capture))
            if(item.is_regular_file() && item.path().extension()==".complete" &&
               item.path().stem().string().rfind("draw-",0)==0)samples.push_back(item.path());
        std::sort(samples.begin(),samples.end());
        if(samples.empty() || samples.size()>16)throw std::runtime_error("Expected 1..16 completed capture samples");
        size_t differences=0,guards=0,vertices=0;unsigned errors=0;uint32_t masks=0,vendor=0,device=0;
        bool debug=true,software=false;
        std::ofstream details(output/"draw-results.jsonl");
        for(const auto& sample:samples) {
            const auto id=sample.stem().string();
            auto packet_bytes=load(capture/(id+".packet.bin"),sizeof(rsx_vertex_packet));
            if(packet_bytes.size()!=sizeof(rsx_vertex_packet))throw std::runtime_error("Packet ABI size mismatch");
            rsx_vertex_packet packet;std::memcpy(&packet,packet_bytes.data(),sizeof packet);
            if(packet.magic!=RSX_VERTEX_PACKET_MAGIC || packet.version!=RSX_VERTEX_PACKET_VERSION ||
               !packet.vertex_count || packet.vertex_count>2048 || packet.raw_base)
                throw std::runtime_error("Capture packet header invalid");
            auto raw=load(capture/(id+".raw.bin"),4*1024*1024);
            auto expected=load(capture/(id+".cpu-expected.bin"),2048*256);
            if(raw.size()!=packet.raw_bytes || raw.size()%4 || expected.size()!=(size_t)packet.vertex_count*256)
                throw std::runtime_error("Capture payload size mismatch");
            std::vector<Job> jobs;for(uint32_t k=0;k<packet.vertex_count;++k)jobs.push_back({0,k});
            std::vector<std::vector<uint8_t>> inputs={packet_bytes,raw,packet_gpu::bytes(jobs)};
            std::array<uint32_t,4> constants={packet.vertex_count,1,(uint32_t)raw.size(),(uint32_t)(jobs.size()*sizeof(Job))};
            auto result=packet_gpu::dispatch(shader,output/id,inputs,constants,packet.vertex_count,expected.size(),256,false);
            packet_gpu::save(output/id/"cpu-expected.bin",expected);
            size_t diff=0;
            if(result.actual.size()!=expected.size())throw std::runtime_error("GPU output size mismatch");
            for(size_t word=0;word<expected.size()/4;++word) {
                uint32_t a,b;std::memcpy(&a,result.actual.data()+word*4,4);std::memcpy(&b,expected.data()+word*4,4);
                if(a!=b) {
                    if(diff<12)std::fprintf(stderr,"DIFF %s vertex=%zu attr=%zu component=%zu cpu=%08x gpu=%08x\n",
                        id.c_str(),word/64,(word%64)/4,word%4,b,a);
                    ++diff;
                }
            }
            differences+=diff;guards+=result.guard_differences;vertices+=packet.vertex_count;
            errors+=result.debug_errors;masks|=result.failure_mask;vendor=result.vendor;device=result.device;
            debug=debug&&result.debug_layer;software=software||result.software;
            details<<"{\"draw\":\""<<id<<"\",\"vertices\":"<<packet.vertex_count<<",\"bit_differences\":"<<diff
                <<",\"guard_differences\":"<<result.guard_differences<<",\"failure_mask\":"<<result.failure_mask
                <<",\"debug_errors\":"<<result.debug_errors<<"}\n";
        }
        details.close();if(!details)throw std::runtime_error("Could not preserve replay details");
        std::printf("{\"draws\":%zu,\"vertices\":%zu,\"words\":%zu,\"bit_differences\":%zu,\"guard_differences\":%zu,"
            "\"failure_mask\":%u,\"debug_errors\":%u,\"debug_layer\":%s,\"software\":%s,\"vendor\":%u,\"device\":%u,"
            "\"performance_validated\":false}\n",samples.size(),vertices,vertices*64,differences,guards,masks,errors,
            debug?"true":"false",software?"true":"false",vendor,device);
        return differences||guards||masks||errors||software||!debug?1:0;
    } catch(const std::exception& e) {std::fprintf(stderr,"ERROR %s\n",e.what());return 2;}
}
