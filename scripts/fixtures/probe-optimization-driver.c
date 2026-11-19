/* Compile-driver audit input. No Windows headers, side effects or ISA assumptions. */
unsigned optimization_driver_probe(const unsigned* values,unsigned count) {
    unsigned total=0;for(unsigned i=0;i<count;++i)total+=values[i]*3u+7u;return total;
}
