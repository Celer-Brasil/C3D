// Store action indices, never pointers into the script string arena.
// An input can be pressed and released between two physics ticks. Godot
// reports both transitions on that next tick and separately in _process.
#if WITH_ACTION_INPUT || WITH_ACTION_EDGES
struct ActionState {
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
#endif

#if INPUT_HOOK
static bool inputHandled;
static void sendScreenEvent(int id, V event) {
    if (!id || !nodes[id].inside || nodes[id].queued) return;
    // Godot propagates _input in reverse depth-first order, even to hidden
    // Controls (a dynamic joystick can show itself on first touch).
    for (int child = nodes[id].last; child && !inputHandled;) {
        int previous = nodes[child].prev;
        sendScreenEvent(child, event);
        child = previous;
    }
    if (!inputHandled && nodes[id].script && !nodes[id].queued)
        invoke(node(id), INPUT_HOOK, {event});
}
static bool screenContact(int index, float x, float y, bool down, bool drag) {
    V event = {drag ? SCREEN_DRAG : SCREEN_TOUCH, index * 2 + int(down), x, y};
    inputHandled = false;
#if WITH_COMPOSITION
    sendScreenEvent(viewportRoot, event);
#else
    sendScreenEvent(root, event);
#endif
    for (int i = GLOBAL_COUNT - 1; i && !inputHandled; --i)
        sendScreenEvent(globals[i], event);
    return inputHandled;
}
#endif
