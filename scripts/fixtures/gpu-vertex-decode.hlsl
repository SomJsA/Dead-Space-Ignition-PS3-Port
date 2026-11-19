// Standalone format-equivalence prototype. Not wired into the game backend.
// Input record: 16 raw source bytes, 16 default-component bits, uint4 metadata
// (RSX type, component count, enabled, rounding: nearest/down/up/toward-zero).
#ifndef RSX_GPU_FORMAT_FUNCTIONS_ONLY
ByteAddressBuffer source : register(t0);
RWByteAddressBuffer decoded : register(u0);
cbuffer Counts : register(b0) { uint case_count; };
#endif

uint byte_at(uint4 raw, uint offset) { return (raw[offset >> 2] >> ((offset & 3) * 8)) & 255; }
uint be16(uint4 raw, uint offset) { return (byte_at(raw, offset) << 8) | byte_at(raw, offset + 1); }
uint be32(uint4 raw, uint offset) {
    return (byte_at(raw, offset) << 24) | (byte_at(raw, offset + 1) << 16) |
           (byte_at(raw, offset + 2) << 8) | byte_at(raw, offset + 3);
}

// Preserve the CPU reference's signed-zero treatment of half subnormals and
// all infinity/NaN payload bits. Native f16tof32 has different subnormal rules.
uint half_bits(uint h) {
    uint sign = (h & 0x8000) << 16;
    uint exponent = (h >> 10) & 31;
    uint mantissa = h & 1023;
    if (!exponent) return sign;
    if (exponent == 31) return sign | 0x7f800000 | (mantissa << 13);
    return sign | ((exponent + 112) << 23) | (mantissa << 13);
}

// Correctly rounded small-integer division, using only integer operations.
// The RSX S1/UB/CMP fractions fit |numerator| <= 32768 and denominator <=32767.
// Avoid reciprocal-multiply approximations and GPU float rounding/FTZ policy.
uint rational_bits(int value, uint denominator, uint rounding) {
    if (!value) return 0;
    uint sign = value < 0 ? 0x80000000 : 0;
    uint numerator = (uint)(value < 0 ? -value : value);
    int exponent = (int)firstbithigh(numerator) - (int)firstbithigh(denominator);
    if (exponent >= 0) {
        if (numerator < (denominator << exponent)) --exponent;
    } else if ((numerator << -exponent) < denominator) --exponent;
    // Normalized numerator/denominator lies in [1,2), with exponent <=0.
    uint remainder = (numerator << -exponent) - denominator;
    uint significand = 0x800000;
    [loop] for (int bit = 22; bit >= 0; --bit) {
        remainder <<= 1;
        if (remainder >= denominator) { remainder -= denominator; significand |= 1u << bit; }
    }
    bool increment = false;
    if (rounding == 0) increment = (remainder * 2 > denominator) ||
        (remainder * 2 == denominator && (significand & 1));
    else if (rounding == 1) increment = sign != 0 && remainder != 0;
    else if (rounding == 2) increment = sign == 0 && remainder != 0;
    if (increment) {
        ++significand;
        if (significand == 0x1000000) { significand >>= 1; ++exponent; }
    }
    return sign | ((uint)(exponent + 127) << 23) | (significand & 0x7fffff);
}

uint4 rsx_decode_attribute(uint4 raw, uint4 defaults, uint4 meta) {
    uint4 result = defaults;
    uint count = meta.y == 0 ? 4 : min(meta.y, 4);
    if (meta.z != 0) {
        if (meta.x == 6) {
            uint word = be32(raw, 0);
            int x = (int)(word << 21) >> 21;
            int y = (int)(word << 10) >> 21;
            int z = (int)word >> 22;
            result = uint4(rational_bits(x, 1023, meta.w), rational_bits(y, 1023, meta.w),
                           rational_bits(z, 511, meta.w), 0x3f800000);
        } else {
            [unroll] for (uint k = 0; k < 4; ++k) if (k < count) {
                if (meta.x == 1) result[k] = rational_bits((int)(be16(raw, k * 2) << 16) >> 16, 32767, meta.w);
                else if (meta.x == 3) result[k] = half_bits(be16(raw, k * 2));
                else if (meta.x == 4) result[k] = rational_bits((int)byte_at(raw, k), 255, meta.w);
                else if (meta.x == 5) result[k] = asuint((float)((int)(be16(raw, k * 2) << 16) >> 16));
                else if (meta.x == 7) result[k] = asuint((float)byte_at(raw, k));
                else result[k] = be32(raw, k * 4);
            }
        }
    }
    return result;
}

#ifndef RSX_GPU_FORMAT_FUNCTIONS_ONLY
[numthreads(64, 1, 1)]
void main(uint3 tid : SV_DispatchThreadID) {
    uint index = tid.x;
    if (index >= case_count) return;
    uint base = index * 48;
    decoded.Store4(index * 16, rsx_decode_attribute(source.Load4(base), source.Load4(base + 16), source.Load4(base + 32)));
}
#endif
