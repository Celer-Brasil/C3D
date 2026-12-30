// Large spatial scenes have many small nodes and a large union of script
// fields. Keep stable V references while allocating only touched properties.
// Index zero is the nil sentinel. No allocation from the Bullet heap.
void fail(int);
// Small trees with many distinct script fields contain proportionally more
// scripted nodes than the large, mostly static spatial scenes.
constexpr unsigned fieldCapacity = MAX_NODES * (MAX_NODES > 192 ? (COMPACT_RUNTIME ? 9 : 10) : 32);
static_assert(fieldCapacity < 65536);
V fieldValues[fieldCapacity + 1];
uint16_t fieldHigh, fieldFree;
// Most nodes use fewer than ten properties. For large compact scenes,
// index small chains instead of reserving every possible script key per
// node. The values never move, even when another key hashes to this bucket.
#if COMPACT_RUNTIME
constexpr bool bucketFields = MAX_NODES > 192 && PROP_COUNT > 48;
#else
constexpr bool bucketFields = false;
#endif
constexpr unsigned fieldBuckets = bucketFields ? 16 : PROP_COUNT;
static_assert(!bucketFields || PROP_COUNT <= 256);
uint16_t fieldNext[bucketFields ? fieldCapacity + 1 : 1];
uint8_t fieldKey[bucketFields ? fieldCapacity + 1 : 1];
struct Fields {
    uint16_t index[fieldBuckets];
    uint16_t lookup(int key) const {
        if constexpr (!bucketFields) return index[key];
        auto ref = index[key & 15];
        while (ref && fieldKey[ref] != key) ref = fieldNext[ref];
        return ref;
    }
    const V &operator[](int key) const { return fieldValues[lookup(key)]; }
    V &operator[](int key) {
        auto ref = lookup(key);
        if (!ref) {
            if (fieldFree) {
                ref = fieldFree;
                fieldFree = fieldValues[ref].i;
                fieldValues[ref] = {};
            } else if (fieldHigh < fieldCapacity) {
                ref = ++fieldHigh;
            } else {
                fail(101);
                return fieldValues[0];
            }
            if constexpr (bucketFields) {
                fieldNext[ref] = index[key & 15];
                fieldKey[ref] = key;
                index[key & 15] = ref;
            } else index[key] = ref;
        }
        return fieldValues[ref];
    }
    void release() {
        for (auto &head : index) {
            auto ref = head;
            head = 0;
            while (ref) {
                fieldValues[ref].t = 0; // A free slot is never a GC root.
                fieldValues[ref].i = fieldFree;
                fieldFree = ref;
                if constexpr (bucketFields) ref = fieldNext[ref];
                else break;
            }
        }
    }
};
