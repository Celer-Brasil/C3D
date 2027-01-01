// JSON of the APP1 profiles: JSON.parse_string, JSON.stringify and the
// JSON.new().parse()/get_data() pair. Included by runtime.h inside namespace
// app, after lists.h. Recursive descent bounded by JSON_DEPTH. Every text of
// the document is interned like any V, so each string must fit STRING_BYTES,
// the pool must hold them all (fail(4)/fail(5)) and the stringify result is
// one pooled string as well. Numbers are floats, as in Godot.
#if WITH_JSON
constexpr int JSON_DEPTH = 16, JSON_SORTED = 64;

struct JsonReader {
    const char *p;
    int line = 1;
    bool ok = true;
    void ws() {
        while (*p == ' ' || *p == '\t' || *p == '\n' || *p == '\r') {
            if (*p == '\n')
                ++line;
            ++p;
        }
    }
    // same() compara até o fim do texto; aqui só o prefixo vale.
    static bool starts(const char *p, const char *literal) {
        while (*literal)
            if (*p++ != *literal++)
                return false;
        return true;
    }
    static int hex4(const char *h) {
        int v = 0;
        for (int i = 0; i < 4; i++) {
            char c = h[i];
            int d = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
            if (d < 0)
                return -1;
            v = v * 16 + d;
        }
        return v;
    }
    static void utf8(Buffer &buf, unsigned cp) {
        if (cp < 0x80) {
            buf.add(char(cp));
        } else if (cp < 0x800) {
            buf.add(char(0xC0 | cp >> 6));
            buf.add(char(0x80 | (cp & 63)));
        } else if (cp < 0x10000) {
            buf.add(char(0xE0 | cp >> 12));
            buf.add(char(0x80 | (cp >> 6 & 63)));
            buf.add(char(0x80 | (cp & 63)));
        } else {
            buf.add(char(0xF0 | cp >> 18));
            buf.add(char(0x80 | (cp >> 12 & 63)));
            buf.add(char(0x80 | (cp >> 6 & 63)));
            buf.add(char(0x80 | (cp & 63)));
        }
    }
    // Estamos em '"': devolve o texto internado.
    bool string(V &out) {
        Buffer buf{};
        ++p;
        while (*p && *p != '"') {
            char c = *p++;
            if (c != '\\') {
                if (c == '\n')
                    ++line;
                buf.add(c);
                continue;
            }
            char e = *p++;
            switch (e) {
                case '"': buf.add('"'); break;
                case '\\': buf.add('\\'); break;
                case '/': buf.add('/'); break;
                case 'b': buf.add('\b'); break;
                case 'f': buf.add('\f'); break;
                case 'n': buf.add('\n'); break;
                case 'r': buf.add('\r'); break;
                case 't': buf.add('\t'); break;
                case 'u': {
                    int cp = hex4(p);
                    if (cp < 0)
                        return false;
                    p += 4;
                    if (cp >= 0xD800 && cp <= 0xDBFF && p[0] == '\\' && p[1] == 'u') {
                        int low = hex4(p + 2);
                        if (low >= 0xDC00 && low <= 0xDFFF) {
                            cp = 0x10000 + ((cp - 0xD800) << 10) + (low - 0xDC00);
                            p += 6;
                        }
                    }
                    utf8(buf, unsigned(cp));
                    break;
                }
                default: return false;
            }
        }
        if (*p++ != '"')
            return false;
        out = text(buf.b);
        return true;
    }
    // Godot grava todo número JSON como float.
    V scanNumber() {
        bool negative = *p == '-';
        if (negative)
            ++p;
        if (*p < '0' || *p > '9') {
            ok = false;
            return {};
        }
        // Oito dígitos de mantissa bastam para um float; o resto vai ao expoente.
        unsigned mant = 0;
        int exponent = 0;
        while (*p >= '0' && *p <= '9') {
            if (mant < 100000000u)
                mant = mant * 10 + unsigned(*p - '0');
            else
                ++exponent;
            ++p;
        }
        if (*p == '.') {
            ++p;
            while (*p >= '0' && *p <= '9') {
                if (mant < 100000000u) {
                    mant = mant * 10 + unsigned(*p - '0');
                    --exponent;
                }
                ++p;
            }
        }
        if (*p == 'e' || *p == 'E') {
            ++p;
            bool minus = *p == '-';
            if (*p == '+' || *p == '-')
                ++p;
            if (*p < '0' || *p > '9') {
                ok = false;
                return {};
            }
            int e = 0;
            while (*p >= '0' && *p <= '9')
                e = e * 10 + (*p++ - '0');
            exponent += minus ? -e : e;
        }
        static const float powers[16] = {1e0f, 1e1f, 1e2f, 1e3f, 1e4f, 1e5f, 1e6f, 1e7f,
                                         1e8f, 1e9f, 1e10f, 1e11f, 1e12f, 1e13f, 1e14f, 1e15f};
        float value = float(mant);
        while (exponent > 15) {
            value *= 1e16f;
            exponent -= 16;
        }
        while (exponent < -15) {
            value *= 1e-16f;
            exponent += 16;
        }
        value *= exponent >= 0 ? powers[exponent] : 1.0f / powers[-exponent];
        return number(negative ? -value : value);
    }
    V value(int depth) {
        if (depth > JSON_DEPTH) {
            fail(31);
            ok = false;
            return {};
        }
        ws();
        switch (*p) {
            case '{': {
                ++p;
                V dict = array(DICT);
                ws();
                if (*p == '}') {
                    ++p;
                    return dict;
                }
                while (ok) {
                    ws();
                    V key;
                    if (*p != '"' || !string(key)) {
                        ok = false;
                        break;
                    }
                    ws();
                    if (*p++ != ':') {
                        ok = false;
                        break;
                    }
                    V item = value(depth + 1);
                    if (!ok)
                        break;
                    append(dict, key);
                    append(dict, item);
                    ws();
                    if (*p == ',') {
                        ++p;
                        continue;
                    }
                    if (*p == '}')
                        ++p;
                    else
                        ok = false;
                    break;
                }
                return dict;
            }
            case '[': {
                ++p;
                V list = array(ARRAY);
                ws();
                if (*p == ']') {
                    ++p;
                    return list;
                }
                while (ok) {
                    V item = value(depth + 1);
                    if (!ok)
                        break;
                    append(list, item);
                    ws();
                    if (*p == ',') {
                        ++p;
                        continue;
                    }
                    if (*p == ']')
                        ++p;
                    else
                        ok = false;
                    break;
                }
                return list;
            }
            case '"': {
                V out;
                if (!string(out)) {
                    ok = false;
                    return {};
                }
                return out;
            }
            case 't':
                if (starts(p, "true")) {
                    p += 4;
                    return boolean(true);
                }
                break;
            case 'f':
                if (starts(p, "false")) {
                    p += 5;
                    return boolean(false);
                }
                break;
            case 'n':
                if (starts(p, "null")) {
                    p += 4;
                    return {};
                }
                break;
            default:
                if (*p == '-' || (*p >= '0' && *p <= '9'))
                    return scanNumber();
                break;
        }
        ok = false;
        return {};
    }
};

// Devolve os dados ou nulo; errorLine fica em 0 quando o texto é válido.
V jsonParse(const char *s, int &errorLine) {
    JsonReader reader{s};
    V data = reader.value(0);
    reader.ws();
    if (*reader.p)
        reader.ok = false;
    errorLine = reader.ok ? 0 : reader.line;
    return reader.ok ? data : V{};
}

void jsonQuote(Buffer &buf, const char *s) {
    static const char *digits = "0123456789abcdef";
    buf.add('"');
    for (; *s; ++s) {
        unsigned char c = (unsigned char)*s;
        switch (c) {
            case '"': buf.put("\\\""); break;
            case '\\': buf.put("\\\\"); break;
            case '\b': buf.put("\\b"); break;
            case '\f': buf.put("\\f"); break;
            case '\n': buf.put("\\n"); break;
            case '\r': buf.put("\\r"); break;
            case '\t': buf.put("\\t"); break;
            default:
                if (c < 0x20) {
                    buf.put("\\u00");
                    buf.add(digits[c >> 4]);
                    buf.add(digits[c & 15]);
                } else {
                    buf.add(char(c));
                }
        }
    }
    buf.add('"');
}

// Inteiro vira int; float com ".0" quando inteiro e até seis decimais senão
// (Godot grava dígitos doubles; o APP1 só tem float).
void jsonNumber(Buffer &buf, V v) {
    if (v.t == INT) {
        buf.digits(v.i);
        return;
    }
    float x = v.real();
    if (x > -2147483520.f && x < 2147483520.f && x == float(int(x))) {
        buf.digits(int(x));
        buf.put(".0");
        return;
    }
    int start = buf.n;
    buf.fixed(x, 6, 0);
    while (buf.n > start && buf.b[buf.n - 1] == '0')
        buf.b[--buf.n] = 0;
    if (buf.n == start || buf.b[buf.n - 1] == '-' || buf.b[buf.n - 1] == '.')
        buf.add('0');
}

bool jsonLess(const char *a, const char *b) {
    while (*a && *a == *b) {
        ++a;
        ++b;
    }
    return unsigned(*a) < unsigned(*b);
}

void jsonStringify(Buffer &buf, const V &v, const char *indent, bool sortKeys, int depth) {
    if (depth > JSON_DEPTH) {
        fail(31);
        return;
    }
    switch (v.t) {
        case NIL: buf.put("null"); break;
        case BOOL: buf.put(v.i ? "true" : "false"); break;
        case STR: jsonQuote(buf, str(v)); break;
        case INT: case REAL: jsonNumber(buf, v); break;
        case VEC: case IVEC: case COLOR:
            // Godot grava Vector e Color como o texto deles: "(1.0, 2.0)".
            buf.add('"');
            buf.put(str(cast(v, STR)));
            buf.add('"');
            break;
        case ARRAY: case DICT: {
            bool dict = v.t == DICT;
            int items = dict ? length(v) / 2 : length(v);
            int sorted = items < JSON_SORTED ? items : 0;
            int order[JSON_SORTED];
            for (int i = 0; i < sorted; i++)
                order[i] = i;
            for (int i = 1; i < sorted && dict && sortKeys; i++)
                for (int j = i; j > 0 && jsonLess(str(at(v, order[j] * 2)), str(at(v, order[j - 1] * 2))); --j) {
                    int t = order[j];
                    order[j] = order[j - 1];
                    order[j - 1] = t;
                }
            buf.add(dict ? '{' : '[');
            for (int i = 0; i < items; i++) {
                int k = i < sorted ? order[i] : i;
                if (i)
                    buf.add(',');
                if (*indent) {
                    buf.add('\n');
                    for (int d = 0; d <= depth; d++)
                        buf.put(indent);
                }
                if (dict) {
                    jsonQuote(buf, str(at(v, k * 2)));
                    buf.put(*indent ? ": " : ":");
                }
                jsonStringify(buf, at(v, dict ? k * 2 + 1 : k), indent, sortKeys, depth + 1);
            }
            if (*indent && items) {
                buf.add('\n');
                for (int d = 0; d < depth; d++)
                    buf.put(indent);
            }
            buf.add(dict ? '}' : ']');
            break;
        }
        default:
            // Nós, Callables e recursos não têm forma JSON (Godot devolve nulo).
            buf.put("null");
    }
}
#endif
