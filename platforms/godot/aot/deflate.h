// Raw RFC 1951 streams from the APP1 exporter. One boot thread decodes into
// the final buffers. Keep the tables off the firmware stack and share them
// across the rasterizer, collision geometry and UI.
namespace inflate {
struct Bits {
    const uint8_t *p, *end;
    unsigned bits, left;
    bool failed;

    unsigned read(unsigned n) {
        while (left < n) {
            if (p == end) {
                failed = true;
                return 0;
            }
            bits |= unsigned(*p++) << left;
            left += 8;
        }
        unsigned value = bits & ((1u << n) - 1);
        bits >>= n;
        left -= n;
        return value;
    }
};

struct Tree {
    uint16_t count[16], symbols[288];

    bool build(const uint8_t *length, unsigned n, bool codes = false) {
        for (auto &x : count)
            x = 0;
        for (unsigned i = 0; i < n; ++i)
            ++count[length[i]];
        unsigned next[16], start = 0;
        int spare = 1;
        for (unsigned k = 1; k <= 15; ++k) {
            spare = 2 * spare - count[k];
            if (spare < 0)
                return false;
            next[k] = start;
            start += count[k];
        }
        // Only single-bit and empty distance alphabets may be incomplete.
        if (spare && (codes || start != count[1]))
            return false;
        for (unsigned i = 0; i < n; ++i)
            if (length[i])
                symbols[next[length[i]]++] = i;
        return true;
    }

    int decode(Bits &in) const {
        unsigned code = 0, base = 0;
        for (unsigned k = 1; k <= 15; ++k) {
            code = code * 2 + in.read(1);
            if (in.failed)
                break;
            if (code < count[k])
                return symbols[base + code];
            code -= count[k];
            base += count[k];
        }
        return -1;
    }
};

static Tree lit, dist;
static uint8_t lengths[288 + 32];

static bool trees(Bits &in, unsigned kind) {
    if (kind == 1) {
        for (unsigned i = 0; i < 288; ++i)
            lengths[i] = i < 144 ? 8 : i < 256 ? 9 : i < 280 ? 7 : 8;
        for (unsigned i = 288; i < 320; ++i)
            lengths[i] = 5;
        return lit.build(lengths, 288) && dist.build(lengths + 288, 32);
    }
    unsigned n = 257 + in.read(5);
    unsigned m = 1 + in.read(5);
    unsigned c = 4 + in.read(4);
    if (n > 286 || in.failed)
        return false;
    static constexpr uint8_t order[] = {16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15};
    for (unsigned i = 0; i < 19; ++i)
        lengths[order[i]] = i < c ? in.read(3) : 0;
    if (in.failed || !lit.build(lengths, 19, true))
        return false;
    for (unsigned i = 0; i < n + m;) {
        int sym = lit.decode(in);
        if (sym < 0 || (sym == 16 && !i))
            return false;
        unsigned run = sym < 16 ? 1 : sym == 16 ? 3 + in.read(2) :
                       sym == 17 ? 3 + in.read(3) : 11 + in.read(7);
        if (in.failed || run > n + m - i)
            return false;
        uint8_t value = sym < 16 ? sym : sym == 16 ? lengths[i - 1] : 0;
        while (run--)
            lengths[i++] = value;
    }
    return lengths[256] && lit.build(lengths, n) && dist.build(lengths + n, m);
}
} // namespace inflate

extern "C" bool unpackBlock(const uint8_t *src, unsigned bytes, uint8_t *dst, unsigned limit) {
    using namespace inflate;
    Bits in{src, src + bytes, 0, 0, false};
    unsigned pos = 0;
    bool last;
    do {
        last = in.read(1);
        unsigned kind = in.read(2);
        if (in.failed || kind == 3)
            return false;
        if (kind == 0) {
            in.bits = in.left = 0;
            unsigned size = in.read(16);
            if (in.read(16) != (size ^ 65535) || in.failed || size > limit - pos ||
                size > unsigned(in.end - in.p))
                return false;
            while (size--)
                dst[pos++] = *in.p++;
            continue;
        }
        if (!trees(in, kind))
            return false;
        for (;;) {
            int symbol = lit.decode(in);
            if (symbol == 256)
                break;
            if (symbol < 0 || symbol > 285 || pos == limit)
                return false;
            if (symbol < 256) {
                dst[pos++] = symbol;
                continue;
            }
            static constexpr uint16_t base[] = {3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,
                                                31,35,43,51,59,67,83,99,115,131,163,195,227,258};
            unsigned k = symbol - 257;
            unsigned size = base[k] + in.read(k < 8 || k == 28 ? 0 : k / 4 - 1);
            int d = dist.decode(in);
            if (d < 0 || d > 29)
                return false;
            unsigned extra = d < 4 ? 0 : d / 2 - 1;
            unsigned back = d < 4 ? d + 1 : 1 + ((2u + (d & 1)) << extra) + in.read(extra);
            if (in.failed || back > pos || size > limit - pos)
                return false;
            for (; size; --size, ++pos)
                dst[pos] = dst[pos - back];
        }
    } while (!last);
    return pos == limit && in.p == in.end;
}
