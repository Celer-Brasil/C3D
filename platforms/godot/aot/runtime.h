#if WITH_SPACE
#include "transform.h"
#endif
#include "values.h"
#if WITH_AUDIO
#include "audio.h"
#endif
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
// The closest explicit mode wins, even under a disabled ancestor. Resolve
// against the live parent chain so reparenting and script writes take effect.
enum ProcessMode { Inherit, Pausable, WhenPaused, Always, Disabled };
enum DisableMode { Remove, MakeStatic, KeepActive };
int effectiveMode(int id) {
#if WITH_PROCESS_MODES
    for (; id; id = nodes[id].parent)
        if (nodes[id].processMode) return nodes[id].processMode;
#endif
    return Pausable;
}
bool canProcess(int id) {
    if (!id || !nodes[id].inside) return false;
    int mode = effectiveMode(id);
    return mode == Always || mode == (treePaused ? WhenPaused : Pausable);
}
#if WITH_PROCESS_MODES
void setProcessMode(int id, int mode) {
    if (mode < Inherit || mode > Disabled) { fail(111); return; }
#if WITH_SPACE && WITH_PHYSICS_MODES
    if (nodes[id].processMode != mode) bodyModesChanged = true;
#endif
    nodes[id].processMode = mode;
}
#endif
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
V callCallable(const V &, const Args &);
// sinal.connect(lambda): a lista da lambda vira raiz do coletor em keptLambdas.
void connectLambda(const V &signal, const V &fn) {
    int slot = -1;
    for (int i = 0; i < keptCount; i++)
        if (!keptLambdas[i].t)
            slot = i;
    if (slot < 0 && keptCount < MAX_KEPT)
        slot = keptCount++;
    if (slot < 0 || linkCount >= MAX_LINKS) {
        fail(20);
        return;
    }
    keptLambdas[slot] = fn;
    links[linkCount++] = {signal.i, int(signal.x), -slot - 1, 0};
}
void emit(int src, int signal, const Args &args) {
    int end = linkCount;
    for (int i = 0; i < end; i++) {
        Link l = links[i];
        if (l.from == src && l.event == signal) {
            if (l.to < 0)
                callCallable(keptLambdas[-l.to - 1], args);
            else
                invoke(node(l.to), l.method, args);
        }
    }
}
#if WITH_FOCUS
int focusOwner;
void setFocus(int id) {
    if (id == focusOwner) return;
    if (id && !focusable[nodes[id].def]) return;
    for (int p=id; p; p=nodes[p].parent)
        if (!nodes[p].inside || nodes[p].queued || !truth(nodes[p].v[P_visible])) return;
    int previous = focusOwner;
    focusOwner = id;
    if (previous) emit(previous, S_focus_exited, {});
    if (id && focusOwner == id) emit(id, S_focus_entered, {});
}
void releaseFocusBranch(int id) {
    for (int p=focusOwner; p; p=nodes[p].parent)
        if (p==id) { setFocus(0); return; }
}
#endif
#if WITH_DEFERRED
void write(const V &, int, V, bool);
V deferValue(const V &base, int prop, V value) {
    int id = idOf(base);
    if (deferredCount >= MAX_DEFERRED) fail(107);
    else if (id) deferred[deferredCount++] = {id, nodes[id].gen, -prop, value};
    return {};
}
// Object.call_deferred("método", argumentos...): a chave do método é positiva e
// os argumentos viajam numa lista.
void deferMethod(const V &base, int key, const Args &args) {
    int id = idOf(base);
    if (deferredCount >= MAX_DEFERRED) {
        fail(107);
        return;
    }
    V values = args.count ? array() : V{};
    for (int i = 0; i < args.count; i++)
        append(values, args.a[i]);
    deferred[deferredCount++] = {id, nodes[id].gen, key, values};
}
void flushDeferred() {
    // Calls queued by callbacks in this idle pass run in FIFO order too.
    for (int i=0; i<deferredCount && !error; ++i) {
        auto call = deferred[i];
        if (!nodes[call.id].def || nodes[call.id].gen != call.gen) continue;
        if (call.key < 0) {
            write(node(call.id), -call.key, call.value, true);
            continue;
        }
#if WITH_FOCUS
        if (call.key == F_grab_focus) { setFocus(call.id); continue; }
        if (call.key == F_release_focus) {
            if (focusOwner == call.id) setFocus(0);
            continue;
        }
#endif
        Args argv{};
        if (call.value.t == ARRAY)
            for (int i = 0; i < length(call.value) && i < 5; i++)
                argv.a[argv.count++] = at(call.value, i);
        invoke(node(call.id), call.key, argv);
    }
    deferredCount = 0;
}
#endif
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
#ifdef APP_SPRING_ARMS
SlotSet<MAX_NODES + 1> springSlots;
float armLengths[MAX_NODES + 1];
#endif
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
#if WITH_ASTAR
void resetAStar();
#endif
#if WITH_COMPOSITION
void activateBranch(int);
void unmountBranch(int);
void forgetSpatial(int);
#endif
extern int bodyFor[MAX_NODES + 1];
void requestBodySync(int id, bool shapes = false);
extern bool hits[MAX_NODES + 1];
#if WITH_POOL
void addInstance(int);
#endif
void removeInstance(int);
#endif
// Node.find_child("Padr*o"): curingas * e ?, em profundidade, sensível a maiúsculas.
bool wildcard(const char *p, const char *s) {
    while (*p && *p != '*') {
        if (!*s || (*p != '?' && *p != *s)) return false;
        ++p; ++s;
    }
    if (!*p) return !*s;
    while (*p == '*') ++p;
    if (!*p) return true;
    for (; *s; s++)
        if (wildcard(p, s)) return true;
    return false;
}
int findChild(int id, const char *pattern) {
    for (int k = nodes[id].first; k; k = nodes[k].next) {
        if (wildcard(pattern, str(nodes[k].v[P_name])))
            return k;
        int found = findChild(k, pattern);
        if (found) return found;
    }
    return 0;
}
// Callable.call(): uma lambda guarda a chave e as capturas numa lista FUNCTION
// com o dono em .y; um método amarrado é {CALLABLE, nó, chave}.
V callCallable(const V &fn, const Args &args) {
    if (fn.t == FUNCTION) {
        Args full{};
        for (int i = 1; i < length(fn) && full.count < 5; i++)
            full.a[full.count++] = at(fn, i);
        for (int i = 0; i < args.count && full.count < 5; i++)
            full.a[full.count++] = args.a[i];
        return invoke(node(int(fn.y)), at(fn, 0).num(), full);
    }
    if (fn.t == CALLABLE)
        return invoke(node(fn.i), int(fn.x), args);
    fail(32);
    return {};
}
// range() como valor; o laço `for i in range()` não passa por aqui.
V rangeList(const Args &args) {
    int from = 0, to = args.count ? args.a[0].num() : 0, step = args.count > 2 ? args.a[2].num() : 1;
    if (args.count > 1) {
        from = args.a[0].num();
        to = args.a[1].num();
    }
    V out = array();
    if (step > 0)
        for (int v = from; v < to && !error; v += step) append(out, integer(v));
    else if (step < 0)
        for (int v = from; v > to && !error; v += step) append(out, integer(v));
    else
        fail(18);
    return out;
}
// randomize(): nova semente pelo relógio, como o Godot. Devolve um V vazio.
V randomize() {
    uint32_t mix = screen->micros ? uint32_t(int64_t(screen->micros()) >> 8) : screen->nowMs * 2654435761u;
    seed = (mix ^ randomWord()) | 1;
    return {};
}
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
#if WITH_SPACE
    return type == k || k == K_Node || (k == K_Node3D && type >= K_Node3D);
#else
    return type == k || k == K_Node;
#endif
}
// `is` e `as` com a hierarquia do Godot: o emissor passa o tipo pedido e as
// classes conhecidas que descendem dele.
bool anyType(V v, std::initializer_list<int> kinds) {
    if (!validNode(v))
        return false;
    int type = def(idOf(v)).kind;
    for (int k : kinds)
        if (type == k)
            return true;
    return false;
}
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
    if (base.t == SCENE_TREE) {
        if (p == P_paused) return boolean(treePaused);
#if WITH_CURRENT_SCENE
        if (p == P_current_scene) return node(root);
#endif
    }
#if WITH_SKY
    if (base.t == ENVIRONMENT || base.t == SKY_LAYER) {
        if (base.t == ENVIRONMENT && p == P_sky) return {SKY_LAYER, 1};
        if (base.t == ENVIRONMENT && p == P_sdfgi_enabled) return boolean(false);
        if (base.t == ENVIRONMENT && p == P_fog_light_color) return fogColor;
        if (base.t == SKY_LAYER && p == P_sky_material) return skyMaterial;
        fail(95);
        return {};
    }
#endif
#if WITH_ENUM_KEYS
    if (base.t == ENUM_KEYS) {
        for (const auto &entry : enumKeys)
            if (entry.script == base.i && entry.group == int(base.x) && entry.key == p)
                return integer(entry.value);
        fail(95);
        return {};
    }
#endif
#if INPUT_HOOK || UNHANDLED_HOOK
#if WITH_MOUSE_MOTION
    if (base.t == MOUSE_MOTION && p == P_relative) return vec(base.x, base.y);
#endif
    if (base.t == ACTION_EVENT) {
        if (p == P_action) return {STR, base.i};
        if (p == P_pressed) return boolean(base.x != 0);
        if (p == P_strength) return number(base.y);
    }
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
#if WITH_SHADER_PARAMS
    if (base.t == SHADER_MAT && p == P_material)
        return base;
#endif
    int id = idOf(base);
#if WITH_PROCESS_MODES
    if (p == P_process_mode) return integer(nodes[id].processMode);
#endif
#if WITH_SHADER_PARAMS
    if (p == P_mesh && id && def(id).kind == K_MeshInstance3D)
        return {SHADER_MAT, id};
#endif
#if WITH_SKY
    if (p == P_environment && skyOwner(nodes[id].def)) return {ENVIRONMENT, 1};
#endif
#if WITH_ROTATION_DEGREES
    if (p == P_rotation_degrees && def(id).kind >= K_Node3D) {
        V r = nodes[id].v[P_rotation];
        return vec3(r.x*57.2957795f,r.y*57.2957795f,r.z*57.2957795f);
    }
#endif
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
// x.nome com x variável em tempo de exportação: um Dictionary consulta a chave
// (nulo se faltar, como Object.get), qualquer outro valor lê a propriedade.
V readAny(const V &base, int p, const char *key) {
    if (base.t != DICT)
        return read(base, p);
    for (int i = 0; i + 1 < length(base); i += 2)
        if (at(base, i).t == STR && same(str(at(base, i)), key))
            return at(base, i + 1);
    return {};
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
    if (base.t == SCENE_TREE && p == P_paused) {
        treePaused = truth(v);
        return;
    }
#if WITH_SKY
    // GDNC writes each parent back after a chained assignment, even when
    // Environment and Sky are already shared references.
    if (base.t == ENVIRONMENT || base.t == SKY_LAYER) {
        // C3D accepts the explicit disabled setting on non-Forward+ projects.
        if (base.t == ENVIRONMENT && p == P_sdfgi_enabled && !truth(v)) return;
        if (base.t == SKY_LAYER && p == P_sky_material && v.t == SKY_MATERIAL)
            skyMaterial = v;
        else if (base.t == ENVIRONMENT && p == P_fog_light_color && v.t == COLOR)
            fogColor = v;
        else if (!(base.t == ENVIRONMENT && p == P_sky && v.t == SKY_LAYER))
            fail(95);
        return;
    }
#endif
    int id = idOf(base);
    if (!id)
        return;
#if WITH_PROCESS_MODES
    if (p == P_process_mode) { setProcessMode(id, v.num()); return; }
#endif
#if WITH_CANVAS_TRANSFORM
    if (p == P_global_position && v.vector()) {
        v = binary(Sub, v, canvasPosition(nodes[id].parent));
        p = P_position;
    }
#endif
#if WITH_SPACE
#if WITH_SKY
    if (p == P_environment && skyOwner(nodes[id].def)) {
        if (v.t != ENVIRONMENT) fail(95);
        return;
    }
#endif
#if WITH_ROTATION_DEGREES
    if (p == P_rotation_degrees && def(id).kind >= K_Node3D) {
        v = vec3(v.x*.0174532925f,v.y*.0174532925f,v.z*.0174532925f);
        p = P_rotation;
    }
#endif
#if WITH_AUDIO
    if (p == P_stream || p == P_playing) {
        if (auto *player = soundPlayer(id)) {
            if (p == P_stream) {
                if (v.t && v.t != SOUND_STREAM) { fail(104); return; }
                soundStop(id);
                nodes[id].v[p] = v;
            } else if (truth(v)) soundPlay(id, *player, 0);
            else soundStop(id);
            return;
        }
    }
#endif
#if WITH_BASIS
    if ((p == P_global_transform && v.t == TRANSFORM) || (p == P_global_position && v.t == VEC3)) {
        if (!truth(nodes[id].v[P_top_level])) v = parentLocal(id, v);
        p = p == P_global_transform ? P_transform : P_position;
    }
#endif
    if (p == P_position || p == P_rotation || p == P_transform)
        requestBodySync(id);
#if WITH_PHYSICS_MODES
    if (p == P_disable_mode) {
        if (v.num() < 0 || v.num() > 2) { fail(111); return; }
        requestBodySync(id);
    }
#endif
    if (p == P_disabled && truth(v) != truth(nodes[id].v[p]))
        requestBodySync(nodes[id].parent, true);
    if (p == P_enabled && !truth(v) && truth(nodes[id].v[p]) &&
        (def(id).kind == K_RayCast3D || def(id).kind == K_ShapeCast3D))
        hits[id] = false;
#if WITH_BASIS
    if (p == P_top_level && nodes[id].inside && truth(v) != truth(nodes[id].v[P_top_level])) {
        requestBodySync(id);
        V t = transformAt(id, true);
        if (!truth(v)) t = parentLocal(id, t);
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
#if WITH_FOCUS
    if (p == P_visible && !truth(v)) releaseFocusBranch(id);
#endif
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
#if WITH_TWEENS
#include "tween.h"
#endif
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
#if WITH_FOCUS
    releaseFocusBranch(id);
#endif
    Node &n = nodes[id];
    if (!n.parent)
        return;
    Node &p = nodes[n.parent];
#if WITH_SPACE
    requestBodySync(n.parent, true);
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
#if WITH_SPACE && WITH_PHYSICS_MODES
    bodyModesChanged = true;
#endif
#if WITH_SPACE
    requestBodySync(parent, true);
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
#ifdef APP_SPRING_ARMS
    springSlots.set(id, kind == K_SpringArm3D);
    armLengths[id] = 0;
#endif
#endif
    n.gen = ++generation;
    n.def = type;
    n.script = script;
#if WITH_PROCESS_MODES
    n.processMode = processModes[type];
#endif
#if WITH_PROCESS_FLAGS
    n.callbacks = scriptTicks[script];
#endif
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
#if WITH_LIVE_SUN
        n.v[P_light_color] = rgba8(lampColor[slot]);
#endif
        n.v[P_shadow_enabled] = boolean(lampShadows & (1u << slot));
    }
#endif
#if WITH_AUDIO
    if (auto *player = soundPlayer(id)) {
        n.v[P_pitch_scale] = number(player->pitch);
        n.v[P_volume_db] = number(player->db);
        n.v[P_stream] = player->stream ? V{SOUND_STREAM,player->stream} : V{};
        n.v[P_playing] = boolean(false);
    }
#endif
    n.v[P_position] = n.v[P_size] = vec();
#if WITH_LIVE_FOV
    if (kind == K_Camera3D) n.v[P_fov] = number(__builtin_fabsf(cameraLens[type]));
#endif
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
#if WITH_AUDIO
    if (auto *player = soundPlayer(id); player && player->autoplay) soundPlay(id, *player, 0);
#endif
    if (def(id).autostart)
        n.v[P_time_left] = n.v[P_wait_time];
    if (n.script) {
        invoke(node(id), H_onready, {});
        invoke(node(id), H_ready, {});
    }
}
void destroy(int id) {
#if WITH_AUDIO
    if (soundPlayer(id)) soundStop(id);
#endif
#if WITH_TOUCH_BUTTONS
    if (touchIndex[nodes[id].def]) forgetTouch(id);
#endif
#if WITH_UNIQUE_NAMES
    uniqueNodes[id / 32] &= ~(1u << (id % 32));
#endif
#if WITH_SPACE
    castSlots.set(id, false);
#ifdef APP_SPRING_ARMS
    springSlots.set(id, false);
#endif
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
    for (int i = 0; i < linkCount; i++) {
        int to = links[i].to;
        bool alive = nodes[links[i].from].def && (to < 0 || nodes[to].def);
        if (!alive && to < 0)
            keptLambdas[-to - 1] = {};
        if (alive)
            links[j++] = links[i];
    }
    linkCount = j;
    while (high && !nodes[high].def)
        --high;
}
void change(int scene) {
    if (root) {
        nodes[root].queued = true;
        flush();
    }
#if WITH_ASTAR
    resetAStar();
#endif
#if WITH_ACTION_INPUT || WITH_ACTION_EDGES
    if (root) for (auto &state : actionState) state = {};
#endif
    currentScene = scene;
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
        if (p.down && !p.handled && onPad(p, pad))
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
#if WITH_AUDIO
    if (soundPlayer(id)) soundStop(id);
#endif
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

#if WITH_MATH
#include "math.h"
#endif
#if WITH_TEXT
#include "text.h"
#endif
#if WITH_LISTS
#include "lists.h"
#endif
#if WITH_JSON
#include "json.h"
#endif

V fileError, parsed;
bool inGroup(int id, const char *name) {
    for (const auto &entry : nodeGroups)
        if (entry.def && entry.def == nodes[id].def && same(entry.name, name)) return true;
    return false;
}
V groupMembers(const V &group) {
    V result = array();
    auto visit = [&](int top) {
        // Walk the current tree, including reordered children, without recursion.
        for (int id=top; id && !error;) {
            if (nodes[id].inside && inGroup(id, str(group))) append(result, node(id));
            if (nodes[id].first) {
                id = nodes[id].first;
                continue;
            }
            while (id && id != top && !nodes[id].next) id = nodes[id].parent;
            if (!id || id == top) break;
            id = nodes[id].next;
        }
    };
    for (int i=1; i<GLOBAL_COUNT; ++i) visit(globals[i]);
#if WITH_COMPOSITION
    visit(viewportRoot);
#else
    visit(root);
#endif
    return result;
}
V callGroup(const V &group, int key, const Args &args) {
    // Snapshot before dispatch. A callback may change the tree.
    V members = groupMembers(group);
    for (int i=0; !error && i<length(members); ++i) {
        V target = at(members, i);
        if (validNode(target) && nodes[target.i].inside) invoke(target, key, args);
    }
    return {};
}
// typeof() com os números de Variant.Type do Godot, não os do Type interno.
int godotType(const V &v) {
    switch (v.t) {
        case NIL: return 0;
        case BOOL: return 1;
        case INT: return 2;
        case REAL: return 3;
        case STR: return 4;
        case VEC: return 5;
        case IVEC: return 6;
        case RECTANGLE: return 7;
#if WITH_SPACE
        case VEC3: return 9;
        case BASIS: return 17;
        case TRANSFORM: return 18;
#endif
        case COLOR: return 20;
        case OBJECT: return 24;
        case CALLABLE: case FUNCTION: return 25;
        case DICT: return 27;
        case ARRAY: return 28;
        default: return 0;
    }
}
V builtin(const V &receiver, int method, const Args &args) {
    V base = receiver;
    V a = args.a[0], b = args.a[1], c = args.a[2];
    if (error)
        return {};
#if INPUT_HOOK || UNHANDLED_HOOK
    if (base.t == ACTION_EVENT || base.t == MOUSE_MOTION || base.t == SCREEN_TOUCH || base.t == SCREEN_DRAG || base.t == EVENT) {
        bool pressed = base.t == ACTION_EVENT ? base.x != 0 :
                       base.t == EVENT || (base.t == SCREEN_TOUCH && (base.i & 1));
        bool matches = base.t == ACTION_EVENT && same(str({STR, base.i}), str(a));
        switch (method) {
        case M_is_action: return boolean(matches);
        case M_is_action_pressed: return boolean(matches && pressed);
        case M_is_action_released: return boolean(matches && !pressed);
        case M_get_action_strength: return number(matches && pressed ? base.y : 0);
        case M_is_pressed: return boolean(pressed);
        case M_is_echo: return boolean(false);
        }
    }
#endif
#if WITH_SPACE
    if (base.t == OBJECT && (method == M_play || method == M_stop)) {
        int id = idOf(base);
        if (def(id).kind == K_AudioStreamPlayer || def(id).kind == K_AudioStreamPlayer3D) {
#if WITH_AUDIO
            if (auto *player = soundPlayer(id); player && method == M_play) soundPlay(id, *player, a.real());
            else soundStop(id);
#else
            nodes[id].v[P_playing] = boolean(method == M_play);
#endif
            return {};
        }
    }
#endif
    switch (method) {
#if WITH_AUDIO
    case M_get_bus_index:
        for (int i=0; i<busCount; ++i) if (same(buses[i].name,str(a))) return integer(i);
        return integer(-1);
    case M_get_bus_volume_linear:
    case M_set_bus_volume_linear:
    case M_is_bus_mute:
    case M_set_bus_mute: {
        int index = int(a.num());
        if (index < 0 || index >= busCount) { fail(107); return {}; }
        auto &bus = buses[index];
        if (method==M_get_bus_volume_linear) return number(bus.gain);
        if (method==M_is_bus_mute) return boolean(bus.muted);
        if (method==M_set_bus_mute) bus.muted = truth(b);
        else bus.gain = b.real() > 0 ? b.real() : 0;
        return {};
    }
#endif
#if WITH_GRADIENT
    case M_sample: {
        if (base.t != GRADIENT) { fail(98); return {}; }
        const auto &g = ramps[base.i];
        const auto *p = stops + g.first;
        float x = a.real();
        if (x <= p->at) return rgba8(p->color);
        for (int i = 1; i < g.count; ++i, ++p) {
            if (x >= p[1].at) continue;
            if (g.constant) return rgba8(p->color);
            return mixColor(rgba8(p->color), rgba8(p[1].color), (x - p->at) / (p[1].at - p->at));
        }
        return rgba8(p->color);
    }
#endif
#if WITH_REMAP
    case M_remap: {
        float t = (a.real() - b.real()) / (c.real() - b.real());
        return number(args.a[3].real() + t * (args.a[4].real() - args.a[3].real()));
    }
#endif
#if WITH_DYNAMIC_INK
    case M_add_theme_color_override:
        if (b.t != COLOR) fail(99);
        else if (same(str(a), "font_color")) nodes[idOf(base)].v[P_font_ink] = b;
        else if (same(str(a), "font_outline_color")) nodes[idOf(base)].v[P_outline_ink] = b;
        else fail(99);
        return {};
#endif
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
        // Godot reports a missing NodePath but still returns null to the script.
        int id = find(*path ? idOf(base) : 0, path, false);
        if (!id && method == M_get_node && screen->log) {
            screen->log("get_node: Node not found");
            screen->log(path);
        }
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
    case M_is_visible_in_tree: {
        int id = idOf(base);
        for (int i = id; i; i = nodes[i].parent)
            if (!nodes[i].inside || !truth(nodes[i].v[P_visible]))
                return boolean(false);
        return boolean(id != 0);
    }
#if WITH_META
    case M_has_meta:
    case M_get_meta: {
        int id = idOf(base);
        int d = id ? nodes[id].def : 0;
        const char *key = str(a);
        for (const auto &entry : nodeMeta) {
            if (entry.def == d && same(entry.key, key)) {
                if (method == M_has_meta) return boolean(true);
                switch (entry.kind) {
                case 1: return boolean(entry.i != 0);
                case 2: return integer(entry.i);
                case 3: return number(entry.x);
                case 4: return text(entry.s);
                case 5: return vec(entry.x, entry.y);
#if WITH_SPACE
                case 6: return vec3(entry.x, entry.y, entry.z);
#endif
                }
            }
        }
        return method == M_has_meta ? boolean(false) : (args.count >= 2 ? b : V{});
    }
#endif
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
    case M_is_in_group:
        return boolean(inGroup(idOf(base), str(a)));
    case M_get_nodes_in_group:
        return groupMembers(a);
    case M_has_group:
        return boolean(length(groupMembers(a)) > 0);
    case M_get_node_count_in_group:
        return integer(length(groupMembers(a)));
    case M_get_first_node_in_group: {
        V members = groupMembers(a);
        return length(members) ? at(members, 0) : V{};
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
        return base;
    case M_get_tree:
        return {SCENE_TREE, 1};
    case M_get_current_scene:
        return node(root);
    case M_is_paused:
        return boolean(base.t == SCENE_TREE ? treePaused : truth(read(base, P_paused)));
    case M_set_paused:
        write(base, P_paused, boolean(truth(a)));
        break;
    case M_set_pause:
        treePaused = truth(a);
        break;
#if WITH_PROCESS_MODES
#if WITH_PHYSICS_MODES
    case M_get_disable_mode:
        return integer(nodes[idOf(base)].v[P_disable_mode].num());
    case M_set_disable_mode:
        write(base, P_disable_mode, a);
        break;
#endif
    case M_can_process:
        return boolean(canProcess(idOf(base)));
    case M_get_process_mode:
        return integer(nodes[idOf(base)].processMode);
    case M_set_process_mode:
        setProcessMode(idOf(base), a.num());
        break;
#endif
#if WITH_PROCESS_FLAGS
    case M_is_processing:
    case M_is_physics_processing:
    case M_is_processing_input:
    case M_is_processing_unhandled_input:
    case M_set_process:
    case M_set_physics_process:
    case M_set_process_input:
    case M_set_process_unhandled_input: {
        auto &flags = nodes[idOf(base)].callbacks;
        int bit = method == M_set_process || method == M_is_processing ? 1 :
                  method == M_set_physics_process || method == M_is_physics_processing ? 2 :
                  method == M_set_process_input || method == M_is_processing_input ? 8 : 16;
        if (!args.count) return boolean(flags & bit);
        flags = truth(a) ? flags | bit : flags & ~bit;
        break;
    }
#endif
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
    case M_change_scene_to_packed:
        if (a.t != RESOURCE || a.i <= 0) return integer(2); // ERR_UNAVAILABLE
        nextScene = a.i;
        return integer(0);
    case M_reload_current_scene:
        nextScene = currentScene;
        return integer(0);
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
#if INPUT_HOOK || UNHANDLED_HOOK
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
        return boolean(base.t == STR ? !*str(base) : !length(base));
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
        // O predicado é uma lambda ou um método nomeado (Callable).
        V out = array();
        for (int i = 0; i < length(base) && !error; i++) {
            V item = at(base, i);
            if (truth(callCallable(a, {item}))) {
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
        // Numa lista plana de dicionário a chave leva o valor junto.
        auto &l = list(base);
        auto *p = heap[bank] + l.offset;
        int pair = base.t == DICT ? 2 : 1;
        for (int i = 0; i + pair <= l.count; i += pair)
            if (equal(p[i], a)) {
                l.count -= pair;
                for (; i < l.count; i++)
                    p[i] = p[i + pair];
                break;
            }
        break;
    }
#if WITH_FOCUS
    case M_grab_focus:
        setFocus(idOf(base));
        break;
    case M_has_focus:
        return boolean(focusOwner && focusOwner == idOf(base));
    case M_release_focus:
        if (focusOwner == idOf(base)) setFocus(0);
        break;
#endif
#if WITH_DEFERRED
    case M_call_deferred:
        if (base.t != CALLABLE || !base.i || args.count || deferredCount >= MAX_DEFERRED)
            fail(107);
        else
            deferred[deferredCount++] = {base.i, nodes[base.i].gen, int(base.x), {}};
        break;
#endif
    case M_connect:
#if WITH_TWEENS
        if (base.t == TWEEN_SIGNAL) {
            tweenFinished(base, a);
            break;
        }
#endif
        if (base.t != CALLABLE || (a.t != CALLABLE && a.t != FUNCTION)) {
            fail(28);
            break;
        }
        if (a.t == FUNCTION)
            connectLambda(base, a);
        else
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
    case M_randi:
        return integer(int(randomWord()));  // 1..2^31-2: o int do APP1 tem 32 bits com sinal
    case M_maxi:
        return integer(hi(a.num(), b.num()));
    case M_mini:
        return integer(lo(a.num(), b.num()));
    case M_clamp:
#if WITH_MATH
        if (base.vector()) // Vector2.clamp(min, max): the value is the receiver
            return vec(base.x < a.x ? a.x : base.x > b.x ? b.x : base.x,
                       base.y < a.y ? a.y : base.y > b.y ? b.y : base.y, base.t);
#endif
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
        return integer(godotType(a));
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
            if (keyEqual(a, at(base, i)))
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
    case M_close:
        break;  // o armazenamento grava a cada store_string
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
#if WITH_JSON
    case M_stringify: {
        // stringify(dados, recuo = "", ordenar = true, precisão_total = false)
        Buffer buf{};
        jsonStringify(buf, a, b.t == STR ? str(b) : "", args.count < 3 || truth(c), 0);
        return text(buf.b);
    }
    case M_parse_string: {
        int line;
        V data = jsonParse(str(a), line);
        return line ? V{} : data;
    }
    case M_parse: {
        int line;
        parsed = jsonParse(str(a), line);
        return integer(line ? 43 : 0);
    }
#else
    // Sem json.h no projeto, nenhuma dessas chamadas chega aqui: o emissor só as gera com JSON.
    case M_stringify:
    case M_parse_string:
    case M_parse:
        fail(32);
        break;
#endif
    case M_get_data:
        return parsed;
    default:
#if WITH_SPACE
        if (base.t != STR && !(base.t == ARRAY || base.t == DICT))
            return spatialCall(base, method, args);
#endif
#if WITH_TEXT
        if (base.t == STR)
            return textCall(base, method, args);
#endif
#if WITH_LISTS
        if (base.t == ARRAY || base.t == DICT)
            return listsCall(base, method, args);
#endif
#if WITH_MATH
        return mathCall(base, method, args);
#else
        fail(32);
#endif
    }
    return {};
}
