// Handle zero is a safe empty value. Nothing reachable from a node moves
// during a tick. Compact live arrays between frames, preserving aliases.
#if WITH_SPACE
constexpr int MAX_STR = 256, STRING_BYTES = 112, MAX_ARRAYS = 256, MAX_VALUES = COMPACT_RUNTIME ? 384 : 1536;
#else
constexpr int MAX_STR = 512, STRING_BYTES = 112, MAX_ARRAYS = 1800, MAX_VALUES = 24576;
#endif
#if WITH_SPACE || WITH_FLOW
constexpr int LONG_BYTES = 6144, LONG_COUNT = COMPACT_RUNTIME ? 2 : 8;
char large[LONG_COUNT][LONG_BYTES];
bool longUsed[LONG_COUNT];
#endif
char strings[MAX_STR][STRING_BYTES];
bool used[MAX_STR];
#if WITH_SPACE
// Repeated NodePaths and InputMap actions previously walked 112-byte
// slots in PSRAM. Index short strings, keeping their V handles stable.
static uint16_t firstString[256], nextString[MAX_STR], freeString;
static unsigned stringBucket(const char *s) {
    unsigned h=0;
    while (*s) h=h*33u+uint8_t(*s++);
    return h&255;
}
#endif
const char *str(const V &v) {
#if WITH_SPACE || WITH_FLOW
    if (v.t == STR && v.i < 0)
        return large[-v.i - 1];
#endif
    return strings[v.t == STR ? v.i : 0];
}
V text(const char *s) {
    if (!*s)
        return {STR};
#if WITH_SPACE || WITH_FLOW
    int len = 0;
    while (s[len] && len < STRING_BYTES)
        ++len;
    if (len == STRING_BYTES) {
        int empty = -1;
        for (int i = 0; i < LONG_COUNT; i++) {
            if (same(large[i], s))
                return {STR, -1 - i};
            if (!large[i][0])
                empty = i;
        }
        if (empty < 0) {
            fail(4);
            return {};
        }
        int j = 0;
        while (s[j] && j < LONG_BYTES - 1) {
            large[empty][j] = s[j];
            ++j;
        }
        large[empty][j] = 0;
        if (s[j])
            fail(5);
        return {STR, -1 - empty};
    }
#endif
#if WITH_SPACE
    unsigned bucket=stringBucket(s);
    for (int i=firstString[bucket]; i; i=nextString[i])
        if (same(s, strings[i]))
            return {STR,i};
    if (!freeString) freeString=1;
    while (freeString<MAX_STR && strings[freeString][0]) ++freeString;
    int vacant=freeString==MAX_STR ? 0 : freeString;
#else
    int vacant = 0;
    for (int i = 1; i < MAX_STR; i++) {
        if (!strings[i][0]) {
            if (!vacant)
                vacant = i;
            continue;
        }
        if (same(s, strings[i]))
            return {STR, i};
    }
#endif
    if (!vacant) {
        fail(4);
        return {};
    }
    int j = 0;
    while (s[j] && j < STRING_BYTES - 1) {
        strings[vacant][j] = s[j];
        ++j;
    }
    strings[vacant][j] = 0;
    if (s[j])
        fail(5);
#if WITH_SPACE
    nextString[vacant]=firstString[bucket];
    firstString[bucket]=vacant;
#endif
    return {STR, vacant};
}
template <int N> struct TextBuffer {
    char b[N];
    int n;
    void add(char c) {
        if (n < N - 1) {
            b[n++] = c;
            b[n] = 0;
        } else
            fail(5);
    }
    void put(const char *s) {
        while (*s)
            add(*s++);
    }
    void digits(int value, int width = 0) {
        uint32_t x = value;
        if (value < 0) {
            x = 0u - x;
            add('-');
        }
        char tmp[12];
        int count = 0;
        do {
            tmp[count++] = char('0' + x % 10);
            x /= 10;
        } while (x);
        for (int i = count; i < width; i++)
            add('0');
        while (count)
            add(tmp[--count]);
    }
    // Bounded fixed-point output without pulling printf into the ESP32 image.
    void fixed(float x, int precision, int width) {
        if (precision > 6 || !(x > -2147483648.f && x < 2147483648.f)) {
            fail(14);
            return;
        }
        if (x < 0) { add('-'); x = -x; --width; }
        int whole = int(x), scale = 1;
        for (int i = 0; i < precision; ++i) scale *= 10;
        float f = (x - whole) * scale;
        int frac = int(f);
        if (f - frac > .5f || (f - frac == .5f && ((precision ? frac : whole) & 1)))
            ++frac;
        if (frac == scale) { ++whole; frac = 0; }
        digits(whole, width - (precision ? precision + 1 : 0));
        if (precision) { add('.'); digits(frac, precision); }
    }
    void format(V v, int width = 0) {
        if (v.t == STR)
            put(str(v));
        else if (v.t == BOOL)
            put(v.i ? "true" : "false");
        else
            digits(v.num(), width);
    }
};
using Buffer = TextBuffer<STRING_BYTES>;
// Texto de um float como no Godot: sem casas além do necessário e com ".0" nos
// inteiros. O Godot grava doubles com 14 dígitos; o APP1 só tem float.
void floatText(Buffer &buf, float x) {
    if (x != x) {
        buf.put("nan");
        return;
    }
    if (x > 3.4028235e38f || x < -3.4028235e38f) {
        buf.put(x < 0 ? "-inf" : "inf");
        return;
    }
    bool negative = x < 0;
    float mag = negative ? -x : x;
    if (mag >= 1000000000.f) {
        // Acima de 2^24 todo float é inteiro: dobra a mantissa em blocos de 1e9,
        // sem 64 bits nem rotinas de libgcc (a S31 é freestanding).
        uint32_t bits;
        __builtin_memcpy(&bits, &mag, 4);
        unsigned blocks[5] = {unsigned((bits & 0x7FFFFF) | 0x800000)};
        int count = 1;
        for (int shift = int((bits >> 23) & 255) - 127 - 23; shift > 0; shift--) {
            unsigned carry = 0;
            for (int i = 0; i < count; i++) {
                unsigned v = blocks[i] * 2 + carry;
                blocks[i] = v % 1000000000u;
                carry = v / 1000000000u;
            }
            if (carry)
                blocks[count++] = carry;
        }
        if (negative)
            buf.add('-');
        buf.digits(int(blocks[count - 1]));
        for (int i = count - 2; i >= 0; i--)
            buf.digits(int(blocks[i]), 9);
        buf.put(".0");
        return;
    }
    int start = buf.n;
    if (mag < 1e-5f) {
        // Nove casas para os muito pequenos, que o fixed() de seis zeraria.
        unsigned scaled = unsigned(mag * 1e9f + 0.5f);
        if (negative)
            buf.add('-');
        buf.put("0.");
        buf.digits(int(scaled), 9);
    } else {
        buf.fixed(x, 6, 0);
    }
    while (buf.n > start && buf.b[buf.n - 1] == '0')
        buf.b[--buf.n] = 0;
    if (buf.b[buf.n - 1] == '-' || buf.b[buf.n - 1] == '.')
        buf.add('0');
}
struct List {
    int offset, count, cap;
    bool marked;
};
List lists[MAX_ARRAYS];
V heap[2][MAX_VALUES];
int bank, cursor, handle;
bool listValue(V v) {
#if WITH_RAY_QUERIES
    if (v.t == RAY_QUERY)
        return true;
#endif
    return v.t == ARRAY || v.t == DICT || v.t == FUNCTION || v.t == RECTANGLE;
}
List &list(V v) {
    if (!listValue(v) || v.i <= 0 || v.i >= MAX_ARRAYS) {
        fail(6);
        return lists[0];
    }
    return lists[v.i];
}
int length(V v) {
    return v.t == INT ? v.i : list(v).count;
}
V at(V v, int i) {
#if WITH_SPACE
    if (v.t == VEC3) {
        if (i == 0) return number(v.x);
        if (i == 1) return number(v.y);
        if (i == 2) return number(v.z);
        fail(7);
        return {};
    }
#endif
    if (v.vector()) {
        if (i == 0) return v.t == IVEC ? integer(int(v.x)) : number(v.x);
        if (i == 1) return v.t == IVEC ? integer(int(v.y)) : number(v.y);
        fail(7);
        return {};
    }
#if WITH_BASIS
    if (v.t == BASIS)
        return axisOf(v, i);
#endif
    auto &l = list(v);
    if (i < 0)
        i += l.count;
    if (i < 0 || i >= l.count) {
        fail(7);
        return {};
    }
    return heap[bank][l.offset + i];
}
void setAt(V &v, int i, V value) {
#if WITH_SPACE
    if (v.t == VEC3) {
        if (i == 0) v.x = value.real();
        else if (i == 1) v.y = value.real();
        else if (i == 2) v.z = value.real();
        else fail(7);
        return;
    }
#endif
    if (v.vector()) {
        float x = v.t == IVEC ? float(value.num()) : value.real();
        if (i == 0) v.x = x;
        else if (i == 1) v.y = x;
        else fail(7);
        return;
    }
    auto &l = list(v);
    if (i < 0)
        i += l.count;
    if (i < 0 || i >= l.count) {
        fail(7);
        return;
    }
    heap[bank][l.offset + i] = value;
}
inline void setAt(V &&v, int i, V value) { setAt(v, i, value); }
V array(int type = ARRAY) {
    while (++handle < MAX_ARRAYS && lists[handle].marked) {
    }
    if (handle >= MAX_ARRAYS) {
        fail(8);
        return {};
    }
    lists[handle] = {0, 0, 0, true};
    return {type, handle};
}
void append(V v, V x) {
    auto &l = list(v);
    if (error)
        return;
    if (l.count == l.cap) {
        int n = l.cap ? l.cap * 2 : 8;
        if (n > MAX_VALUES - cursor) {
            fail(9);
            return;
        }
        for (int i = 0; i < l.count; i++)
            heap[bank][cursor + i] = heap[bank][l.offset + i];
        l.offset = cursor;
        cursor += n;
        l.cap = n;
    }
    heap[bank][l.offset + l.count++] = x;
}
// Chaves de Dictionary e o `in` dos contêineres comparam o tipo junto, como o
// hash do Godot: [2].has(2.0) é falso embora 2 == 2.0.
bool keyEqual(const V &a, const V &b) {
    if (a.vector() || b.vector())
        return a.vector() && b.vector() && a.t == b.t && a.x == b.x && a.y == b.y;
    if (a.t == REAL || b.t == REAL)
        return a.t == b.t && a.x == b.x;
    return a.t == b.t && a.i == b.i && a.x == b.x;
}
// x[i] = v com o receptor variável: um Dictionary guarda a chave e troca ou
// acrescenta o par; qualquer outro tipo usa o índice numérico.
void setIndex(V &v, V index, V value) {
    if (v.t == DICT) {
        for (int i = 0; i + 1 < length(v); i += 2)
            if (keyEqual(index, at(v, i))) {
                heap[bank][list(v).offset + i + 1] = value;
                return;
            }
        append(v, index);
        append(v, value);
        return;
    }
    setAt(v, index.num(), value);
}
inline void setIndex(V &&v, V index, V value) { setIndex(v, index, value); }
V getIndex(V v, V index) {
    if (v.t == DICT) {
        for (int i = 0; i + 1 < length(v); i += 2)
            if (keyEqual(index, at(v, i)))
                return at(v, i + 1);
        fail(7);
        return {};
    }
    return at(v, index.num());
}
// Constante Array/Dictionary do script: nova lista no banco corrente a cada avaliação.
V literalList(int type, std::initializer_list<V> items) {
    V v = array(type);
    for (const V &x : items)
        append(v, x);
    return v;
}
void mark(const V &v, int depth = 0) {
    if (v.t == STR || v.t == ACTION_EVENT) {
#if WITH_SPACE || WITH_FLOW
        if (v.i < 0) {
            longUsed[-1 - v.i] = true;
            return;
        }
#endif
        used[v.i] = true;
        return;
    }
    if (!listValue(v))
        return;
    if (depth > 24) {
        fail(10);
        return;
    }
    auto &l = list(v);
    if (l.marked)
        return;
    l.marked = true;
    int dst = cursor;
    cursor += l.count;
    for (int j = 0; j < l.count; j++) {
        V x = heap[bank][l.offset + j];
        heap[!bank][dst + j] = x;
        mark(x, depth + 1);
    }
    l.offset = dst;
    l.cap = l.count;
}
void collect() {
    for (auto &l : lists)
        l.marked = false;
    for (bool &u : used)
        u = false;
#if WITH_SPACE || WITH_FLOW
    for (bool &u : longUsed)
        u = false;
#endif
    cursor = handle = 0;
#if WITH_TWEENS
    for (const auto &t : tweens)
        if (t.serial) mark(t.callback);
#endif
#if WITH_DEFERRED
    for (int i=0; i<deferredCount; ++i) mark(deferred[i].value);
#endif
    for (int i = 0; i < keptCount; ++i)
        mark(keptLambdas[i]);
#if WITH_FRAMES
    for (auto &task : suspended)
        if (task.id)
            for (int i = 0; i < task.width; ++i)
                mark(task.frame[i]);
#endif
#if WITH_SPARSE_FIELDS
    // Each allocated property belongs to one live node. Released slots
    // are nil. Scan the packed pool in order instead of following indices
    // through all MAX_NODES * PROP_COUNT cells in external RAM.
    for (int i = 1; i <= fieldHigh; ++i)
        mark(fieldValues[i]);
#endif
    for (int i = 1; i <= high; i++)
        if (nodes[i].def) {
#if !WITH_SPARSE_FIELDS
            for (const auto &v : nodes[i].v)
                mark(v);
#endif
            mark(nodes[i].animation);
        }
#if WITH_SPACE || WITH_FLOW
    for (int i = 0; i < LONG_COUNT; i++)
        if (!longUsed[i])
            large[i][0] = 0;
#endif
    bank = !bank;
#if WITH_SPACE
    freeString=1;
    for (auto &head : firstString) {
        auto *link=&head;
        while (*link) {
            int i=*link;
            if (used[i]) {
                link=&nextString[i];
            } else {
                *link=nextString[i];
                strings[i][0]=0;
            }
        }
    }
#else
    for (int i = 1; i < MAX_STR; i++)
        if (!used[i])
            strings[i][0] = 0;
#endif
}
V closure(int me, int key, V item, int n) {
    V fn = array(FUNCTION);
    fn.y = me;
    append(fn, integer(key));
    if (n)
        append(fn, item);
    return fn;
}
// str() de qualquer valor no formato do Godot: "(1.0, 2.0)", "[1, 2.0, \"a\"]",
// "{ \"k\": 1 }" (vazio: "{  }") e "<null>"; dentro de contêineres os textos
// vão entre aspas.
void describe(Buffer &buf, const V &v, bool quoted, int depth = 0) {
    if (depth > 8) {
        fail(10);
        return;
    }
    switch (v.t) {
        case NIL: buf.put("<null>"); break;
        case BOOL: buf.put(v.i ? "true" : "false"); break;
        case INT: buf.digits(v.i); break;
        case REAL: floatText(buf, v.x); break;
        case STR:
            if (!quoted) {
                buf.put(str(v));
                break;
            }
            buf.add('"');
            for (auto s = str(v); *s; s++) {
                if (*s == '"' || *s == '\\')
                    buf.add('\\');
                buf.add(*s);
            }
            buf.add('"');
            break;
        case IVEC:
        case VEC:
            buf.put("(");
            if (v.t == IVEC) {
                buf.digits(int(v.x));
                buf.put(", ");
                buf.digits(int(v.y));
            } else {
                floatText(buf, v.x);
                buf.put(", ");
                floatText(buf, v.y);
            }
            buf.add(')');
            break;
        case COLOR:
            buf.put("(");
            for (int shift = 0; shift < 32; shift += 8) {
                if (shift)
                    buf.put(", ");
                floatText(buf, channel(v, shift).x);
            }
            buf.add(')');
            break;
        case ARRAY: case DICT: {
            bool dict = v.t == DICT;
            int items = dict ? length(v) / 2 : length(v);
            buf.add(dict ? '{' : '[');
            if (dict && items)
                buf.add(' ');
            for (int i = 0; i < items; i++) {
                if (i)
                    buf.put(", ");
                if (dict) {
                    describe(buf, at(v, i * 2), true, depth + 1);
                    buf.put(": ");
                }
                describe(buf, at(v, dict ? i * 2 + 1 : i), true, depth + 1);
            }
            buf.put(dict ? (items ? " }" : "  }") : "]");
            break;
        }
        default:
            buf.put(v.t == OBJECT ? "<node>" : v.t == CALLABLE || v.t == FUNCTION ? "<callable>" : "<value>");
    }
}
V cast(const V &v, int t) {
    if (v.t == t)
        return v;
    switch (t) {
    case REAL:
        return number(v.real());
    case INT:
        return integer(v.num());
    case BOOL:
        return boolean(truth(v));
    case STR: {
        Buffer b{};
        describe(b, v, false);
        return text(b.b);
    }
    case IVEC:
    case VEC:
        return vec(v.x, v.y, t);
    default:
        return v;
    }
}
V binary(int op, const V &left, const V &right) {
    V a = left, b = right;
#if WITH_BASIS
    if (op == Mul && a.t == BASIS)
        return composeBasis(a, b);
#endif
    switch (op) {
    case Eq:
        return boolean(equal(a, b));
    case Ne:
        return boolean(!equal(a, b));
    case And:
        return boolean(truth(a) && truth(b));
    case Or:
        return boolean(truth(a) || truth(b));
    case In:
        for (int i = 0; i < length(b); i += b.t == DICT ? 2 : 1)
            if (keyEqual(at(b, i), a))
                return boolean(true);
        return boolean(false);
    }
    if ((a.t == ARRAY || a.t == DICT) && op == Add) {
        // [1] + [2] concatena; {a} + {b} mescla, com o da direita vencendo, como no Godot.
        V out = array(a.t);
        for (int i = 0; i < length(a); i++)
            append(out, at(a, i));
        if (a.t == ARRAY) {
            if (b.t != ARRAY) {
                fail(16);
                return {};
            }
            for (int i = 0; i < length(b); i++)
                append(out, at(b, i));
        } else {
            for (int i = 0; i + 1 < length(b); i += 2)
                setIndex(out, at(b, i), at(b, i + 1));
        }
        return out;
    }
    if (a.t == STR) {
#if WITH_SPACE || WITH_FLOW
        static TextBuffer<LONG_BYTES> buf;
        buf.n = 0;
        buf.b[0] = 0;
#else
        Buffer buf{};
#endif
        if (op == Add) {
            // "a" + 1 concatena o texto do valor, como no Godot.
            buf.put(str(a));
            buf.put(str(cast(b, STR)));
            return text(buf.b);
        }
        if (op == Mod) {
            // O % do Godot 4.8: conversões d s f x X o c e %%, flags - 0 +, largura e
            // precisão. Erro de formato ou de tipo devolve o formato original sem parar
            // o quadro (lá é só um erro no log). Medido caso a caso no editor.
            int j = 0, count = b.t == ARRAY ? length(b) : 1;
            bool bad = false;
            for (auto s = str(a); *s && !bad;) {
                if (*s != '%') {
                    buf.add(*s++);
                    continue;
                }
                ++s;
                bool left = false, zero = false, plus = false, space = false;
                for (;; ++s) {
                    if (*s == '-') left = true;
                    else if (*s == '0') zero = true;
                    else if (*s == '+') plus = true;
                    else if (*s == ' ') space = true;
                    else break;
                }
                int width = 0, precision = -1;
                while (*s >= '0' && *s <= '9') {
                    width = lo(100, width * 10 + *s - '0');
                    ++s;
                }
                if (*s == '.') {
                    precision = 0;
                    for (++s; *s >= '0' && *s <= '9'; ++s)
                        precision = lo(100, precision * 10 + *s - '0');
                }
                char conv = *s++;
                if (!conv) {
                    bad = true;  // formato incompleto
                    break;
                }
                if (conv == '%') {
                    buf.add('%');
                    continue;
                }
                bool number = conv == 'd' || conv == 'f' || conv == 'x' || conv == 'X' || conv == 'o';
                if (conv != 's' && conv != 'c' && !number) {
                    bad = true;  // conversão sem suporte (e, g, b, v...)
                    break;
                }
                if (j >= count) {
                    bad = true;  // faltam argumentos
                    break;
                }
                V item = b.t == ARRAY ? at(b, j++) : b;
                if ((number && item.t != INT && item.t != REAL) || (conv == 'c' && item.t != INT)) {
                    bad = true;  // a number is required
                    break;
                }
                Buffer tmp{};
                switch (conv) {
                    case 's': describe(tmp, item, false); break;
                    case 'd':
                        if (plus && item.real() >= 0) tmp.add('+');
                        else if (space && item.real() >= 0) tmp.add(' ');
                        tmp.digits(item.num());
                        break;
                    case 'c': tmp.add(char(item.i)); break;
                    case 'f': {
                        float x = item.real();
                        if (x >= 0 && (plus || space)) tmp.add(plus ? '+' : ' ');
                        // fixed() para em 2^31 e em seis casas; acima disso o texto do str().
                        if (precision > 6 || !(x > -2147483000.f && x < 2147483000.f))
                            floatText(tmp, x);
                        else
                            tmp.fixed(x, precision < 0 ? 6 : precision, 0);
                        break;
                    }
                    default: {
                        unsigned value = unsigned(item.num());
                        char digits[12];
                        int n = 0;
                        const char *hex = conv == 'X' ? "0123456789ABCDEF" : "0123456789abcdef";
                        unsigned base = conv == 'o' ? 8u : 16u;
                        do {
                            digits[n++] = hex[value % base];
                            value /= base;
                        } while (value);
                        if (plus && item.real() >= 0) tmp.add('+');
                        while (n) tmp.add(digits[--n]);
                    }
                }
                int pad = width > tmp.n ? width - tmp.n : 0;
                if (left) {
                    buf.put(tmp.b);
                    while (pad--) buf.add(' ');
                } else if (zero && conv != 's') {
                    // O sinal fica antes dos zeros, como no Godot ("%08.3f" -> "0003.142").
                    int sign = tmp.n && (tmp.b[0] == '-' || tmp.b[0] == '+' || tmp.b[0] == ' ') ? 1 : 0;
                    for (int i = 0; i < sign; i++) buf.add(tmp.b[i]);
                    while (pad--) buf.add('0');
                    buf.put(tmp.b + sign);
                } else {
                    while (pad--) buf.add(' ');
                    buf.put(tmp.b);
                }
            }
            // Argumento sobrando também é erro: devolve o formato original.
            return bad || j != count ? a : text(buf.b);
        }
    }
#if WITH_SPACE
    if (a.t == VEC3 || b.t == VEC3) {
        if (a.t != VEC3)
            a = vec3(a.real(), a.real(), a.real());
        if (b.t != VEC3)
            b = vec3(b.real(), b.real(), b.real());
        if (op == Add)
            return vec3(a.x + b.x, a.y + b.y, a.z + b.z);
        if (op == Sub)
            return vec3(a.x - b.x, a.y - b.y, a.z - b.z);
        if (op == Mul)
            return vec3(a.x * b.x, a.y * b.y, a.z * b.z);
        if (op == Div && b.x && b.y && b.z)
            return vec3(a.x / b.x, a.y / b.y, a.z / b.z);
        fail(15);
        return {};
    }
#endif
    if (a.vector() || b.vector()) {
        int t = a.vector() ? a.t : b.t;
        float x = a.vector() ? a.x : a.real(), y = a.vector() ? a.y : a.real();
        float u = b.vector() ? b.x : b.real(), v = b.vector() ? b.y : b.real();
        if (op == Add)
            return vec(x + u, y + v, t);
        if (op == Sub)
            return vec(x - u, y - v, t);
        if (op == Mul)
            return vec(x * u, y * v, t);
        if (op == Div && u && v)
            return vec(x / u, y / v, t);
        fail(15);
        return {};
    }
    if (a.t == INT && b.t == INT) {
        switch (op) {
        case Add:
            return integer(a.i + b.i);
        case Sub:
            return integer(a.i - b.i);
        case Mul:
            return integer(a.i * b.i);
        case Div:
        case Mod:
            if (b.i && !(a.i == (-2147483647 - 1) && b.i == -1))
                return integer(op == Div ? a.i / b.i : a.i % b.i);
            fail(16);
            return {};
        }
    }
    float x = a.real(), y = b.real();
    switch (op) {
    case Lt:
        return boolean(x < y);
    case Le:
        return boolean(x <= y);
    case Gt:
        return boolean(x > y);
    case Ge:
        return boolean(x >= y);
    case Add:
        return number(x + y);
    case Sub:
        return number(x - y);
    case Mul:
        return number(x * y);
    case Div:
        if (y)
            return number(x / y);
        break;
    }
    fail(17);
    return {};
}
uint32_t randomWord() {
    uint64_t v = uint64_t(seed) * 16807;
    seed = (v & 2147483647u) + (v >> 31);
    if (seed >= 2147483647u)
        seed -= 2147483647u;
    return seed;
}
int pick(int n) {
    if (n <= 0) {
        fail(18);
        return 0;
    }
    uint64_t x = uint64_t(randomWord()) * unsigned(n);
    return int((x >> 31) + (((x & 2147483647u) + (x >> 31)) >= 2147483647u));
}
