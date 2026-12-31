// Store action indices, never pointers into the script string arena.
// An input can be pressed and released between two physics ticks. Godot
// reports both transitions on that next tick and separately in _process.
#if WITH_ACTION_INPUT || WITH_ACTION_EDGES || WITH_PAD_EVENTS
struct ActionState {
#if WITH_PAD_EVENTS
    bool padDown;
#endif
#if WITH_ACTION_INPUT
    float value;
    bool scriptDown;
#endif
#if WITH_ACTION_EDGES
    bool down;
    uint8_t process, pending, physics;
#endif
};
static ActionState actionState[sizeof(actionMap) / sizeof(*actionMap)];
static int actionSlot(const char *name) {
    int i = 0;
    while (actionMap[i].name && !same(actionMap[i].name, name)) ++i;
    return i; // The final sentinel is never written.
}
#endif

static bool actionPressed(const char *name) {
#if WITH_ACTION_INPUT
    // Input.action_press(name, 0) is still a press.
    if (actionState[actionSlot(name)].scriptDown) return true;
#endif
    return strength(name) > 0;
}
#if WITH_VIRTUAL_STICK
static float stickX, stickY;
static bool stickDown, stickDragged, virtualTap;
static int stickTrack, stickOriginX, stickOriginY;
static uint32_t stickDownMs;
static float virtualStickStrength(const char *name) {
    if (same(name, STICK_NEG_X)) return stickX < 0 ? -stickX : 0.f;
    if (same(name, STICK_POS_X)) return stickX > 0 ? stickX : 0.f;
    if (same(name, STICK_NEG_Y)) return stickY < 0 ? -stickY : 0.f;
    if (same(name, STICK_POS_Y)) return stickY > 0 ? stickY : 0.f;
    if (STICK_TAP[0] && same(name, STICK_TAP)) return virtualTap ? 1.f : 0.f;
    return 0.f;
}
#endif

#if WITH_ACTION_EDGES
static bool inPhysicsStep;
static void updateAction(int slot) {
    auto &s = actionState[slot];
    const char *name = actionMap[slot].name;
    if (!name) return;
    bool down = actionPressed(name);
    if (s.down == down) return;
    s.down = down;
    s.process |= down ? 1 : 2;
    s.pending |= down ? 1 : 2;
}
static void beginPhysicsInput() {
    inPhysicsStep = true;
    for (auto &s : actionState) {
        s.physics = s.pending;
        s.pending = 0;
    }
}
static bool actionEdge(const char *name, bool pressed) {
    const auto &s = actionState[actionSlot(name)];
    return (inPhysicsStep ? s.physics : s.process) & (pressed ? 1 : 2);
}
#endif

#if WITH_CANVAS_TRANSFORM
// The Control exporter accepts unscaled, unrotated ancestors. Stop at a
// non-canvas parent (including CanvasLayer or a 3D owner).
static V canvasPosition(int id) {
    V result = vec();
    for (; id; id = nodes[id].parent) {
        const Node &n = nodes[id];
        const auto &p = n.v[P_position];
        if (!p.vector()) break;
#if WITH_CANVAS_LAYERS
        if (def(id).kind == K_CanvasLayer) break;
#endif
        result.x += p.x;
        result.y += p.y;
    }
    return result;
}
#endif

#if WITH_CONTACTS
// Track ids may be sparse or reordered. A Godot index stays allocated until
// release, even when an older finger lifts and the primary contact changes.
struct Finger {
    int track, x, y;
    bool down, handled;
};
static Finger fingers[5];
static bool onPad(const Finger &p, const Pad &pad) {
    return pad.w && p.x >= pad.x - pad.w && p.x < pad.x + pad.w &&
           p.y >= pad.y - pad.h && p.y < pad.y + pad.h;
}
#if WITH_TOUCH_BUTTONS
static void touchButton(int id, int index, float x, float y, bool down, bool begin);
#endif
#endif

#if INPUT_HOOK || UNHANDLED_HOOK
static bool inputHandled;
static void sendScreenEvent(int id, V event, int hook) {
    if (!id || !nodes[id].inside || nodes[id].queued) return;
    // Godot propagates _input in reverse depth-first order, even to hidden
    // Controls (a dynamic joystick can show itself on first touch).
    for (int child = nodes[id].last; child && !inputHandled;) {
        int previous = nodes[child].prev;
        sendScreenEvent(child, event, hook);
        child = previous;
    }
    if (inputHandled || nodes[id].queued || !canProcess(id)) return;
#if WITH_TOUCH_BUTTONS
    if (hook == INPUT_HOOK && (event.t == SCREEN_TOUCH || event.t == SCREEN_DRAG) &&
        def(id).kind == K_TouchScreenButton)
        touchButton(id, event.i >> 1, event.x, event.y, event.i & 1, event.t == SCREEN_TOUCH);
#endif
#if WITH_PROCESS_FLAGS
    if (!(nodes[id].callbacks & (hook == INPUT_HOOK ? 8 : 16))) return;
#endif
    if (hook && !inputHandled && nodes[id].script && !nodes[id].queued)
        invoke(node(id), hook, {event});
}
static bool dispatchInput(V event, int hook) {
    // A scene button participates in the same reverse tree walk as _input,
    // even when the only scripted listener is _unhandled_input.
    if (!hook && !(WITH_TOUCH_BUTTONS && !INPUT_HOOK && event.t != ACTION_EVENT)) return false;
    bool previous = inputHandled;
    inputHandled = false;
#if WITH_COMPOSITION
    sendScreenEvent(viewportRoot, event, hook);
#else
    sendScreenEvent(root, event, hook);
#endif
    for (int i = GLOBAL_COUNT - 1; i && !inputHandled; --i)
        sendScreenEvent(globals[i], event, hook);
    bool handled = inputHandled;
    inputHandled = previous;
    return handled;
}
static void sendActionEvent(V name, bool down) {
    if (name.t != STR || !*str(name)) return;
    // The strength property of a button release remains 1. The query
    // get_action_strength() returns zero for a released event.
    V event = {ACTION_EVENT, name.i, float(down), 1.f};
    // Godot stops propagating the enclosing touch when the nested action
    // was consumed. Outside a touch dispatch this flag is reset on entry.
    if (dispatchInput(event, INPUT_HOOK) || dispatchInput(event, UNHANDLED_HOOK))
        inputHandled = true;
}
#endif
