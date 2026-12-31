// No pointers into the temporary call stack survive a frame boundary.
// Restore only live nodes of the same generation. Snapshot the eligible
// tasks before dispatch so another await never resumes in the same signal.
enum ResumePhase : uint8_t {
    ProcessFrame, PhysicsFrame, PostDraw, IdleTimeout, TweenFinished, PhysicsTimeout
};
struct PendingFrame {
    int id, generation, key, width;
    ResumePhase phase;
    bool always;
    float remaining;
    int serial;
    V frame[96];
};
PendingFrame suspended[8];
void suspendFrame(int id, int key, ResumePhase phase, V *frame, int width, float delay=0, int serial=0, bool always=true) {
    for (auto &task : suspended) {
        if (task.id)
            continue;
        task.id = id;
        task.generation = nodes[id].gen;
        task.key = key;
        task.width = width;
        task.phase = phase;
        task.remaining = delay;
        task.always = always;
        task.serial = serial;
        for (int i = 0; i < width; ++i)
            task.frame[i] = frame[i];
        return;
    }
    fail(88);
}
void suspendTimer(int id, int key, V delay, V *frame, int width, bool always=true, bool physics=false) {
    suspendFrame(id, key, physics ? PhysicsTimeout : IdleTimeout, frame, width, delay.real(), 0, always);
}
#if WITH_TWEENS
void suspendTween(int id, int key, V handle, V *frame, int width) {
    if (handle.t != TWEEN || handle.i <= 0 || handle.i > MAX_TWEENS ||
        !handle.x || tweens[handle.i].serial != handle.x) {
        fail(109);
        return;
    }
    suspendFrame(id, key, TweenFinished, frame, width, 0, int(handle.x));
}
#endif
void resumeFrames(ResumePhase phase, float dt=0, int serial=0) {
    // Use a local snapshot. A resumed callback can suspend or kill another tween.
    unsigned ready = 0;
    int slot = 0;
    for (auto &task : suspended) {
        if (task.id && (!nodes[task.id].def || nodes[task.id].gen != task.generation))
            task.id = 0;
        if (task.id && task.phase == phase && task.serial == serial &&
            (task.always || !treePaused) &&
            ((phase != IdleTimeout && phase != PhysicsTimeout) || (task.remaining -= dt) <= 0))
            ready |= 1u << slot;
        ++slot;
    }
    slot = 0;
    for (auto &task : suspended) {
        if (!(ready & (1u << slot++)) || !task.id)
            continue;
        int id = task.id;
        task.id = 0;
        if (nodes[id].gen == task.generation && !nodes[id].queued && !error)
            dispatch(id, task.key, task.frame, -1);
        changed = true;
    }
}
