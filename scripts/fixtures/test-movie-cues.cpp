/* Native sidecar bounds and cue selection against the actual compiled data. */
#include "../../port/ds-ignition/movie_cues.hpp"
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>

static unsigned checks;
static void require(bool condition,const char* name) {
    ++checks;
    if (!condition) throw std::runtime_error(name);
}
static std::vector<uint8_t> load(const char* name) {
    std::ifstream in(name,std::ios::binary|std::ios::ate);
    if (!in) throw std::runtime_error("test input missing");
    auto size=in.tellg();
    std::vector<uint8_t> data(static_cast<size_t>(size));
    in.seekg(0);in.read(reinterpret_cast<char*>(data.data()),size);
    if (!in) throw std::runtime_error("test input truncated");
    return data;
}
static void set32(std::vector<uint8_t>& bytes,size_t at,uint32_t value) {
    for (unsigned i=0;i<4;i++) bytes[at+i]=static_cast<uint8_t>(value>>(i*8));
}
int main(int argc,char** argv) {
    try {
        if (argc!=3) throw std::runtime_error("Pass actual movie-cues.bin and probe-fixture.bin");
        auto data=load(argv[1]), synthetic=load(argv[2]);
        std::vector<ignition::MovieCue> cues;
        require(!ignition::parse_movie_cues(data.data(),data.size(),false,false,cues),"draft must require opt-in");
        require(ignition::parse_movie_cues(data.data(),data.size(),true,false,cues),"actual draft sidecar rejected");
        require(cues.size()==10,"actual translation count");
        for (const auto& cue:cues) {
            ignition::MovieCueState state{true,cue.signature,cue.first+2,cue.first+1};
            require(ignition::select_movie_cue(cues,state)==&cue,"inclusive first frame");
            state.frame_number=cue.end+1;state.previous_frame_number=cue.end;
            require(ignition::select_movie_cue(cues,state)==&cue,"last included frame");
            state.frame_number=cue.end+2;state.previous_frame_number=cue.end+1;
            require(ignition::select_movie_cue(cues,state)!=&cue,"exclusive end frame");
            state={false,cue.signature,cue.first+2,cue.first+1};
            require(!ignition::select_movie_cue(cues,state),"movie exit must clear cue");
            state={true,cue.signature,cue.first+2,cue.first+1};
            for (size_t field=0;field<6;field++) {
                auto wrong=state;wrong.signature[field]^=1;
                require(!ignition::select_movie_cue(cues,wrong),"different movie must not inherit cue");
            }
            state.previous_frame_number=0;
            require(!ignition::select_movie_cue(cues,state),"decoder before first completed frame");
        }
        for (auto pair:std::vector<std::pair<size_t,uint32_t>>{
            {8,1},{12,0},{12,33},{16,32},{20,32},{24,64},{28,4},
            {64,0},{64+24,0xffffffffu},{64+28,0},{64+40,0},{64+44,513},
            {64+48,64},{64+48,0xffffffffu},{64+52,0xffffffffu},{64+56,4},{64+60,1}}) {
            auto bad=data;set32(bad,pair.first,pair.second);
            require(!ignition::parse_movie_cues(bad.data(),bad.size(),true,true,cues),"malformed header/record accepted");
            require(cues.empty(),"failed import retained stale records");
        }
        auto bad=data;bad[32]^=1;
        require(!ignition::parse_movie_cues(bad.data(),bad.size(),true,true,cues),"wrong EBOOT identity accepted");
        bad=data;bad[0]^=1;
        require(!ignition::parse_movie_cues(bad.data(),bad.size(),true,true,cues),"wrong version accepted");
        bad=data;
        for (size_t i=0;i<32;i++) bad[128+i]=bad[64+i];
        require(!ignition::parse_movie_cues(bad.data(),bad.size(),true,true,cues),"overlapping cues silently hide one another");
        require(!ignition::parse_movie_cues(data.data(),data.size()-1,true,true,cues),"truncated last payload accepted");
        require(!ignition::parse_movie_cues(synthetic.data(),synthetic.size(),true,false,cues),"synthetic cue enabled by draft opt-in");
        require(ignition::parse_movie_cues(synthetic.data(),synthetic.size(),false,true,cues),"explicit synthetic fixture rejected");
        require(cues.size()==1,"synthetic fixture count");
        auto cue=cues[0];
        ignition::MovieCueState paused{true,cue.signature,113,112};
        auto selected=ignition::select_movie_cue(cues,paused);
        require(selected!=nullptr,"known frozen frame did not select fixture");
        paused.frame_number=115;
        require(ignition::select_movie_cue(cues,paused)==selected,"next-frame advance replaced the last completed frame");
        paused.frame_number=111;
        require(!ignition::select_movie_cue(cues,paused),"previous frame exceeds decoder frame");
        paused.frame_number=0;
        require(!ignition::select_movie_cue(cues,paused),"impossible frame accepted");
        std::cout << "{\"checks_passed\":" << checks << ",\"actual_translation_cues\":10,\"synthetic_separate\":true}\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "movie cue test failed: " << error.what() << '\n';return 1;
    }
}
