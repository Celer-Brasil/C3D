// String methods of the APP1 profiles, without printf, std::string or the C
// library. Included by runtime.h inside namespace app, after values.h. Called
// from the default branch of builtin() when the receiver is a String; every
// case is an M_ name of TEXT_METHODS (ir.py).
//
// Semantics measured against Godot 4.8 by tests/godot_aot_text.py, which runs
// the same script under a headless Godot oracle and the generated C++:
// - Strings are bytes here and code points in Godot, so non-ASCII text
//   differs by design (like the rest of the profile): to_upper/to_lower only
//   map a-z/A-Z, and indexes and lengths count UTF-8 bytes. strip_edges
//   drops every byte <= 32 (Godot drops code points <= 32, so DEL stays).
// - find/rfind fold a negative from to len - needle + from + 1, exactly like
//   Godot 4.8, and answer -1 for an empty needle. count() is non-overlapping
//   and scans the [from, to) window with to == 0 meaning the whole length.
// - substr() with a negative from, a length that is neither -1 nor positive,
//   or a from past the end gives "" (Godot 4.8 no longer wraps negatives).
// - to_int() scans up to the first '.', accumulating every digit it passes
//   and toggling the sign on each '-' seen while the value is still 0, so
//   Godot's "0x1F" -> 1, "1e3" -> 13, "1.2.3" -> 1, "--5" -> 5 all hold.
//   to_float() is a small strtod: only ' ', '\t' and '\n' are skipped, one
//   dot, optional e/E exponent ("1e" is 1.0); "inf", "nan" and hex stay 0.
//   Mantissas beyond eight digits lose precision against Godot's double.
// - is_valid_int()/is_valid_float() mirror Godot's validators, including
//   quirks: " 12" and "0x1F" are not valid ints, but "1e" and "1e+" are
//   valid floats.
// - format() is Godot's String.format(): the placeholder defaults to "{_}";
//   with an Array every "{N}" (all occurrences) is replaced, a placeholder
//   without '_' replaces one occurrence per value (how "{}" fills in order),
//   and with a Dictionary each "{key}" is replaced. Godot 4.8 keeps printf
//   specifiers like "{:d}" verbatim, so parity means we do too. Values render
//   like str(): bools as true/false, floats with up to six decimals and one
//   forced decimal ("1.0"), and the deprecated Array-in-Array key-value form
//   is not supported.
// - Results longer than 110 bytes overflow the interned-string Buffer
//   (fail 5); Godot grows the string instead. repeat() with a count below
//   zero only logs in Godot and answers "", so it does not fail the frame
//   here either, like the tolerated range errors of lists.h.
#if WITH_TEXT
static int txtLen(const char *s) {
    int n = 0;
    while (s[n])
        ++n;
    return n;
}
static bool txtMatch(const char *s, int at, const char *what, int n) {
    for (int i = 0; i < n; i++)
        if (s[at + i] != what[i])
            return false;
    return true;
}
// find() of Godot 4.8 for a non-empty needle: the window is [from, len - n].
static int txtFind(const char *s, int len, const char *what, int n, int from) {
    for (int i = from; i + n <= len; i++)
        if (txtMatch(s, i, what, n))
            return i;
    return -1;
}
static bool txtInSet(const char *set, char ch) {
    for (const char *p = set; *p; p++)
        if (*p == ch)
            return true;
    return false;
}
static V txtRange(const char *s, int from, int to) {
    Buffer buf{};
    for (int i = from; i < to; i++)
        buf.add(s[i]);
    return text(buf.b);
}
// Variant -> String as Godot does for format()/join() values and dictionary
// keys: the same describe() as str() (true/false, "<null>", "(1.0, 2.0)",
// floats with one forced decimal).
static void txtValue(Buffer &buf, const V &v) { describe(buf, v, false); }
// String::replace(): empty keys change nothing; matches are non-overlapping
// and scanned over the original text. firstOnly drives the "{}" placeholder.
static void txtSwap(Buffer &buf, const char *target, const char *with, bool firstOnly) {
    int len = txtLen(buf.b), n = txtLen(target);
    if (!n)
        return;
    Buffer out{};
    for (int i = 0; i < len;) {
        if (i + n <= len && txtMatch(buf.b, i, target, n)) {
            out.put(with);
            i += n;
            if (firstOnly) {
                out.put(buf.b + i);
                break;
            }
        } else {
            out.add(buf.b[i++]);
        }
    }
    buf = out;
}
// The placeholder with each '_' replaced by one text: this builds the Array
// "{N}" and Dictionary "{key}" targets of format().
static void txtPlaceholder(Buffer &buf, const char *ph, const char *one) {
    for (const char *p = ph; *p; p++) {
        if (*p == '_')
            buf.put(one);
        else
            buf.add(*p);
    }
}
V textCall(V base, int method, const Args &args) {
    V a = args.a[0], b = args.a[1], c = args.a[2];
    const char *s = str(base);
    switch (method) {
    case M_length:
        return integer(txtLen(s));
    case M_is_empty:
        return boolean(!*s);
    case M_substr: {
        int len = txtLen(s), from = a.num(), n = args.count > 1 ? b.num() : -1;
        if (n == -1)
            n = len - from;
        if (from < 0 || from >= len || n <= 0)
            return text("");
        if (from + n > len)
            n = len - from;
        return txtRange(s, from, from + n);
    }
    case M_begins_with: {
        const char *w = str(a);
        int n = txtLen(w);
        return boolean(n <= txtLen(s) && (!n || txtMatch(s, 0, w, n)));
    }
    case M_ends_with: {
        const char *w = str(a);
        int len = txtLen(s), n = txtLen(w);
        return boolean(n <= len && (!n || txtMatch(s, len - n, w, n)));
    }
    case M_contains: {
        const char *w = str(a);
        int n = txtLen(w);
        return boolean(n && txtFind(s, txtLen(s), w, n, 0) >= 0);
    }
    case M_find:
    case M_rfind: {
        const char *w = str(a);
        int len = txtLen(s), n = txtLen(w);
        int from = args.count > 1 ? b.num() : method == M_rfind ? -1 : 0;
        if (from < 0)
            from = len - n + from + 1;
        if (from < 0 || from > len - n || !n)
            return integer(-1);
        if (method == M_find)
            return integer(txtFind(s, len, w, n, from));
        for (int i = from; i >= 0; i--)
            if (txtMatch(s, i, w, n))
                return integer(i);
        return integer(-1);
    }
    case M_count: {
        const char *w = str(a);
        int len = txtLen(s), n = txtLen(w);
        int from = args.count > 1 ? b.num() : 0;
        int to = args.count > 2 ? c.num() : 0;
        if (!n || len < n || from < 0 || to < 0)
            return integer(0);
        if (!to)
            to = len;
        else if (from >= to)
            return integer(0);
        if (to > len)
            to = len;
        int hits = 0;
        for (int i = from; i + n <= to;) {
            if (txtMatch(s, i, w, n)) {
                ++hits;
                i += n;
            } else {
                ++i;
            }
        }
        return integer(hits);
    }
    case M_replace: {
        const char *w = str(a);
        if (!*w)
            return base;
        Buffer buf{};
        buf.put(s);
        txtSwap(buf, w, str(b), false);
        return text(buf.b);
    }
    case M_to_upper: {
        Buffer buf{};
        for (auto p = s; *p; p++)
            buf.add(*p >= 'a' && *p <= 'z' ? *p - 32 : *p);
        return text(buf.b);
    }
    case M_to_lower: {
        Buffer buf{};
        for (auto p = s; *p; p++)
            buf.add(*p >= 'A' && *p <= 'Z' ? *p + 32 : *p);
        return text(buf.b);
    }
    case M_strip_edges: {
        bool left = args.count < 1 || truth(a);
        bool right = args.count < 2 || truth(b);
        int len = txtLen(s), beg = 0, end = len;
        if (left)
            while (beg < end && (unsigned char)s[beg] <= 32)
                ++beg;
        if (right)
            while (end > beg && (unsigned char)s[end - 1] <= 32)
                --end;
        return txtRange(s, beg, end);
    }
    case M_lstrip: {
        const char *set = str(a);
        int len = txtLen(s), beg = 0;
        while (beg < len && txtInSet(set, s[beg]))
            ++beg;
        return txtRange(s, beg, len);
    }
    case M_rstrip: {
        const char *set = str(a);
        int end = txtLen(s);
        while (end > 0 && txtInSet(set, s[end - 1]))
            --end;
        return txtRange(s, 0, end);
    }
    case M_to_int: {
        int v = 0;
        bool positive = true;
        for (const char *p = s; *p && *p != '.'; p++) {
            if (*p >= '0' && *p <= '9')
                v = v * 10 + (*p - '0');
            else if (!v && *p == '-')
                positive = !positive;
        }
        return integer(positive ? v : -v);
    }
    case M_to_float: {
        // Godot's built-in strtod: ' ', '\t' and '\n' are the only skipped
        // spaces, one dot, an optional e/E exponent; anything else stops the
        // parse, so "inf", "nan" and "0x10" are 0. The exponent is capped at
        // Godot's 511.
        const char *p = s;
        while (*p == ' ' || *p == '\t' || *p == '\n')
            ++p;
        bool negative = *p == '-';
        if (*p == '-' || *p == '+')
            ++p;
        float value = 0;
        int digits = 0, point = -1;
        for (;; ++p) {
            if (*p >= '0' && *p <= '9') {
                value = value * 10.f + (*p - '0');
                ++digits;
            } else if (*p == '.' && point < 0) {
                point = digits;
            } else {
                break;
            }
        }
        if (digits) {
            // fracExp mirrors Godot: decPt defaults to the whole mantissa, so
            // a number without a dot has no fraction exponent at all.
            int exp = point < 0 ? 0 : point - digits;
            if (*p == 'e' || *p == 'E') {
                const char *q = p + 1;
                bool down = false;
                if (*q == '-') {
                    down = true;
                    ++q;
                } else if (*q == '+') {
                    ++q;
                }
                if (*q >= '0' && *q <= '9') {
                    int read = 0;
                    while (*q >= '0' && *q <= '9') {
                        read = lo(511, read * 10 + (*q - '0'));
                        ++q;
                    }
                    p = q;
                    exp = down ? exp - read : exp + read;
                }
            }
            while (exp > 0) {
                value *= 10.f;
                --exp;
            }
            while (exp < 0) {
                value /= 10.f;
                ++exp;
            }
        }
        return number(negative ? -value : value);
    }
    case M_pad_zeros: {
        int end = 0;
        while (s[end] && s[end] != '.')
            ++end;
        int begin = 0;
        while (begin < end && (s[begin] < '0' || s[begin] > '9'))
            ++begin;
        int zeros = a.num() - (end - begin);
        if (!end || zeros <= 0)
            return base;
        Buffer buf{};
        for (int i = 0; i < begin; i++)
            buf.add(s[i]);
        while (zeros--)
            buf.add('0');
        buf.put(s + begin);
        return text(buf.b);
    }
    case M_repeat: {
        int n = a.num();
        if (n <= 0)
            return text(""); // Godot logs and answers "" without stopping
        Buffer buf{};
        for (int i = 0; i < n; i++)
            buf.put(s);
        return text(buf.b);
    }
    case M_reverse: {
        int len = txtLen(s);
        Buffer buf{};
        while (len)
            buf.add(s[--len]);
        return text(buf.b);
    }
    case M_split: {
        const char *d = str(a);
        int len = txtLen(s), dlen = txtLen(d);
        bool allowEmpty = args.count < 2 || truth(b);
        int maxsplit = args.count > 2 ? c.num() : 0;
        V out = array();
        if (!len) {
            if (allowEmpty)
                append(out, text(""));
            return out;
        }
        int from = 0;
        while (!error) {
            int end;
            if (!dlen) {
                end = from + 1; // Godot 4 splits per character
            } else {
                end = txtFind(s, len, d, dlen, from);
                if (end < 0)
                    end = len;
            }
            if (allowEmpty || end > from) {
                if (maxsplit > 0 && maxsplit == length(out)) {
                    append(out, txtRange(s, from, len));
                    break;
                }
                append(out, txtRange(s, from, end));
            }
            if (end == len)
                break;
            from = end + dlen;
        }
        return out;
    }
    case M_join: {
        Buffer buf{};
        int n = length(a);
        for (int i = 0; !error && i < n; i++) {
            if (i)
                buf.put(s);
            txtValue(buf, at(a, i));
        }
        return text(buf.b);
    }
    case M_get_slice: {
        const char *d = str(a);
        int len = txtLen(s), dlen = txtLen(d);
        int slice = args.count > 1 ? b.num() : 0;
        if (!len || !dlen || slice < 0)
            return text("");
        if (txtFind(s, len, d, dlen, 0) < 0)
            return base; // no delimiter: Godot hands back the whole string
        int pos = 0, prev = 0, i = 0;
        while (true) {
            pos = txtFind(s, len, d, dlen, pos);
            if (pos < 0)
                pos = len;
            if (slice == i)
                return txtRange(s, prev, pos);
            if (pos == len)
                break;
            pos += dlen;
            prev = pos;
            ++i;
        }
        return text("");
    }
    case M_get_slice_count: {
        const char *d = str(a);
        int len = txtLen(s), dlen = txtLen(d);
        if (!len || !dlen)
            return integer(0);
        int pos = 0, slices = 1;
        while ((pos = txtFind(s, len, d, dlen, pos)) >= 0) {
            pos += dlen;
            ++slices;
        }
        return integer(slices);
    }
    case M_is_valid_int: {
        int len = txtLen(s);
        if (!len)
            return boolean(false);
        int from = len != 1 && (s[0] == '+' || s[0] == '-') ? 1 : 0;
        for (int i = from; i < len; i++)
            if (s[i] < '0' || s[i] > '9')
                return boolean(false);
        return boolean(true);
    }
    case M_is_valid_float: {
        int len = txtLen(s);
        if (!len)
            return boolean(false);
        int from = s[0] == '+' || s[0] == '-' ? 1 : 0;
        bool exponent = false, period = false, sign = false, expValues = false,
             numbers = false;
        for (int i = from; i < len; i++) {
            char ch = s[i];
            if (ch >= '0' && ch <= '9') {
                if (exponent)
                    expValues = true;
                else
                    numbers = true;
            } else if (numbers && !exponent && (ch == 'e' || ch == 'E')) {
                exponent = true;
            } else if (!period && !exponent && ch == '.') {
                period = true;
            } else if ((ch == '-' || ch == '+') && exponent && !expValues && !sign) {
                sign = true;
            } else {
                return boolean(false);
            }
        }
        return boolean(numbers);
    }
    case M_format: {
        const char *ph = args.count > 1 ? str(b) : "{_}";
        if (a.t != ARRAY && a.t != DICT)
            return base; // Godot logs "Invalid type" and keeps the text
        bool hasUnder = false;
        for (const char *p = ph; *p; p++)
            if (*p == '_')
                hasUnder = true;
        Buffer buf{};
        buf.put(s);
        int n = length(a);
        if (a.t == DICT) {
            for (int i = 0; !error && i + 1 < n; i += 2) {
                Buffer key{};
                txtValue(key, at(a, i));
                Buffer target{};
                txtPlaceholder(target, ph, key.b);
                Buffer value{};
                txtValue(value, at(a, i + 1));
                txtSwap(buf, target.b, value.b, false);
            }
        } else {
            for (int i = 0; !error && i < n; i++) {
                Buffer value{};
                txtValue(value, at(a, i));
                if (hasUnder) {
                    Buffer target{}, index{};
                    index.digits(i);
                    txtPlaceholder(target, ph, index.b);
                    txtSwap(buf, target.b, value.b, false);
                } else {
                    txtSwap(buf, ph, value.b, true);
                }
            }
        }
        return text(buf.b);
    }
    default:
        fail(32);
        return {};
    }
}
#endif
