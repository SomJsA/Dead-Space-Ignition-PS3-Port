#include "gpu-packet-runner.h"
#include "vertex-packet-corpus.h"
#include <cfenv>

struct Job {uint32_t draw,ordinal;};
struct Vertex {uint32_t words[64];};
static_assert(sizeof(Job)==8 && sizeof(Vertex)==256,"GPU job/output ABI");
static packet_corpus ctx;
static float baseline[65][16][4];
static uint8_t arena[65536];
struct BatchData {
    std::vector<rsx_vertex_packet> packets;
    std::vector<uint8_t> raw;
    std::vector<Job> jobs;
    std::vector<Vertex> expected;
    uint32_t fallbacks[7]{};
};

static BatchData collect(bool nofreq) {
    BatchData batch;
    if(!packet_corpus_init(&ctx))throw std::runtime_error("Corpus allocation failed");
    const int rounding[]={FE_TONEAREST,FE_DOWNWARD,FE_UPWARD,FE_TOWARDZERO};
    for(uint32_t draw=0;draw<512;++draw) {
        uint32_t mode=(draw/4)%4;
        if(draw%128==127)mode=draw/128;
        if(std::fesetround(rounding[mode]))throw std::runtime_error("fesetround failed");
        packet_corpus_draw(&ctx,draw);
        if(draw%128==127) {
            // Large indices with inline stride zero are valid, unlike arrays.
            ctx.state.inline_active=1;ctx.state.inline_stride=0;ctx.state.inline_word_count=1024;ctx.mask=0xffff;
            for(uint32_t slot=0;slot<16;++slot) {
                ctx.state.vertex_attribs[slot].enabled=1;ctx.state.vertex_attribs[slot].size=slot%4+1;
                ctx.state.vertex_attribs[slot].type=slot%7+1;
            }
            for(uint32_t k=0;k<ctx.count;++k)ctx.indices[k]=UINT32_MAX-k;
        }
        packet_corpus_expected(&ctx,baseline);
        rsx_vertex_packet packet;
        auto status=rsx_vertex_packet_build(&packet,&ctx.state,ctx.indices,ctx.count,ctx.mask,mode,nofreq,
            arena,sizeof arena,packet_corpus_read,&ctx);
        if(status!=RSX_PACKET_OK) {
            if(unsigned(status)>=7 || packet.magic)throw std::runtime_error("Invalid fallback publication");
            ++batch.fallbacks[status];continue;
        }
        if(batch.raw.size()+packet.raw_bytes>UINT32_MAX)throw std::runtime_error("Raw batch too large");
        packet.raw_base=uint32_t(batch.raw.size());
        uint32_t index=uint32_t(batch.packets.size());
        batch.raw.insert(batch.raw.end(),arena,arena+packet.raw_bytes);batch.packets.push_back(packet);
        for(uint32_t k=0;k<ctx.count;++k) {
            Vertex expected{};std::memcpy(expected.words,baseline[k],sizeof expected);
            batch.expected.push_back(expected);batch.jobs.push_back({index,k});
        }
    }
    std::fesetround(FE_TONEAREST);
    if(batch.jobs.size()<10000 || batch.packets.size()<400)throw std::runtime_error("Packet coverage too small");
    if(batch.jobs.size()%64==0) {batch.jobs.push_back(batch.jobs.front());batch.expected.push_back(batch.expected.front());}
    // Prove GPU work consumes snapshots, not the later live VM or descriptors.
    std::memset(ctx.memory,0x6d,PACKET_BANK_BYTES*2+64);std::memset(ctx.inline_data,0xd3,sizeof ctx.inline_data);
    std::memset(&ctx.state,0,sizeof ctx.state);std::memset(ctx.indices,0,sizeof ctx.indices);vm_base=nullptr;
    return batch;
}

static size_t compare_words(const std::vector<uint8_t>& actual,const std::vector<Vertex>& expected,const char* label) {
    if(actual.size()!=expected.size()*sizeof(Vertex))throw std::runtime_error("GPU output size differs");
    size_t differences=0;const uint8_t* wanted=reinterpret_cast<const uint8_t*>(expected.data());
    for(size_t word=0;word<actual.size()/4;++word) {
        uint32_t a=0,b=0;std::memcpy(&a,actual.data()+word*4,4);std::memcpy(&b,wanted+word*4,4);
        if(a!=b) {
            if(differences<16)std::fprintf(stderr,"DIFF %s job=%zu attr=%zu component=%zu expected=%08x actual=%08x\n",
                label,word/64,(word%64)/4,word%4,b,a);
            ++differences;
        }
    }
    return differences;
}

static int run(const std::filesystem::path& shader,const std::filesystem::path& output,bool nofreq,bool warp) {
    if(!std::filesystem::create_directory(output))throw std::runtime_error("Existing packet test evidence is preserved");
    BatchData batch=collect(nofreq);
    size_t total_differences=0,guards=0;unsigned debug_errors=0;
    uint32_t vendor=0,device=0;bool debug=true;
    for(unsigned scenario=0;scenario<4;++scenario) {
        auto packets=batch.packets;auto jobs=batch.jobs;auto expected=batch.expected;
        uint32_t expected_mask=0;
        const char* label=scenario==0?"valid":scenario==1?"bad-magic":scenario==2?"bad-span":"bad-job";
        if(scenario==1) {packets[0].magic=0;expected_mask=4;}
        if(scenario==2) {
            packets[0].mask|=1;auto& a=packets[0].attribs[0];std::memset(&a,0,sizeof a);
            a.format=RSX_PACKET_FETCH|(4u<<8)|2u;a.stride=1;expected_mask=128;
        }
        if(scenario==1 || scenario==2)
            for(size_t i=0;i<jobs.size();++i)if(jobs[i].draw==0)std::memset(&expected[i],0xa5,sizeof expected[i]);
        if(scenario==3) {
            jobs.push_back({UINT32_MAX,0});Vertex poison;std::memset(&poison,0xa5,sizeof poison);expected.push_back(poison);expected_mask=2;
        }
        std::vector<std::vector<uint8_t>> inputs={packet_gpu::bytes(packets),batch.raw,packet_gpu::bytes(jobs)};
        std::array<uint32_t,4> constants={uint32_t(jobs.size()),uint32_t(packets.size()),uint32_t(batch.raw.size()),uint32_t(jobs.size()*8)};
        packet_gpu::save(output/(std::string(label)+"-cpu-expected.bin"),expected);
        auto result=packet_gpu::dispatch(shader,output/label,inputs,constants,uint32_t(jobs.size()),expected.size()*256,256,warp);
        size_t differences=compare_words(result.actual,expected,label);
        total_differences+=differences;guards+=result.guard_differences;debug_errors+=result.debug_errors;
        vendor=result.vendor;device=result.device;debug=debug&&result.debug_layer;
        std::printf("SCENARIO %s words=%zu differences=%zu error_mask=%u expected_error_mask=%u guards=%zu debug_errors=%u\n",
            label,expected.size()*64,differences,result.failure_mask,expected_mask,result.guard_differences,result.debug_errors);
        if(result.failure_mask!=expected_mask || result.software!=warp)throw std::runtime_error("GPU packet rejection or adapter mode differed");
    }
    std::printf("{\"kind\":\"GPU draw packet differential oracle\",\"draws\":512,\"packets\":%zu,\"vertices\":%zu,\"components\":%zu,\"raw_bytes\":%zu,\"nofreq\":%s,\"software\":%s,\"vendor_id\":%u,\"device_id\":%u,\"bit_differences\":%zu,\"guard_differences\":%zu,\"debug_errors\":%u,\"debug_layer\":%s,\"negative_scenarios\":3,\"partial_thread_group\":true,\"owned_snapshot_mutation_test\":true,\"fallback_address_wrap\":%u,\"fallback_inline_tail\":%u,\"gameplay_performance_validated\":false}\n",
        batch.packets.size(),batch.jobs.size(),batch.jobs.size()*64,batch.raw.size(),nofreq?"true":"false",warp?"true":"false",vendor,device,
        total_differences,guards,debug_errors,debug?"true":"false",batch.fallbacks[RSX_PACKET_ADDRESS_WRAP],batch.fallbacks[RSX_PACKET_INLINE_TAIL]);
    std::free(ctx.memory);return total_differences || guards || debug_errors ? 1:0;
}

int main(int argc,char** argv) {
    if(argc<3){std::fprintf(stderr,"usage: gpu-packet-oracle shader output [--nofreq] [--warp]\n");return 2;}
    bool nofreq=false,warp=false;
    for(int i=3;i<argc;++i) {
        if(!std::strcmp(argv[i],"--nofreq"))nofreq=true;
        else if(!std::strcmp(argv[i],"--warp"))warp=true;
        else {std::fprintf(stderr,"Unknown argument\n");return 2;}
    }
    if(_putenv_s("VP_NOFREQ",nofreq?"1":"") || _putenv_s("VTX_TYPEDBG",""))return 2;
    try{return run(std::filesystem::path(argv[1]),std::filesystem::path(argv[2]),nofreq,warp);}
    catch(const std::exception& error){std::fprintf(stderr,"FAIL %s\n",error.what());return 1;}
}
