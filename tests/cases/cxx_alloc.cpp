// C++ allocation expressions (RT-1). Placement new allocates nothing.
inline void *operator new(unsigned long, void *where) noexcept { return where; }

struct Sample { int value; };
static unsigned char storage[sizeof(Sample)];

// rtguard: critical
void *sampler(void *arg) {
    Sample *one = new Sample;  // expect: RT-1
    Sample *many = new Sample[4];  // expect: RT-1
    Sample *in_place = new (storage) Sample;
    Sample *global_in_place = ::new (storage) Sample;
    int *parenthesized = new (int);  // expect: RT-1
    in_place->value = global_in_place->value = *parenthesized = 0;
    ::delete parenthesized;  // expect: RT-1
    delete one;  // expect: RT-1
    delete[] many;  // expect: RT-1
    return 0;
}
