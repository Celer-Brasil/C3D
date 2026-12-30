// No pointers into the temporary call stack survive a frame boundary.
// Restore only live nodes of the same generation. Snapshot the eligible
// tasks before dispatch so another await never resumes in the same signal.
struct PendingFrame {
    int id, generation, key, width;
    uint8_t phase;
    bool eligible;
    V frame[96];
};
PendingFrame suspended[8];
void suspendFrame(int id, int key, int phase, V *frame, int width) {
    for (auto &task : suspended) {
        if (task.id)
            continue;
        task.id = id;
        task.generation = nodes[id].gen;
        task.key = key;
        task.width = width;
        task.phase = phase;
        task.eligible = false;
        for (int i = 0; i < width; ++i)
            task.frame[i] = frame[i];
        return;
    }
    fail(88);
}
void resumeFrames(int phase) {
    for (auto &task : suspended)
        task.eligible = task.id && task.phase == phase;
    for (auto &task : suspended) {
        if (!task.eligible)
            continue;
        int id = task.id;
        task.id = 0;
        if (nodes[id].gen == task.generation && !nodes[id].queued && !error)
            dispatch(id, task.key, task.frame, -1);
        changed = true;
    }
}
