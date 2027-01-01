// Array and Dictionary methods of the APP1 profiles. Included by runtime.h
// inside namespace app, after values.h. Called from the default branch of
// builtin() when the receiver is an Array or a Dictionary; every case is an
// M_ name of LIST_METHODS (ir.py).
//
// Semantics measured against Godot 4.8 (docs plus a headless oracle):
// - sort()/sort_custom() run a stable insertion sort. Godot's introsort is
//   documented as unstable, but it also falls back to insertion sort for
//   small inputs, so measured results with ties match this exactly; only
//   large arrays could reorder ties differently.
// - Numbers compare across int and float, strings byte by byte
//   (case-sensitive: "Apple" < "apple"), bools among themselves and Vector2s
//   lexicographically. Sorting also places every number before any string.
//   Any other mixed pair is unordered: such groups keep their positions here,
//   while Godot's unstable introsort scrambles them arbitrarily (measured:
//   ["z", 1.5, "a"] -> ["a", "z", 1.5] but [true, "a"] untouched), so exact
//   mixed-family order beyond numbers-then-strings is unspecified. max()/min()
//   are stricter and answer null unless every element belongs to one family
//   ("not all elements can be compared").
// - find() keeps Godot's quirk of answering -1 for any negative from; only
//   rfind() counts a negative from from the end.
// - Out-of-range reads behave like Godot: back/front/pop_at/remove_at/
//   insert report the problem (in Godot's log) but leave the app running,
//   so they answer null here without failing. insert() itself returns the
//   Error constant (0 ok, 31 out of range) like the Godot method.
#if WITH_LISTS
// -1 left before right, 1 after, 0 equal, 2 incomparable. Only pairs inside
// one family are ordered: int and float numerically, strings byte by byte,
// bools among themselves, Vector2s lexicographically.
int listsFamily(const V &left, const V &right) {
    if ((left.t == INT || left.t == REAL) && (right.t == INT || right.t == REAL)) {
        float x = left.real(), y = right.real();
        return x < y ? -1 : x > y ? 1 : 0;
    }
    if (left.t == STR && right.t == STR) {
        const unsigned char *a = (const unsigned char *)str(left),
                            *b = (const unsigned char *)str(right);
        while (*a && *a == *b) {
            ++a;
            ++b;
        }
        return *a < *b ? -1 : *a > *b ? 1 : 0;
    }
    if (left.t == BOOL && right.t == BOOL)
        return left.i < right.i ? -1 : left.i > right.i;
    if (left.vector() && right.vector())
        return left.x < right.x ? -1 : left.x > right.x ? 1
               : left.y < right.y ? -1 : left.y > right.y;
    return 2;
}
// The sort() order: the family order above, plus Godot's rule of placing
// every number before any string (measured with [2, "b", 1, "a"]).
int listsCompare(const V &left, const V &right) {
    int family = listsFamily(left, right);
    if (family != 2)
        return family;
    if ((left.t == INT || left.t == REAL) && right.t == STR)
        return -1;
    if (left.t == STR && (right.t == INT || right.t == REAL))
        return 1;
    return 2;
}
// Godot's containers look entries up by hash: the type must match exactly
// ([2].has(2.0) is false), unlike the numeric == operator that equal()
// implements. Same rule as the `in` operator and the d[key] access (values.h).
bool listsSame(const V &a, const V &b) { return keyEqual(a, b); }
// A callable arrives either as a lambda closure (a FUNCTION list holding the
// method key plus an optional capture, with the owner node in .y) or as a
// named method of a node ({CALLABLE, node, key}), the two shapes connect()
// also uses. Builtins that predate this header (filter, any) still only
// accept lambdas.
V listsInvoke(V fn, const V &first, const V &second, int count) {
    if (fn.t == FUNCTION) {
        V owner = node(int(fn.y));
        int key = at(fn, 0).i;
        if (length(fn) == 2)
            return count == 2 ? invoke(owner, key, {at(fn, 1), first, second})
                              : invoke(owner, key, {at(fn, 1), first});
        return count == 2 ? invoke(owner, key, {first, second})
                          : invoke(owner, key, {first});
    }
    if (fn.t == CALLABLE)
        return count == 2 ? invoke(node(fn.i), int(fn.x), {first, second})
                          : invoke(node(fn.i), int(fn.x), {first});
    fail(33);
    return {};
}
V listsCall(V base, int method, const Args &args) {
    V a = args.a[0], b = args.a[1];
    switch (method) {
    case M_map: {
        if (base.t != ARRAY) {
            fail(32);
            return {};
        }
        V out = array();
        for (int i = 0; !error && i < length(base); i++) {
            V item = at(base, i);
            append(out, listsInvoke(a, item, {}, 1));
        }
        return out;
    }
    case M_reduce: {
        if (base.t != ARRAY) {
            fail(32);
            return {};
        }
        // Godot: a null accumulator (the default) means the first element
        // seeds it; every other accumulator walks the whole array.
        V accum = args.count > 1 ? b : V{};
        bool seeded = args.count > 1 && b.t != NIL;
        for (int i = 0; !error && i < length(base); i++) {
            V item = at(base, i);
            if (!seeded) {
                accum = item;
                seeded = true;
                continue;
            }
            accum = listsInvoke(a, accum, item, 2);
        }
        return accum;
    }
    case M_sort:
    case M_sort_custom: {
        if (base.t != ARRAY) {
            fail(32);
            return {};
        }
        for (int i = 1; !error && i < length(base); i++) {
            V item = at(base, i);
            int j = i;
            while (j > 0 && !error) {
                V previous = at(base, j - 1);
                bool less = method == M_sort ? listsCompare(item, previous) < 0
                                             : truth(listsInvoke(a, item, previous, 2));
                if (!less)
                    break;
                setAt(base, j, previous);
                --j;
            }
            setAt(base, j, item);
        }
        break;
    }
    case M_find:
    case M_rfind: {
        if (base.t != ARRAY) {
            fail(32);
            return {};
        }
        int n = length(base);
        int from = args.count > 1 ? b.num() : method == M_rfind ? -1 : 0;
        if (method == M_find) {
            // Godot quirk: find() answers -1 for any negative from; only
            // rfind() counts it from the end.
            if (from < 0)
                return integer(-1);
            for (int i = from; i < n; i++)
                if (listsSame(at(base, i), a))
                    return integer(i);
            return integer(-1);
        }
        if (from < 0)
            from += n;
        if (from < 0 || from >= n)
            from = n - 1;
        for (int i = from; i >= 0; i--)
            if (listsSame(at(base, i), a))
                return integer(i);
        return integer(-1);
    }
    case M_has: {
        // Dictionary.has looks up keys; Array.has looks up values.
        int step = base.t == DICT ? 2 : 1;
        for (int i = 0; i < length(base); i += step)
            if (listsSame(a, at(base, i)))
                return boolean(true);
        return boolean(false);
    }
    case M_max:
    case M_min: {
        if (base.t != ARRAY) {
            fail(32);
            return {};
        }
        int n = length(base);
        if (!n)
            return {};
        V best = at(base, 0);
        for (int i = 1; i < n; i++) {
            V item = at(base, i);
            int order = listsFamily(item, best);
            if (order == 2)
                return {};
            if (order == (method == M_max ? 1 : -1))
                best = item;
        }
        return best;
    }
    case M_sum: {
        if (base.t != ARRAY) {
            fail(32);
            return {};
        }
        int n = length(base);
        if (!n)
            return {}; // Godot 4.8 has no Array.sum; the empty answer is ours
        int whole = 0;
        float fraction = 0;
        bool real = false;
        for (int i = 0; i < n; i++) {
            V item = at(base, i);
            if (item.t == REAL) {
                real = true;
                fraction += item.x;
            } else if (item.t == INT) {
                whole += item.i;
            } else {
                fail(17);
                return {};
            }
        }
        return real ? number(fraction + whole) : integer(whole);
    }
    case M_back:
    case M_front: {
        if (base.t != ARRAY) {
            fail(32);
            return {};
        }
        int n = length(base);
        return n ? at(base, method == M_back ? n - 1 : 0) : V{};
    }
    case M_pop_front: {
        if (base.t != ARRAY) {
            fail(32);
            return {};
        }
        auto &l = list(base);
        if (!l.count)
            return {};
        V first = heap[bank][l.offset];
        --l.count;
        for (int i = 0; i < l.count; i++)
            heap[bank][l.offset + i] = heap[bank][l.offset + i + 1];
        return first;
    }
    case M_pop_at: {
        if (base.t != ARRAY) {
            fail(32);
            return {};
        }
        auto &l = list(base);
        int i = a.num();
        if (i < 0)
            i += l.count;
        if (i < 0 || i >= l.count)
            return {};
        V item = heap[bank][l.offset + i];
        --l.count;
        for (; i < l.count; i++)
            heap[bank][l.offset + i] = heap[bank][l.offset + i + 1];
        return item;
    }
    case M_insert: {
        if (base.t != ARRAY) {
            fail(32);
            return {};
        }
        auto &l = list(base);
        int i = a.num();
        if (i < 0)
            i += l.count;
        if (i < 0 || i > l.count)
            return integer(31); // ERR_INVALID_PARAMETER, untouched like Godot
        int end = l.count;
        append(base, b);
        for (int j = end; j > i; j--)
            heap[bank][l.offset + j] = heap[bank][l.offset + j - 1];
        heap[bank][l.offset + i] = b;
        return integer(0);
    }
    case M_remove_at: {
        if (base.t != ARRAY) {
            fail(32);
            return {};
        }
        auto &l = list(base);
        int i = a.num();
        if (i < 0)
            i += l.count;
        if (i < 0 || i >= l.count)
            break; // Godot logs the range error and leaves the array as is
        --l.count;
        for (; i < l.count; i++)
            heap[bank][l.offset + i] = heap[bank][l.offset + i + 1];
        break;
    }
    case M_fill: {
        if (base.t != ARRAY) {
            fail(32);
            return {};
        }
        auto &l = list(base);
        for (int i = 0; i < l.count; i++)
            heap[bank][l.offset + i] = a;
        break;
    }
    case M_reverse: {
        if (base.t != ARRAY) {
            fail(32);
            return {};
        }
        auto &l = list(base);
        for (int i = 0, j = l.count - 1; i < j; i++, j--) {
            V item = heap[bank][l.offset + i];
            heap[bank][l.offset + i] = heap[bank][l.offset + j];
            heap[bank][l.offset + j] = item;
        }
        break;
    }
    case M_pick_random:
        if (base.t != ARRAY) {
            fail(32);
            return {};
        }
        return length(base) ? at(base, pick(length(base))) : V{};
    case M_keys:
    case M_values: {
        if (base.t != DICT) {
            fail(32);
            return {};
        }
        V out = array();
        for (int i = method == M_values; i < length(base); i += 2)
            append(out, at(base, i));
        return out;
    }
    case M_find_key:
        if (base.t != DICT) {
            fail(32);
            return {};
        }
        for (int i = 1; i < length(base); i += 2)
            if (listsSame(a, at(base, i)))
                return at(base, i - 1);
        return {};
    case M_get_or_add: {
        if (base.t != DICT) {
            fail(32);
            return {};
        }
        for (int i = 0; i + 1 < length(base); i += 2)
            if (listsSame(a, at(base, i)))
                return at(base, i + 1);
        append(base, a);
        append(base, b);
        return b;
    }
    case M_merge: {
        if (base.t != DICT || a.t != DICT) {
            fail(32);
            return {};
        }
        if (base.i == a.i)
            break; // merging a dictionary with itself changes nothing
        bool overwrite = args.count > 1 && truth(b);
        for (int i = 0; !error && i + 1 < length(a); i += 2) {
            V key = at(a, i), value = at(a, i + 1);
            int found = -1;
            for (int j = 0; j + 1 < length(base); j += 2)
                if (listsSame(key, at(base, j))) {
                    found = j;
                    break;
                }
            if (found < 0) {
                append(base, key);
                append(base, value);
            } else if (overwrite) {
                setAt(base, found + 1, value);
            }
        }
        break;
    }
    case M_has_all: {
        if (base.t != DICT || a.t != ARRAY) {
            fail(32);
            return {};
        }
        for (int i = 0; !error && i < length(a); i++) {
            V key = at(a, i);
            bool found = false;
            for (int j = 0; j + 1 < length(base); j += 2)
                if (listsSame(key, at(base, j))) {
                    found = true;
                    break;
                }
            if (!found)
                return boolean(false);
        }
        return boolean(true);
    }
    default:
        fail(32);
        return {};
    }
    return {};
}
#endif
