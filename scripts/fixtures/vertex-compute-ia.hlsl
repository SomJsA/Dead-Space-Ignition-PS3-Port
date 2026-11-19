// Diagnostic graphics consumer: preserve every uint bit read through VB/IB.
cbuffer Raster : register(b0) { uint reference_count, target_height; };
struct Input {
    uint4 a0:TEXCOORD0;uint4 a1:TEXCOORD1;uint4 a2:TEXCOORD2;uint4 a3:TEXCOORD3;
    uint4 a4:TEXCOORD4;uint4 a5:TEXCOORD5;uint4 a6:TEXCOORD6;uint4 a7:TEXCOORD7;
    uint4 a8:TEXCOORD8;uint4 a9:TEXCOORD9;uint4 a10:TEXCOORD10;uint4 a11:TEXCOORD11;
    uint4 a12:TEXCOORD12;uint4 a13:TEXCOORD13;uint4 a14:TEXCOORD14;uint4 a15:TEXCOORD15;
};
struct Varying {float4 position:SV_Position;nointerpolation uint4 bits:TEXCOORD0;nointerpolation uint attribute:TEXCOORD1;};
Varying VS(Input input,uint instance:SV_InstanceID) {
    uint4 values[16]={input.a0,input.a1,input.a2,input.a3,input.a4,input.a5,input.a6,input.a7,
        input.a8,input.a9,input.a10,input.a11,input.a12,input.a13,input.a14,input.a15};
    Varying result;result.position=float4(0,0,0,1);result.bits=values[instance];result.attribute=instance;return result;
}
[maxvertexcount(1)]
void GS(point Varying input[1],uint primitive:SV_PrimitiveID,inout PointStream<Varying> stream) {
    uint ordinal=primitive%reference_count;
    float x=(float)(ordinal%256)+0.5;
    float y=(float)((ordinal/256)*16+input[0].attribute)+0.5;
    Varying result=input[0];result.position=float4(x/256.0*2.0-1.0,1.0-y/(float)target_height*2.0,0,1);
    stream.Append(result);
}
uint4 PS(Varying input):SV_Target0 {return input.bits;}
