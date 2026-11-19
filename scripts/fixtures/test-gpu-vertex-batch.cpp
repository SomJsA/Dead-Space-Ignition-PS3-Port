// Immutable packet batching oracle; renderer activation and live synchronization are separate work.
#include "gpu-packet-runner.h"
#include "vertex-packet-corpus.h"
#include "rsx_vertex_batch.h"
#include <algorithm>
#include <cfenv>
#include <unordered_map>
namespace fs=std::filesystem;
struct Vertex {uint32_t words[64];};
static bool use_shared;
static uint64_t shared_raw_saved,shared_calls_saved;
struct Data {
    std::vector<rsx_vertex_packet> packets;
    std::vector<uint8_t> raw;
    std::vector<rsx_vertex_job> jobs;
    std::vector<uint32_t> indices;
    std::vector<rsx_vertex_batch_draw> draws;
    std::vector<rsx_vertex_batch_draw> draw_plan;
    std::vector<uint32_t> expected_source_packets;
    std::vector<Vertex> expected_jobs,expected_stream;
    uint32_t source_draws=0,continued_runs=0,fallbacks[7]{};
};
struct Builder {
    std::vector<rsx_vertex_packet> packets{1024};
    std::vector<uint8_t> raw=std::vector<uint8_t>(16*1024*1024);
    std::vector<rsx_vertex_job> jobs{65536};
    std::vector<uint32_t> indices=std::vector<uint32_t>(65536);
    std::vector<rsx_vertex_batch_draw> draws{1024};
    std::vector<rsx_vertex_batch_entry> scratch{8192};
    rsx_vertex_batch batch{};
    std::vector<Vertex> expected_jobs,expected_stream;
    std::vector<rsx_vertex_batch_draw> draw_plan;
    std::vector<uint32_t> expected_source_packets;
    Builder() {
        batch.packets=packets.data();batch.packet_capacity=(u32)packets.size();
        batch.raw=raw.data();batch.raw_capacity=(u32)raw.size();
        batch.jobs=jobs.data();batch.job_capacity=(u32)jobs.size();
        batch.indices=indices.data();batch.index_capacity=(u32)indices.size();
        batch.draws=draws.data();batch.draw_capacity=(u32)draws.size();
    }
    void append(const rsx_vertex_packet& p,const std::vector<uint8_t>& bytes,const std::vector<Vertex>& baseline,
        rsx_vertex_batch_run* run=nullptr,const std::vector<uint32_t>* owners=nullptr,
        const rsx_vertex_shared_plan* shared=nullptr,const uint32_t* refs=nullptr,packet_corpus* ctx=nullptr) {
        if(baseline.size()!=p.vertex_count)throw std::runtime_error("Reference count mismatch");
        const uint32_t first=batch.job_count,packet_index=batch.packet_count;
        rsx_vertex_batch_run local{};rsx_vertex_batch_status status;
        if(shared) {
            if(!run && rsx_vertex_batch_run_begin(&batch,&local,scratch.data(),(u32)scratch.size())!=RSX_BATCH_OK)
                throw std::runtime_error("Shared begin failed");
            rsx_vertex_packet_status ps;
            status=rsx_vertex_batch_run_append_shared(&batch,run?run:&local,shared,refs,packet_corpus_read,ctx,&ps);
            if(ps!=RSX_PACKET_OK)throw std::runtime_error("Shared capture failed");
            if(!run)rsx_vertex_batch_run_end(&local);
            shared_raw_saved+=p.raw_bytes-shared->packet.raw_bytes;
            shared_calls_saved+=shared->separate_span_count-shared->span_count;
        } else status=run?rsx_vertex_batch_run_append(&batch,run,&p,bytes.data(),(u32)bytes.size()):
            rsx_vertex_batch_append(&batch,&p,bytes.data(),(u32)bytes.size(),scratch.data(),(u32)scratch.size());
        if(status!=RSX_BATCH_OK)throw std::runtime_error(std::string("Batch append rejected: ")+rsx_vertex_batch_status_name(status));
        for(uint32_t slot=first;slot<batch.job_count;++slot) {
            if(jobs[slot].ordinal>=baseline.size())throw std::runtime_error("Invalid representative ordinal");
            expected_jobs.push_back(baseline[jobs[slot].ordinal]);
        }
        expected_stream.insert(expected_stream.end(),baseline.begin(),baseline.end());
        if(owners) {
            if(owners->size()!=baseline.size())throw std::runtime_error("Reference owner count mismatch");
            expected_source_packets.insert(expected_source_packets.end(),owners->begin(),owners->end());
        } else expected_source_packets.insert(expected_source_packets.end(),baseline.size(),packet_index);
        if(!run)draw_plan.push_back(batch.draws[packet_index]);
    }
    Data finish() {
        Data out;
        out.packets.assign(packets.begin(),packets.begin()+batch.packet_count);
        out.raw.assign(raw.begin(),raw.begin()+batch.raw_count);
        out.jobs.assign(jobs.begin(),jobs.begin()+batch.job_count);
        out.indices.assign(indices.begin(),indices.begin()+batch.index_count);
        out.draws.assign(draws.begin(),draws.begin()+batch.packet_count);
        out.expected_jobs=std::move(expected_jobs);out.expected_stream=std::move(expected_stream);
        out.draw_plan=std::move(draw_plan);out.expected_source_packets=std::move(expected_source_packets);
        return out;
    }
};
static std::vector<uint8_t> load(const fs::path& path,size_t limit) {
    const auto size=fs::file_size(path);if(!size || size>limit)throw std::runtime_error("Capture bounds exceeded");
    std::vector<uint8_t> out((size_t)size);std::ifstream file(path,std::ios::binary);
    file.read(reinterpret_cast<char*>(out.data()),(std::streamsize)out.size());
    if(!file)throw std::runtime_error("Incomplete capture file");return out;
}
static Data collect_real(const fs::path& root) {
    Builder builder;uint32_t count=0;
    for(const char* name:{"hc-capture","tr-capture","so-capture"}) {
        const fs::path directory=root/name;std::vector<fs::path> files;
        for(const auto& item:fs::directory_iterator(directory))
            if(item.is_regular_file() && item.path().extension()==".complete")files.push_back(item.path());
        std::sort(files.begin(),files.end());
        if(files.empty() || files.size()>16)throw std::runtime_error("Expected completed real captures");
        for(const auto& file:files) {
            const auto id=file.stem().string();
            auto header=load(directory/(id+".packet.bin"),800);rsx_vertex_packet p;
            if(header.size()!=sizeof p)throw std::runtime_error("Packet ABI mismatch");std::memcpy(&p,header.data(),sizeof p);
            auto raw=load(directory/(id+".raw.bin"),4*1024*1024);
            auto reference=load(directory/(id+".cpu-expected.bin"),2048*256);
            if(reference.size()!=(size_t)p.vertex_count*256)throw std::runtime_error("Real reference size mismatch");
            std::vector<Vertex> baseline(reference.size()/256);std::memcpy(baseline.data(),reference.data(),reference.size());
            builder.append(p,raw,baseline);++count;
            std::fill(raw.begin(),raw.end(),0x5c);std::memset(&p,0,sizeof p);
        }
    }
    Data out=builder.finish();out.source_draws=count;return out;
}
static Data collect_synthetic(bool nofreq) {
    Builder builder;packet_corpus ctx{};if(!packet_corpus_init(&ctx))throw std::runtime_error("VM allocation failed");
    uint32_t fallbacks[7]{};float reference[65][16][4];uint8_t arena[65536];
    const int rounds[]={FE_TONEAREST,FE_DOWNWARD,FE_UPWARD,FE_TOWARDZERO};
    for(uint32_t draw=0;draw<512;++draw) {
        uint32_t mode=(draw/4)%4;if(draw%128==127)mode=draw/128;
        if(std::fesetround(rounds[mode]))throw std::runtime_error("fesetround failed");packet_corpus_draw(&ctx,draw);
        if(draw%128==127) {
            ctx.state.inline_active=1;ctx.state.inline_stride=0;ctx.state.inline_word_count=1024;ctx.mask=0xffff;
            for(uint32_t slot=0;slot<16;++slot) {
                ctx.state.vertex_attribs[slot].enabled=1;ctx.state.vertex_attribs[slot].size=slot%4+1;
                ctx.state.vertex_attribs[slot].type=slot%7+1;
            }
            for(uint32_t k=0;k<ctx.count;++k)ctx.indices[k]=UINT32_MAX-k;
        }
        packet_corpus_expected(&ctx,reference);rsx_vertex_packet p;
        auto status=rsx_vertex_packet_build(&p,&ctx.state,ctx.indices,ctx.count,ctx.mask,mode,nofreq,
            arena,sizeof arena,packet_corpus_read,&ctx);
        if(status!=RSX_PACKET_OK){if(unsigned(status)>=7)throw std::runtime_error("Invalid packet status");++fallbacks[status];continue;}
        std::vector<Vertex> baseline(ctx.count);std::memcpy(baseline.data(),reference,ctx.count*256);
        rsx_vertex_shared_plan shared{};
        if(use_shared && rsx_vertex_packet_make_shared_plan(&shared,&ctx.state,ctx.indices,ctx.count,ctx.mask,mode,nofreq,sizeof arena)!=RSX_PACKET_OK)
            throw std::runtime_error("Shared synthetic plan failed");
        builder.append(p,std::vector<uint8_t>(arena,arena+p.raw_bytes),baseline,nullptr,nullptr,use_shared?&shared:nullptr,ctx.indices,&ctx);
        std::memset(arena,0x7c,sizeof arena);std::memset(&p,0,sizeof p);
    }
    std::fesetround(FE_TONEAREST);std::memset(ctx.memory,0x6d,PACKET_BANK_BYTES*2+64);
    std::memset(&ctx.state,0,sizeof ctx.state);std::memset(ctx.indices,0xff,sizeof ctx.indices);
    std::free(ctx.memory);vm_base=nullptr;
    Data out=builder.finish();out.source_draws=512;std::memcpy(out.fallbacks,fallbacks,sizeof fallbacks);return out;
}
static Data collect_runs() {
    Builder builder;packet_corpus ctx{};if(!packet_corpus_init(&ctx))throw std::runtime_error("Run VM allocation failed");
    const int rounds[]={FE_TONEAREST,FE_DOWNWARD,FE_UPWARD,FE_TOWARDZERO};
    struct Cached {Vertex value;uint32_t owner;};
    for(uint32_t group=0;group<4;++group) {
        if(std::fesetround(rounds[group]))throw std::runtime_error("Run rounding failed");
        std::memset(&ctx.state,0,sizeof ctx.state);ctx.direct=0;ctx.force_failure=0;vm_base=ctx.memory;
        for(uint32_t page=0;page<PACKET_BANK_BYTES/PACKET_PAGE_BYTES;++page)ctx.pages[0][page]=page;
        for(uint32_t slot=0;slot<16;++slot)ctx.state.vertex_data4f[slot][3]=1.0f;
        auto& a=ctx.state.vertex_attribs[0];a.enabled=1;a.type=2;a.size=1;a.stride=4;a.offset=0x80000000u;
        auto& b=ctx.state.vertex_attribs[1];b.enabled=1;b.type=1;b.size=4;b.stride=8;b.offset=0x80002000u;b.frequency=3;
        ctx.state.frequency_divider_op=(group&1)?2:0;ctx.state.begin_epoch=100+group;
        rsx_vertex_batch_run run{};
        if(rsx_vertex_batch_run_begin(&builder.batch,&run,builder.scratch.data(),(u32)builder.scratch.size())!=RSX_BATCH_OK)
            throw std::runtime_error("Begin continued run failed");
        std::unordered_map<uint32_t,Cached> cache;
        for(uint32_t chunk=0;chunk<3;++chunk) {
            for(uint32_t k=0;k<257;++k) {
                const uint32_t bits=0x3f000000u+k*64+chunk+group*512;
                ctx.memory[k*4]=(uint8_t)(bits>>24);ctx.memory[k*4+1]=(uint8_t)(bits>>16);
                ctx.memory[k*4+2]=(uint8_t)(bits>>8);ctx.memory[k*4+3]=(uint8_t)bits;
                for(uint32_t c=0;c<4;++c) {
                    const uint16_t packed=(uint16_t)(k*173+c*941+chunk*11+group*31);
                    ctx.memory[8192+k*8+c*2]=(uint8_t)(packed>>8);ctx.memory[8192+k*8+c*2+1]=(uint8_t)packed;
                }
            }
            uint32_t refs[256];std::vector<Vertex> baseline;std::vector<uint32_t> owners;
            for(uint32_t k=0;k<256;++k) {
                const uint32_t key=refs[k]=chunk*64+k%128;auto found=cache.find(key);
                if(found==cache.end()) {
                    float value[16][4];rsx_fetch_vertex_masked(&ctx.state,key,3,value);Cached cached{};
                    std::memcpy(&cached.value,value,256);cached.owner=builder.batch.packet_count;
                    found=cache.emplace(key,cached).first;
                }
                baseline.push_back(found->second.value);owners.push_back(found->second.owner);
            }
            std::vector<uint8_t> raw(65536);rsx_vertex_packet p;
            auto status=rsx_vertex_packet_build(&p,&ctx.state,refs,256,3,group,0,raw.data(),(u32)raw.size(),packet_corpus_read,&ctx);
            if(status!=RSX_PACKET_OK)throw std::runtime_error("Run source snapshot failed");raw.resize(p.raw_bytes);
            rsx_vertex_shared_plan shared{};
            if(use_shared && rsx_vertex_packet_make_shared_plan(&shared,&ctx.state,refs,256,3,group,0,65536)!=RSX_PACKET_OK)
                throw std::runtime_error("Shared continuation plan failed");
            builder.append(p,raw,baseline,&run,&owners,use_shared?&shared:nullptr,refs,&ctx);std::fill(raw.begin(),raw.end(),0x9a);std::memset(&p,0,sizeof p);
        }
        if(run.packet_count!=3 || run.index_count!=768 || run.job_count!=256 || run.index_count/3!=256)
            throw std::runtime_error("Continued run topology differs");
        builder.draw_plan.push_back({run.first_index,run.index_count,run.first_job,run.job_count});
        rsx_vertex_batch_run_end(&run);
    }
    std::fesetround(FE_TONEAREST);std::memset(ctx.memory,0x7d,PACKET_BANK_BYTES*2+64);
    std::free(ctx.memory);vm_base=nullptr;Data out=builder.finish();out.source_draws=12;out.continued_runs=4;return out;
}
static size_t compare(const std::vector<uint8_t>& actual,const std::vector<Vertex>& expected,const char* label) {
    if(actual.size()!=expected.size()*256)throw std::runtime_error("GPU comparison length mismatch");
    const auto* wanted=reinterpret_cast<const uint8_t*>(expected.data());size_t differences=0;
    for(size_t word=0;word<actual.size()/4;++word) {
        uint32_t a,b;std::memcpy(&a,actual.data()+word*4,4);std::memcpy(&b,wanted+word*4,4);
        if(a!=b) {if(differences<12)std::fprintf(stderr,"DIFF %s vertex=%zu attr=%zu component=%zu cpu=%08x gpu=%08x\n",
            label,word/64,(word%64)/4,word%4,b,a);++differences;}
    }
    return differences;
}
static bool expand(const std::vector<uint8_t>& vertices,const std::vector<uint32_t>& indices,std::vector<uint8_t>& out) {
    if(vertices.size()%256)return false;
    for(uint32_t index:indices)if(index>=vertices.size()/256)return false;
    out.resize(indices.size()*256);
    for(size_t k=0;k<indices.size();++k)std::memcpy(out.data()+k*256,vertices.data()+(size_t)indices[k]*256,256);
    return true;
}
static int run(const fs::path& shader,const fs::path& output,bool real,const fs::path& root,bool nofreq,bool continued) {
    if(!fs::create_directory(output))throw std::runtime_error("Existing batch GPU evidence is preserved");
    Data data=real?collect_real(root):continued?collect_runs():collect_synthetic(nofreq);
    if(data.jobs.empty() || data.jobs.size()>=data.indices.size())throw std::runtime_error("Insufficient deduplication coverage");
    packet_gpu::save(output/"draw-ranges.bin",data.draws);packet_gpu::save(output/"remapped-indices.bin",data.indices);
    packet_gpu::save(output/"original-cpu-stream.bin",data.expected_stream);
    packet_gpu::save(output/"draw-plan.bin",data.draw_plan);
    packet_gpu::save(output/"expected-source-packets.bin",data.expected_source_packets);
    size_t job_differences=0,stream_differences=0,guards=0;unsigned debug_errors=0;
    uint32_t vendor=0,device=0;bool debug=true;
    for(unsigned scenario=0;scenario<5;++scenario) {
        auto packets=data.packets;auto jobs=data.jobs;auto expected_jobs=data.expected_jobs;auto expected_stream=data.expected_stream;
        const char* label=scenario==0?"valid":scenario==1?"bad-magic":scenario==2?"bad-span":scenario==3?"bad-job":"short-job-buffer";
        uint32_t wanted_mask=0;
        if(scenario==1){packets[0].magic=0;wanted_mask=4;}
        if(scenario==2) {
            auto& a=packets[0].attribs[0];std::memset(&a,0,sizeof a);packets[0].mask|=1;
            a.format=RSX_PACKET_FETCH|(4u<<8)|2u;a.stride=1;wanted_mask=128;
        }
        if(scenario==1 || scenario==2) {
            for(size_t i=0;i<jobs.size();++i)if(jobs[i].draw==0)std::memset(&expected_jobs[i],0xa5,256);
            for(size_t k=0;k<expected_stream.size();++k)if(data.expected_source_packets[k]==0)std::memset(&expected_stream[k],0xa5,256);
        }
        if(scenario==3) {jobs.push_back({UINT32_MAX,0});Vertex poison;std::memset(&poison,0xa5,256);expected_jobs.push_back(poison);wanted_mask=2;}
        if(scenario==4) {
            std::memset(expected_jobs.data(),0xa5,expected_jobs.size()*256);
            std::memset(expected_stream.data(),0xa5,expected_stream.size()*256);wanted_mask=1;
        }
        std::array<uint32_t,4> constants={(uint32_t)jobs.size(),(uint32_t)packets.size(),(uint32_t)data.raw.size(),(uint32_t)(jobs.size()*8)};
        if(scenario==4)--constants[3];
        std::vector<std::vector<uint8_t>> inputs={packet_gpu::bytes(packets),data.raw,packet_gpu::bytes(jobs)};
        auto result=packet_gpu::dispatch(shader,output/label,inputs,constants,(uint32_t)jobs.size(),jobs.size()*256,256,false);
        packet_gpu::save(output/label/"expected-jobs.bin",expected_jobs);
        packet_gpu::save(output/label/"expected-stream.bin",expected_stream);
        std::vector<uint8_t> expanded;
        if(!expand(result.actual,data.indices,expanded))throw std::runtime_error("Published remap exceeds GPU vertex range");
        packet_gpu::save(output/label/"reconstructed-stream.bin",expanded);
        const auto job_diff=compare(result.actual,expected_jobs,label),stream_diff=compare(expanded,expected_stream,label);
        job_differences+=job_diff;stream_differences+=stream_diff;guards+=result.guard_differences;
        debug_errors+=result.debug_errors;debug=debug&&result.debug_layer;vendor=result.vendor;device=result.device;
        if(result.failure_mask!=wanted_mask || result.software)throw std::runtime_error("GPU rejection mask or adapter mismatch");
        std::printf("SCENARIO %s jobs=%zu stream=%zu job_differences=%zu stream_differences=%zu mask=%u guards=%zu errors=%u\n",
            label,jobs.size(),data.indices.size(),job_diff,stream_diff,result.failure_mask,result.guard_differences,result.debug_errors);
        // A bad host remap must fail before attempting a CPU out-of-bounds read.
        auto invalid=data.indices;invalid.back()=(uint32_t)jobs.size();
        std::vector<uint8_t> untouched(17,0x5c);auto saved=untouched;
        if(expand(result.actual,invalid,untouched) || untouched!=saved)throw std::runtime_error("Invalid remap was consumed");
    }
    std::printf("{\"shared_layout\":%s,\"shared_raw_bytes_saved\":%llu,\"shared_callbacks_saved\":%llu,",use_shared?"true":"false",(unsigned long long)shared_raw_saved,(unsigned long long)shared_calls_saved);
    std::printf("\"source_draws\":%u,\"packets\":%zu,\"index_references\":%zu,\"unique_jobs\":%zu,\"raw_bytes\":%zu,"
        "\"valid_stream_words\":%zu,\"job_bit_differences\":%zu,\"stream_bit_differences\":%zu,\"guard_differences\":%zu,"
        "\"debug_errors\":%u,\"debug_layer\":%s,\"software\":false,\"vendor\":%u,\"device\":%u,\"real_capture\":%s,"
        "\"nofreq\":%s,\"negative_scenarios\":4,\"invalid_remap_rejected\":true,\"owned_source_mutation_test\":true,"
        "\"continuation_runs\":%u,\"indexed_draw_plan_count\":%zu,\"valid_dispatches\":1,\"performance_validated\":false}\n",data.source_draws,data.packets.size(),data.indices.size(),data.jobs.size(),data.raw.size(),
        data.indices.size()*64,job_differences,stream_differences,guards,debug_errors,debug?"true":"false",vendor,device,
        real?"true":"false",nofreq?"true":"false",data.continued_runs,data.draw_plan.size());
    return job_differences||stream_differences||guards||debug_errors||!debug?1:0;
}
int main(int argc,char**argv) {
    if(argc<3)return 2;bool real=false,nofreq=false,continued=false;fs::path root;
    for(int i=3;i<argc;++i) {
        if(!std::strcmp(argv[i],"--capture-root") && i+1<argc){real=true;root=argv[++i];}
        else if(!std::strcmp(argv[i],"--nofreq"))nofreq=true;
        else if(!std::strcmp(argv[i],"--runs"))continued=true;
        else if(!std::strcmp(argv[i],"--shared"))use_shared=true;
        else {std::fprintf(stderr,"Unknown batch oracle option\n");return 2;}
    }
    if((real && nofreq) || (continued && (real || nofreq)) || (real && use_shared))return 2;
    if(_putenv_s("VP_NOFREQ",nofreq?"1":"") || _putenv_s("VTX_TYPEDBG",""))return 2;
    try{return run(argv[1],argv[2],real,root,nofreq,continued);}
    catch(const std::exception& e){std::fprintf(stderr,"FAIL %s\n",e.what());return 1;}
}
