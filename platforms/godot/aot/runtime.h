#if WITH_SPACE
#include "transform.h"
#endif
#include "values.h"
V rectangle(V position, V size) {
    V rect = array(RECTANGLE);
    append(rect, position);
    append(rect, size);
    return rect;
}
V rectangle(float x = 0, float y = 0, float w = 0, float h = 0) {
    return rectangle(vec(x, y), vec(w, h));
}
const Def &def(int id) {
    return defs[nodes[id].def];
}
V invoke(const V &target, int key, const Args &args) {
    if (error)
        return {};
    int id = idOf(target);
    if (!id || !nodes[id].script)
        return {};
    if (callDepth >= 16 || --budget <= 0) {
        fail(19);
        return {};
    }
    ++callDepth;
    V ret = dispatch(id, key, args.a, args.count);
    --callDepth;
    return ret;
}
void connect(int src, int signal, int dst, int method) {
    if (!src || !dst || linkCount >= MAX_LINKS) {
        fail(20);
        return;
    }
    links[linkCount++] = {src, signal, dst, method};
}
void emit(int src, int signal, const Args &args) {
    int end = linkCount;
    for (int i = 0; i < end; i++) {
        Link l = links[i];
        if (l.from == src && l.event == signal)
            invoke(node(l.to), l.method, args);
    }
}
#if WITH_SPACE
// Probe and rigid-body slots are sparse in large scenes. Keep iteration in
// ascending slot order, including the indices above 63 and across reuse.
template<int Count> struct SlotSet {
    unsigned words[(Count + 31) / 32];
    void set(int id, bool present) {
        unsigned mask = 1u << (id % 32);
        auto &word = words[id / 32];
        word = present ? word | mask : word & ~mask;
    }
    bool has(int id) const { return words[id / 32] & (1u << (id % 32)); }
    // Read the current word again after a callback: a script can start an
    // animation on a later slot in this same word, or recycle that slot.
    int next(int from, int end) const {
        if (from > end) return end + 1;
        int w = from / 32;
        unsigned bits = words[w] & (~0u << (from % 32));
        while (!bits && w < end / 32) bits = words[++w];
        return bits ? w * 32 + __builtin_ctz(bits) : end + 1;
    }
    template<class Fn> void each(Fn visit) const {
        for (int w = 0; w < (Count + 31) / 32; ++w)
            for (unsigned bits = words[w]; bits; bits &= bits - 1)
                visit(w * 32 + __builtin_ctz(bits));
    }
};
SlotSet<MAX_NODES + 1> castSlots;
SlotSet<MAX_NODES + 1> tickSlots[2];
void scheduleScript(int id, int script) {
    tickSlots[0].set(id, scriptTicks[script] & 1);
    tickSlots[1].set(id, scriptTicks[script] & 2);
}
void scheduleAnimation(int id) {
    tickSlots[bool(def(id).animationPhysics)].set(id, true);
}
V newScript(int);
V spatialCall(V, int, const Args &);
V rotate(V, V);
void openWorld();
#if WITH_COMPOSITION
void activateBranch(int);
void forgetSpatial(int);
#endif
extern int bodyFor[MAX_NODES + 1];
void requestBodySync(int id);
extern bool hits[MAX_NODES + 1];
#if WITH_POOL
void addInstance(int);
#endif
void removeInstance(int);
bool hasScript(V v, int s) {
    return v.t == OBJECT && nodes[idOf(v)].script == s;
}
bool hasType(V v, int k) {
    if (v.t != OBJECT)
        return false;
    int type = def(idOf(v)).kind;
#if WITH_CHECKBOX
    if (type == K_CheckBox && k == K_Button)
        return true;
#endif
#if WITH_VEHICLES
    if (type == K_VehicleBody3D && k == K_RigidBody3D)
        return true;
#endif
    return type == k || k == K_Node || (k == K_Node3D && type >= K_Node3D);
}
#endif
#if WITH_PROGRESS_BAR
bool isBar(int kind) {
#if WITH_TEXTURE_PROGRESS
    if (kind == K_TextureProgressBar)
        return true;
#endif
    return kind == K_ProgressBar;
}
#endif
#include "screen_input.h"
V read(const V &base, int p) {
#if WITH_ENUM_KEYS
    if (base.t == ENUM_KEYS) {
        for (const auto &entry : enumKeys)
            if (entry.script == base.i && entry.group == int(base.x) && entry.key == p)
                return integer(entry.value);
        fail(95);
        return {};
    }
#endif
#if INPUT_HOOK
    if (base.t == SCREEN_TOUCH || base.t == SCREEN_DRAG) {
        if (p == P_position) return vec(base.x, base.y);
        if (p == P_index) return integer(base.i >> 1);
        if (p == P_pressed) return boolean(base.i & 1);
    }
#endif
#if WITH_LAYOUT
    if (base.t == RECTANGLE) {
        V pos = at(base, 0), extent = at(base, 1);
        if (p == P_position)
            return pos;
        if (p == P_size)
            return extent;
        if (p == P_end)
            return vec(pos.x + extent.x, pos.y + extent.y);
        fail(89);
        return {};
    }
#endif
#if WITH_SPACE
    if (base.t == VEC3) {
        if (p == P_x)
            return number(base.x);
        if (p == P_y)
            return number(base.y);
        if (p == P_z)
            return number(base.z);
    }
    if (base.t == TRANSFORM) {
        if (p == P_origin)
            return vec3(base.x, base.y, base.z);
        if (p == P_basis)
#if WITH_BASIS
            return {BASIS, base.i, base.rx, base.ry, base.rz};
#else
            return {BASIS, base.i};
#endif
    }
    if (base.t == BASIS) {
        V axis = vec3(p == P_x, p == P_y, p == P_z);
#if WITH_BASIS
        return composeBasis(base, axis);
#else
        return rotate(axis, nodes[base.i].v[P_rotation]);
#endif
    }
#endif
    if (base.vector()) {
        if (p == P_x || p == P_y) {
            float x = p == P_x ? base.x : base.y;
            return base.t == VEC ? number(x) : integer(int(x));
        }
        if (p == P_size)
            return base;
    }
    if (base.t == EVENT) {
        if (p == P_pressed)
            return boolean(true);
        if (p == P_button_index)
            return integer(base.i);
    }
    int id = idOf(base);
#if WITH_CANVAS_TRANSFORM
    if (p == P_global_position && nodes[id].v[P_position].vector())
        return canvasPosition(id);
    if (p == P_pivot_offset && !nodes[id].v[p].t) return vec();
#endif
#if WITH_SPACE
#if WITH_BASIS
    if (p == P_global_position || p == P_transform || p == P_global_transform) {
        V t = transformAt(id, p != P_transform);
        return p == P_global_position ? vec3(t.x, t.y, t.z) : t;
    }
#else
    if (p == P_transform || p == P_global_transform) {
        V v = nodes[id].v[P_position];
        v.t = TRANSFORM;
        v.i = id;
        return v;
    }
#endif
    if (p == P_global_position)
        return nodes[id].v[P_position];
#endif
#if WITH_ENUM_KEYS
    for (const auto &entry : enumKeys)
        if (entry.script == nodes[id].script && entry.group == p)
            return {ENUM_KEYS, entry.script, float(p)};
#endif
    if (int fn = getter(nodes[id].script, p))
        return invoke(base, fn, {});
#if WITH_PROGRESS_BAR
    if (p == P_ratio && isBar(def(id).kind)) {
        auto &v = nodes[id].v;
        float low = v[P_min_value].real(), high = v[P_max_value].real();
        float t = high > low ? (v[P_value].real() - low) / (high - low) : 0;
        return number(t < 0 ? 0 : t > 1 ? 1 : t);
    }
#endif
    V x = nodes[id].v[p];
    if (!x.t)
        if (int key = propertyKey(p))
            return {CALLABLE, id, float(key)};
    return x;
}
#if WITH_TOUCH_BUTTONS
#include "touch_button.h"
#endif
int pressed, pressGen, hover, hoverGen;
bool held(int id) {
    return id == pressed && nodes[id].gen == pressGen;
}
bool hovered(int id) {
    return id == hover && nodes[id].gen == hoverGen;
}
bool textButton(int kind) {
#if WITH_CHECKBOX
    if (kind == K_CheckBox)
        return true;
#endif
    return kind == K_Button;
}
int drawMode(int id) {
    auto &v = nodes[id].v;
    if (truth(v[P_disabled]))
        return 3;
    bool on = truth(v[P_button_pressed]);
    if (held(id) && hovered(id)) {
        if (truth(v[P_toggle_mode]) && v[P_action_mode].num())
            return on ? 0 : 1;
        return on ? 1 : 0;
    }
    return hovered(id) ? (on ? 4 : 2) : (on ? 1 : 0);
}
void endPress(int id) {
    pressed = 0;
    if (!truth(nodes[id].v[P_toggle_mode]))
        nodes[id].v[P_button_pressed] = boolean(false);
    emit(id, S_button_up, {});
}
void write(const V &base, int p, V v, bool notify = true) {
    int id = idOf(base);
    if (!id)
        return;
#if WITH_CANVAS_TRANSFORM
    if (p == P_global_position && v.vector()) {
        v = binary(Sub, v, canvasPosition(nodes[id].parent));
        p = P_position;
    }
#endif
#if WITH_SPACE
    if (p == P_position || p == P_rotation || p == P_transform)
        requestBodySync(id);
    if (p == P_disabled)
        requestBodySync(nodes[id].parent);
    if (p == P_enabled && !truth(v) && truth(nodes[id].v[p]) &&
        (def(id).kind == K_RayCast3D || def(id).kind == K_ShapeCast3D))
        hits[id] = false;
#if WITH_BASIS
    if (p == P_top_level && truth(v) && !truth(nodes[id].v[P_top_level])) {
        requestBodySync(id);
        V t = transformAt(id, true);
        nodes[id].v[P_position] = vec3(t.x, t.y, t.z);
        nodes[id].v[P_rotation] = vec3(t.rx, t.ry, t.rz);
#if WITH_ACTOR_MATH
        nodes[id].v[P_uniform_scale] = number(basisScale(t));
#endif
    }
#endif
    if (p == P_transform && v.t == TRANSFORM) {
#if WITH_BASIS
        nodes[id].v[P_rotation] = vec3(v.rx, v.ry, v.rz);
#if WITH_ACTOR_MATH
        nodes[id].v[P_uniform_scale] = number(basisScale(v));
#endif
#endif
        p = P_position;
        v = vec3(v.x, v.y, v.z);
    }
#endif
    if (int fn = setter(nodes[id].script, p)) {
        invoke(base, fn, {v});
        return;
    }
    bool range = def(id).kind == K_HSlider;
#if WITH_PROGRESS_BAR
    if (isBar(def(id).kind)) {
        range = true;
        if (p == P_fill_mode && (v.num() < 0 || v.num() > 3)) {
            fail(91);
            return;
        }
        if (p == P_ratio) {
            auto &props = nodes[id].v;
            float low = props[P_min_value].real(), high = props[P_max_value].real();
            v = number(low + (high - low) * v.real());
            p = P_value;
        }
    }
#endif
    if (p == P_value && range) {
        auto &props = nodes[id].v;
        float min = props[P_min_value].real(), max = props[P_max_value].real(), step = props[P_step].real();
        float x = v.real();
        if (step > 0)
            x = min + roundToInt((x - min) / step) * step;
        v = number(x < min ? min : (x > max ? max : x));
    }
    auto &old = nodes[id].v[p];
    if (equal(old, v))
        return;
    old = v;
    changed = true;
#if WITH_BUTTON_GROUPS
    if (p == P_button_pressed && truth(v) && nodes[id].inside) {
        int group = buttonGroup[nodes[id].def];
        if (group) {
            for (int other = 1; other <= high; ++other)
                if (other != id && nodes[other].inside && buttonGroup[nodes[other].def] == group &&
                    truth(nodes[other].v[P_button_pressed]))
                    write(node(other), P_button_pressed, boolean(false), notify);
        }
    }
#endif
#if WITH_TOUCH_BUTTONS
    if (p == P_visible && !truth(v)) releaseTouchBranch(id);
#endif
#if WITH_NINE_PATCH
    if (p >= P_patch_margin_left && p <= P_texture && def(id).kind == K_NinePatchRect) {
        nodes[id].patchDirty = true;
        if (p <= P_patch_margin_bottom)
            needsSort = true;
    }
#endif
#if WITH_LAYOUT
    if (p == P_size || p == P_visible || p == P_text ||
#if WITH_TEXTURE_RECTS
        p == P_expand_mode ||
#endif
#if WITH_FLOW
        p == P_autowrap_mode ||
#endif
        p == P_columns || p == P_custom_minimum_size || p == P_size_flags_horizontal ||
        p == P_size_flags_vertical || p == P_size_flags_stretch_ratio)
        needsSort = true;
#endif
    if (p == P_disabled && truth(v) && held(id))
        endPress(id);
    if (notify && p == P_button_pressed && truth(nodes[id].v[P_toggle_mode]) && nodes[id].inside)
        emit(id, S_toggled, {v});
    if (notify && p == P_value && nodes[id].inside)
        emit(id, S_value_changed, {v});
}
void setField(V &base, int p, V value) {
#if WITH_LAYOUT
    if (base.t == RECTANGLE && (p == P_position || p == P_size || p == P_end)) {
        V pos = at(base, 0), extent = at(base, 1);
        if (p == P_end)
            value = vec(value.x - pos.x, value.y - pos.y);
        base = p == P_position ? rectangle(value, extent) : rectangle(pos, value);
        return;
    }
#endif
#if WITH_SPACE
    if (base.t == TRANSFORM && p == P_origin) {
        base.x = value.x;
        base.y = value.y;
        base.z = value.z;
#if WITH_BASIS
    } else if (base.t == TRANSFORM && p == P_basis && value.t == BASIS) {
        base.i = value.i;
        base.rx = value.x;
        base.ry = value.y;
        base.rz = value.z;
#endif
    } else
#endif
    if (base.t == VEC3 || base.vector()) {
        if (p == P_x)
            base.x = value.real();
        else if (p == P_y)
            base.y = value.real();
#if WITH_SPACE
        else if (p == P_z)
            base.z = value.real();
#endif
        else
            fail(66);
    } else
        write(base, p, value);
}
void unlink(int id) {
    Node &n = nodes[id];
    if (!n.parent)
        return;
    Node &p = nodes[n.parent];
#if WITH_SPACE
    requestBodySync(n.parent);
#endif
    if (n.prev)
        nodes[n.prev].next = n.next;
    else
        p.first = n.next;
    if (n.next)
        nodes[n.next].prev = n.prev;
    else
        p.last = n.prev;
    n.parent = n.prev = n.next = 0;
#if WITH_LAYOUT
    needsSort = true;
#endif
}
void link(int parent, int id, bool front = false) {
    if (!parent || !id) {
        fail(21);
        return;
    }
    for (int p = parent; p; p = nodes[p].parent)
        if (p == id) {
            fail(22);
            return;
        }
    unlink(id);
    Node &n = nodes[id];
    Node &p = nodes[parent];
    n.parent = parent;
#if WITH_SPACE
    requestBodySync(parent);
#endif
#if WITH_LAYOUT
    needsSort = true;
#endif
    if (front) {
        n.next = p.first;
        if (n.next)
            nodes[n.next].prev = id;
        else
            p.last = id;
        p.first = id;
    } else {
        n.prev = p.last;
        if (n.prev)
            nodes[n.prev].next = id;
        else
            p.first = id;
        p.last = id;
    }
    changed = true;
}
int create(int type, int script, int parent) {
    if (error)
        return 0;
    int id = 1;
    while (id <= high && nodes[id].def)
        ++id;
    if (id > MAX_NODES) {
        fail(23);
        return 0;
    }
    high = hi(high, id);
    Node &n = nodes[id];
    n = {};
#if WITH_SPACE
    bodyFor[id] = -1;
    hits[id] = false;
    auto kind = defs[type].kind;
    scheduleScript(id, script);
    castSlots.set(id, kind == K_RayCast3D || kind == K_ShapeCast3D);
#endif
    n.gen = ++generation;
    n.def = type;
    n.script = script;
#if WITH_TOUCH_BUTTONS
    if (touchIndex[type]) touchIds[touchCount++] = id;
#endif
#if WITH_SPACE
    if (kind == K_Timer)
        scheduleAnimation(id);
#endif
    n.v[P_visible] = boolean(true);
#if WITH_MODULATION
#if WITH_SPACE
    // Canvas modulation is not a Node3D property. Avoid allocating two
    // sparse fields for every body, mesh, emitter and collision shape.
    if (kind < K_Node3D)
#endif
        n.v[P_modulate] = n.v[P_self_modulate] = rgba8(0xffffffffu);
#endif
#if WITH_LAMPS
    if (lampSlots[type]) {
        const int slot = lampSlots[type] - 1;
        n.v[P_light_energy] = number(lampDefaults[slot]);
        n.v[P_shadow_enabled] = boolean(lampShadows & (1u << slot));
    }
#endif
    n.v[P_position] = n.v[P_size] = vec();
    if (parent)
        link(parent, id);
    if (script)
        invoke(node(id), H_init, {});
    return id;
}
bool nameMatches(int id, const char *p, const char *end) {
    const char *s = str(nodes[id].v[P_name]);
    while (p != end && *s && *p == *s) {
        ++p;
        ++s;
    }
    return p == end && !*s;
}
#if WITH_UNIQUE_NAMES
// Only touch node records for names marked unique. These bits refer to
// live instance slots, not shared scene prototypes or interned strings.
unsigned uniqueNodes[MAX_NODES / 32 + 1];
int uniqueChild(int id, const char *p, const char *end) {
    int fallback = 0;
    for (int w = 0; w <= high / 32; ++w) {
        for (unsigned bits = uniqueNodes[w]; bits; bits &= bits - 1) {
            int k = w * 32 + __builtin_ctz(bits);
            const Node &n = nodes[k];
            // queue_free is deferred. The name stays valid until destroy().
            if ((n.owner != id && n.owner != nodes[id].owner) ||
                !nameMatches(k, p, end))
                continue;
            if (n.owner == id) return k;
            fallback = k;
        }
    }
    return fallback;
}
#endif
int find(int id, const char *path, bool required = true) {
    while (*path && id) {
        const char *end = path;
        while (*end && *end != '/')
            ++end;
        if (end == path + 1 && *path == '.') {
        } else if (end == path + 2 && path[0] == '.' && path[1] == '.')
            id = nodes[id].parent;
        else if (*path == '%') {
#if WITH_UNIQUE_NAMES
            id = uniqueChild(id, path + 1, end);
#else
            id = 0;
#endif
            if (!id) {
                if (required) fail(24);
                return 0;
            }
        } else {
            int k = nodes[id].first;
            while (k && !nameMatches(k, path, end))
                k = nodes[k].next;
            id = k;
        }
        path = *end ? end + 1 : end;
    }
    if (!id && required)
        fail(25);
    return id;
}
void ready(int id) {
    auto &n = nodes[id];
    if (!id || n.inside)
        return;
    n.inside = true;
#if WITH_POOL
    addInstance(id);
#endif
    for (int ch = n.first; ch; ch = nodes[ch].next)
        ready(ch);
    if (def(id).autostart)
        n.v[P_time_left] = n.v[P_wait_time];
    if (n.script) {
        invoke(node(id), H_onready, {});
        invoke(node(id), H_ready, {});
    }
}
void destroy(int id) {
#if WITH_TOUCH_BUTTONS
    if (touchIndex[nodes[id].def]) forgetTouch(id);
#endif
#if WITH_UNIQUE_NAMES
    uniqueNodes[id / 32] &= ~(1u << (id % 32));
#endif
#if WITH_SPACE
    castSlots.set(id, false);
    scheduleScript(id, 0);
#if WITH_COMPOSITION
    forgetSpatial(id);
#endif
    removeInstance(id);
#endif
    unlink(id);
    while (nodes[id].first)
        destroy(nodes[id].first);
#if WITH_SPARSE_FIELDS
    nodes[id].v.release();
#endif
    nodes[id] = {};
}
void flush() {
    for (int i = 1; i <= high; i++)
        if (nodes[i].queued) {
            destroy(i);
            changed = true;
        }
    int j = 0;
    for (int i = 0; i < linkCount; i++)
        if (nodes[links[i].from].def && nodes[links[i].to].def)
            links[j++] = links[i];
    linkCount = j;
    while (high && !nodes[high].def)
        --high;
}
void change(int scene) {
    if (root) {
        nodes[root].queued = true;
        flush();
    }
#if WITH_ACTION_INPUT || WITH_ACTION_EDGES
    if (root) for (auto &state : actionState) state = {};
#endif
    root = instantiate(scene);
#if WITH_COMPOSITION
    if (root) link(viewportRoot, root);
#endif
    nextScene = 0;
#if WITH_SPACE
    if (!error)
        openWorld();
#endif
#if WITH_LAYOUT
    needsSort = true;
#endif
    ready(root);
    changed = true;
}
bool touchZone(const Pad &pad) {
#if WITH_CONTACTS
    for (const auto &p : fingers)
        if (p.down && !p.handled && p.x >= pad.x - pad.w && p.x < pad.x + pad.w &&
            p.y >= pad.y - pad.h && p.y < pad.y + pad.h)
            return true;
#endif
    return false;
}
// APP1 currently provides one small persistent record per package. Keep the
// user:// filename with the payload so another path never reads that record.
V readFile(V path) {
    const char *a = screen->storage, *p = str(path);
    while (*p && *a == *p) {
        a++;
        p++;
    }
    if (*p || *a != '\n')
        return {};
    return text(a + 1);
}
#if WITH_LAYOUT

void setOutside(int id) {
    nodes[id].inside = false;
#if WITH_COMPOSITION
    forgetSpatial(id);
    removeInstance(id);
#endif
#if WITH_TOUCH_BUTTONS
    // Leaving the tree cancels the contact without emitting released.
    cancelTouch(id);
#endif
#if WITH_UNIQUE_NAMES
    int ancestor = nodes[id].parent;
    while (ancestor && ancestor != nodes[id].owner)
        ancestor = nodes[ancestor].parent;
    if (!ancestor) {
        nodes[id].owner = 0;
        uniqueNodes[id / 32] &= ~(1u << (id % 32));
    }
#endif
    for (int ch = nodes[id].first; ch; ch = nodes[ch].next)
        setOutside(ch);
}
#endif
static float vectorRoot(float square) {
#ifdef __riscv
    float result;
    asm("fsqrt.s %0,%1" : "=f"(result) : "f"(square));
    return result;
#else
    return __builtin_sqrtf(square);
#endif
}

V fileError, parsed;
V builtin(const V &receiver, int method, const Args &args) {
    V base = receiver;
    V a = args.a[0], b = args.a[1], c = args.a[2];
    if (error)
        return {};
#if WITH_SPACE
    if (base.t == OBJECT && (method == M_play || method == M_stop)) {
        int id = idOf(base);
        if (def(id).kind == K_AudioStreamPlayer || def(id).kind == K_AudioStreamPlayer3D) {
            nodes[id].v[P_playing] = boolean(method == M_play);
            return {};
        }
    }
#endif
    switch (method) {
#if WITH_VALIDITY
    case M_is_instance_valid:
        return boolean(validNode(a) || a.t == RAY_QUERY || a.t == WORLD_3D || a.t == DIRECT_SPACE);
#endif
#if WITH_ZERO_TEST
    case M_is_zero_approx:
        if (args.count)
            return boolean(__builtin_fabsf(a.real()) < .00001f);
        return boolean(__builtin_fabsf(base.x) < .00001f && __builtin_fabsf(base.y) < .00001f
#if WITH_SPACE
            && (base.t != VEC3 || __builtin_fabsf(base.z) < .00001f)
#endif
        );
#endif
#if WITH_LAYOUT
#include "controls.inc"
#endif
    case M_get_node:
    case M_get_node_or_null:
    case M_has_node: {
        const char *path = str(a);
        int id = find(*path ? idOf(base) : 0, path, method == M_get_node);
        return method == M_has_node ? boolean(id != 0) : node(id);
    }
    case M_get_parent:
        return node(nodes[idOf(base)].parent);
    case M_get_child_count: {
        int count = 0;
        for (int k = nodes[idOf(base)].first; k; k = nodes[k].next)
            ++count;
        return integer(count);
    }
    case M_is_ancestor_of: {
        int ancestor = idOf(base);
        for (int k = validNode(a) ? nodes[a.i].parent : 0; k; k = nodes[k].parent)
            if (k == ancestor) return boolean(true);
        return boolean(false);
    }
    case M_is_inside_tree:
        return boolean(nodes[idOf(base)].inside);
    case M_is_queued_for_deletion:
        return boolean(nodes[idOf(base)].queued);
    case M_get_child: {
        auto &p = nodes[idOf(base)];
        int idx = a.num();
        int k = idx < 0 ? p.last : p.first;
        while (k && idx > 0) {
            k = nodes[k].next;
            --idx;
        }
        while (k && idx < -1) {
            k = nodes[k].prev;
            ++idx;
        }
        if (!k)
            fail(26);
        return node(k);
    }
    case M_get_children: {
        V result = array();
        for (int k = nodes[idOf(base)].first; k; k = nodes[k].next)
            append(result, node(k));
        return result;
    }
    case M_instantiate:
        return node(instantiate(base.i));
    case M_add_child: {
        int id = idOf(a), p = idOf(base);
        link(p, id);
        if (nodes[p].inside && !error) {
#if WITH_COMPOSITION
            activateBranch(id);
#endif
            if (!error)
                ready(id);
        }
        break;
    }
    case M_move_child:
        if (b.num() != 0 || nodes[idOf(a)].parent != idOf(base))
            fail(27);
        else
            link(base.i, a.i, true);
        break;
    case M_queue_free:
        nodes[idOf(base)].queued = true;
        break;
    case M_get_viewport:
    case M_get_tree:
        return base;
    case M_get_viewport_rect:
    case M_get_visible_rect:
        return vec(WIDTH, HEIGHT);
#if WITH_MODULATION
    case M_get_modulate:
    case M_get_self_modulate:
        return read(base, method == M_get_modulate ? P_modulate : P_self_modulate);
    case M_set_modulate:
    case M_set_self_modulate:
        write(base, method == M_set_modulate ? P_modulate : P_self_modulate, a);
        break;
#endif
    case M_show:
    case M_hide:
        write(base, P_visible, boolean(method == M_show));
        break;
    case M_change_scene_to_file:
        nextScene = sceneId(str(a));
        return integer(0);
    case M_quit:
        quit = true;
        break;
    case M_start:
    case M_stop: {
        auto &n = nodes[idOf(base)];
        if (a.real() > 0)
            n.v[P_wait_time] = a;
        n.v[P_time_left] = number(method == M_start ? n.v[P_wait_time].real() : 0);
        break;
    }
#if WITH_CLIP_QUEUE
    case M_queue: {
        int id=idOf(base);
        auto &n=nodes[id];
        scheduleAnimation(id);
        if (!n.animation.t) {
            n.animation=a;
            n.at=0;
        } else {
            V &queue=n.v[P_queued_clips];
            if (!queue.t) queue=array();
            append(queue,a);
        }
        break;
    }
#endif
    case M_play: {
        int id = idOf(base);
        auto &n = nodes[id];
#if WITH_SPACE
        scheduleAnimation(id);
#endif
        n.at = 0;
        n.animation = a;
#if WITH_CLIP_QUEUE
        n.v[P_queued_clips] = n.v[P_next_clip] = {};
#endif
        break;
    }
#if INPUT_HOOK
    case M_set_input_as_handled:
        inputHandled = true;
        break;
#endif
#if WITH_CANVAS_TRANSFORM
    case M_get_global_transform_with_canvas: {
        V pos = canvasPosition(idOf(base));
        pos.t = CANVAS_TRANSFORM;
        return pos;
    }
    case M_get_scale:
        if (base.t == CANVAS_TRANSFORM) return vec(1, 1);
        fail(102);
        break;
#endif
#if WITH_ACTION_INPUT
    case M_action_release:
    case M_action_press: {
        int slot = actionSlot(str(a));
        float value = method == M_action_release ? 0 : args.count > 1 ? b.real() : 1;
        if (actionMap[slot].name) {
            actionState[slot].value = value < 0 ? 0 : value > 1 ? 1 : value;
            actionState[slot].scriptDown = method == M_action_press;
#if WITH_ACTION_EDGES
            updateAction(slot);
#endif
        }
        break;
    }
#endif
#if WITH_ACTOR_MATH || WITH_ACTION_INPUT
    case M_get_vector: {
        float x = strength(str(b)) - strength(str(a));
        float y = strength(str(args.a[3])) - strength(str(c));
        float len = vectorRoot(x * x + y * y);
        float dead = args.count > 4 ? args.a[4].real() : -1;
#if WITH_ACTION_INPUT
        if (dead < 0) {
            dead = 0;
            for (int i = 0; i < 4; ++i)
                dead += .25f * actionMap[actionSlot(str(args.a[i]))].dead;
        }
        if (len > dead && len < 1) {
            float scale = (len - dead) / (1 - dead) / len;
            return vec(x * scale, y * scale);
        }
#endif
        if (!len || len <= dead) return vec(0, 0);
        return vec(x / len, y / len);
    }
#endif
    case M_is_touchscreen_available:
        return boolean(true);
#if WITH_TOUCH_BUTTONS
    case M_is_pressed: {
        int id = idOf(base);
        return boolean(def(id).kind == K_TouchScreenButton ? nodes[id].touchHeld
                                                           : truth(nodes[id].v[P_button_pressed]));
    }
#endif
#if !WITH_SPACE && WITH_ACTION_INPUT
    case M_get_axis:
        return number(strength(str(b)) - strength(str(a)));
#endif
#if WITH_ACTION_EDGES
    case M_is_action_just_pressed:
    case M_is_action_just_released:
        return boolean(actionEdge(str(a), method == M_is_action_just_pressed));
#endif
    case M_get_action_strength:
        return number(strength(str(a)));
    case M_is_action_pressed:
        return boolean(actionPressed(str(a)));
    case M_size:
    case M_len:
        a = method == M_len ? a : base;
        return integer(a.t == DICT ? length(a) / 2 : length(a));
    case M_is_empty:
        return boolean(!length(base));
    case M_append:
    case M_push_back:
        append(base, a);
        break;
    case M_clear:
        list(base).count = 0;
        break;
    case M_duplicate:
    case M_slice: {
        int n = length(base), start = method == M_slice ? a.num() : 0,
            end = method == M_slice && args.count > 1 ? b.num() : n;
        V copy = array();
        for (int i = hi(0, start < 0 ? start + n : start); i < lo(n, end < 0 ? end + n : end); ++i)
            append(copy, at(base, i));
        return copy;
    }
    case M_filter:
    case M_any: {
        V out = array();
        int key = at(a, 0).i;
        for (int i = 0; i < length(base) && !error; i++) {
            V item = at(base, i);
            V ret = length(a) == 2 ? invoke(node(int(a.y)), key, {at(a, 1), item})
                                   : invoke(node(int(a.y)), key, {item});
            if (truth(ret)) {
                if (method == M_any)
                    return boolean(true);
                append(out, item);
            }
        }
        return method == M_any ? boolean(false) : out;
    }
    case M_shuffle: {
        auto &l = list(base);
        auto *items = heap[bank] + l.offset;
        for (int i = l.count - 1; i > 0; --i) {
            int j = pick(i + 1);
            V tmp = items[j];
            items[j] = items[i];
            items[i] = tmp;
        }
        break;
    }
    case M_pop_back: {
        auto &l = list(base);
        if (!l.count)
            return {};
        return heap[bank][l.offset + --l.count];
    }
    case M_erase: {
        auto &l = list(base);
        auto *p = heap[bank] + l.offset;
        for (int i = 0; i < l.count; i++)
            if (equal(p[i], a)) {
                --l.count;
                for (; i < l.count; i++)
                    p[i] = p[i + 1];
                break;
            }
        break;
    }
    case M_connect:
        if (base.t != CALLABLE || a.t != CALLABLE) {
            fail(28);
            break;
        }
        connect(base.i, int(base.x), a.i, int(a.x));
        break;
    case M_emit:
        if (base.t != CALLABLE)
            fail(29);
        else
            emit(base.i, int(base.x), args);
        break;
#if !WITH_SPACE
    case M_length_squared:
        return number(base.x * base.x + base.y * base.y);
    case M_distance_to:
        base = binary(Sub, base, a);
        [[fallthrough]];
#endif
    case M_limit_length:
    case M_normalized: {
#if WITH_SPACE
        if (base.t == VEC3) {
            float r = sqrtf(base.x * base.x + base.y * base.y + base.z * base.z);
            float limit = method == M_limit_length && args.count ? a.real() : 1;
            if (method == M_limit_length && r <= limit) return base;
            return r ? vec3(base.x / r * limit, base.y / r * limit, base.z / r * limit) : vec3();
        }
#endif
        float r = vectorRoot(base.x * base.x + base.y * base.y);
#if !WITH_SPACE
        if (method == M_distance_to) return number(r);
#endif
        if (!r) return vec();
        if (method == M_limit_length) {
            float limit = args.count ? a.real() : 1;
            if (r <= limit) return base;
            return vec(base.x / r * limit, base.y / r * limit);
        }
        return vec(base.x / r, base.y / r);
    }
    case M_randf_range:
        return number(a.real() + (b.real() - a.real()) * (randomWord() / 2147483647.f));
    case M_randf:
        return number(randomWord() / 2147483647.f);
    case M_randi_range:
        return integer(a.num() + pick(b.num() - a.num() + 1));
    case M_maxi:
        return integer(hi(a.num(), b.num()));
    case M_mini:
        return integer(lo(a.num(), b.num()));
    case M_clamp:
        return a.real() < b.real() ? b : a.real() > c.real() ? c : a;
    case M_wrapi: {
        int size = c.num() - b.num();
        if (size <= 0) {
            fail(30);
            return {};
        }
        int rem = (a.num() - b.num()) % size;
        return integer(b.num() + (rem < 0 ? rem + size : rem));
    }
    case M_typeof:
        return integer(a.t);
    case M_str:
        return cast(a, STR);
    case M_to_lower: {
        Buffer buf{};
        for (auto p = str(base); *p; p++)
            buf.add(*p >= 'A' && *p <= 'Z' ? *p + 32 : *p);
        return text(buf.b);
    }
    case M_get:
        for (int i = 0; i + 1 < length(base); i += 2)
            if (equal(a, at(base, i)))
                return at(base, i + 1);
        return b;
    case M_file_exists:
        return boolean(readFile(a).t);
    case M_open:
        fileError = integer(0);
        a.t = FILE_REF;
        return a;
    case M_get_open_error:
        return fileError;
    case M_get_as_text:
        base.t = STR;
        return readFile(base);
    case M_store_string: {
        base.t = STR;
        Buffer buf{};
        buf.put(str(base));
        buf.add('\n');
        buf.put(str(a));
        for (int i = 0; i <= buf.n; i++)
            screen->storage[i] = buf.b[i];
        screen->save = 1;
        break;
    }
    case M_new:
#if WITH_SPACE
        if (base.t == INT)
            return newScript(base.i);
#endif
        return {JSON_REF};
    case M_stringify: {
        if (a.t != DICT || length(a) != 2 || at(a, 0).t != STR || at(a, 1).t != INT) {
            fail(31);
            return {};
        }
        Buffer buf{};
        buf.put("{\"");
        buf.put(str(at(a, 0)));
        buf.put("\":");
        buf.digits(at(a, 1).i);
        buf.add('}');
        return text(buf.b);
    }
    case M_parse: {
        const char *p = str(a);
        Buffer key{};
        if (*p++ != '{' || *p++ != '"')
            return integer(1);
        while (*p && *p != '"')
            key.add(*p++);
        if (*p++ != '"' || *p++ != ':')
            return integer(1);
        int val = 0;
        bool negative = *p == '-';
        if (negative)
            ++p;
        if (*p < '0' || *p > '9')
            return integer(1);
        while (*p >= '0' && *p <= '9')
            val = val * 10 + *p++ - '0';
        if (*p != '}')
            return integer(1);
        parsed = array(DICT);
        append(parsed, text(key.b));
        append(parsed, number(negative ? -val : val));
        return integer(0);
    }
    case M_get_data:
        return parsed;
    default:
#if WITH_SPACE
        return spatialCall(base, method, args);
#else
        fail(32);
#endif
    }
    return {};
}
