/* Additional source sharing properties, independent old-builder bit oracle. */
static u32 shared_edge_rejections;
static int shared_compare(const rsx_vertex_shared_plan* plan,const u32* refs,u32 count) {
    rsx_vertex_packet old,now;
    CHECK(rsx_vertex_packet_build(&old,&ctx.state,refs,count,0x3f,0,0,staging,sizeof staging,packet_corpus_read,&ctx)==RSX_PACKET_OK);
    const u64 before=ctx.reads;
    CHECK(rsx_vertex_packet_capture_shared_plan(&now,plan,refs,captured,sizeof captured,packet_corpus_read,&ctx)==RSX_PACKET_OK);
    CHECK(ctx.reads-before==plan->span_count && !equal_packet(&old,staging,&now,captured));
    for(u32 k=0;k<count;++k) {
        rsx_vertex_bits a,b;float legacy[16][4];
        CHECK(rsx_vertex_packet_decode_bits(&old,staging,old.raw_bytes,k,&a)==RSX_DECODE_OK);
        CHECK(rsx_vertex_packet_decode_bits(&now,captured,now.raw_bytes,k,&b)==RSX_DECODE_OK);
        rsx_fetch_vertex_masked(&ctx.state,refs[k],0x3f,legacy);
        CHECK(!memcmp(&a,&b,256) && !memcmp(&a,legacy,256));
    }
    for(u32 i=0;i<plan->span_count;++i) {
        const rsx_vertex_shared_span* s=&plan->spans[i];
        const u32 end=(s->raw_offset+s->bytes+35)&~3u;
        for(u32 k=s->raw_offset+s->bytes;k<end;++k)CHECK(captured[k]==0);
    }
    return 0;
}
static int bad_shared(const rsx_vertex_shared_plan* plan,const u32* refs,rsx_vertex_packet_status wanted) {
    memset(captured,0xa5,1024);u8 before[1024];memcpy(before,captured,sizeof before);
    const u64 reads=ctx.reads;rsx_vertex_packet p;
    CHECK(rsx_vertex_packet_capture_shared_plan(&p,plan,refs,captured,sizeof captured,packet_corpus_read,&ctx)==wanted);
    CHECK(!p.magic && ctx.reads==reads && !memcmp(before,captured,sizeof before));++shared_edge_rejections;return 0;
}
static int shared_edge_cases(void) {
    setup();CHECK(!fesetround(FE_TONEAREST));run_state(0);
    const u32 offsets[]={0,56,28,88,3,0};u32 refs[8];for(u32 k=0;k<8;++k)refs[k]=k;
    for(u32 slot=0;slot<6;++slot) {
        rsx_vertex_attrib* a=&ctx.state.vertex_attribs[slot];
        a->enabled=1;a->type=2;a->size=1;a->stride=4;a->frequency=0;a->offset=offsets[slot]|(slot==5?0:0x80000000u);
    }
    rsx_vertex_shared_plan plan;
    const u64 reads=ctx.reads;
    CHECK(rsx_vertex_packet_make_shared_plan(&plan,&ctx.state,refs,8,0x3f,0,0,sizeof captured)==RSX_PACKET_OK && ctx.reads==reads);
    CHECK(plan.separate_span_count==6 && plan.span_count==4 && plan.spans[0].slot_mask==7 && plan.spans[0].bytes==88);
    CHECK(plan.spans[1].slot_mask==8 && plan.spans[2].slot_mask==16 && plan.spans[3].slot_mask==32);
    CHECK(plan.packet.raw_bytes<plan.separate_raw_bytes && !shared_compare(&plan,refs,8));
    /* Child 0 ends inside the union: its next bytes are real source, NOT its
     * old zero padding. Actual decoded vertices still matched the old oracle. */
    CHECK(captured[plan.packet.attribs[0].data_offset+32] || captured[plan.packet.attribs[0].data_offset+33]);
    rsx_vertex_shared_plan exact;
    CHECK(rsx_vertex_packet_make_shared_plan(&exact,&ctx.state,refs,8,0x3f,0,0,plan.packet.raw_bytes)==RSX_PACKET_OK);
    CHECK(!memcmp(&exact,&plan,sizeof plan));
    CHECK(rsx_vertex_packet_make_shared_plan(&exact,&ctx.state,refs,8,0x3f,0,0,plan.packet.raw_bytes-1)==RSX_PACKET_CAPACITY && !exact.magic);
    rsx_vertex_packet old;CHECK(rsx_vertex_packet_build(&old,&ctx.state,refs,8,0x3f,0,0,staging,plan.packet.raw_bytes,packet_corpus_read,&ctx)==RSX_PACKET_CAPACITY);
    for(u32 variant=0;variant<10;++variant) {
        rsx_vertex_shared_plan bad=plan;
        switch(variant) {
        case 0:bad.magic=RSX_VERTEX_PACKET_PLAN_MAGIC;break;
        case 1:bad.spans[0].slot_mask=0;break;
        case 2:bad.spans[1].slot_mask|=1;break;
        case 3:bad.spans[0].bytes++;break;
        case 4:bad.spans[0].offset=UINT64_MAX;break;
        case 5:bad.spans[0].location=2;break;
        case 6:bad.packet.attribs[0].data_offset++;break;
        case 7:bad.packet.attribs[0].format&=~RSX_PACKET_FETCH;break;
        case 8:bad.packet.raw_bytes-=4;break;
        default:bad.spans[1].raw_offset+=4;break;
        }
        CHECK(!bad_shared(&bad,refs,RSX_PACKET_INVALID));
    }
    /* Two inline fields share one union; defaults beyond inline max remain the
     * original builder/CPU values. Source is still consumed synchronously. */
    run_state(1);ctx.state.inline_active=1;ctx.state.inline_vertex_data=ctx.inline_data;
    ctx.state.inline_stride=16;ctx.state.inline_word_count=32;
    ctx.state.inline_attrib_offset[0]=0;ctx.state.inline_attrib_offset[1]=4;
    for(u32 k=0;k<sizeof ctx.inline_data;++k)ctx.inline_data[k]=(u8)(k*17+3);
    CHECK(rsx_vertex_packet_make_shared_plan(&plan,&ctx.state,refs,8,0x3f,0,0,sizeof captured)==RSX_PACKET_OK);
    CHECK(plan.span_count==1 && plan.spans[0].location==2 && plan.spans[0].slot_mask==3 && !shared_compare(&plan,refs,8));
    CHECK(rsx_vertex_packet_make_shared_plan(&plan,&ctx.state,NULL,0,0x3f,0,0,0)==RSX_PACKET_OK && !plan.span_count && !plan.packet.raw_bytes);
    CHECK(rsx_vertex_packet_capture_shared_plan(&old,&plan,NULL,NULL,0,NULL,NULL)==RSX_PACKET_OK);
    return guards();
}
