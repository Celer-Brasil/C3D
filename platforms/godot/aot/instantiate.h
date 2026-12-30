// String defaults store UTF-8 byte offsets instead of pointers/relocations.
// Before set-up of node references and signal connections, each instance owns
// its values. create() still runs the script initializer before scene overrides.
void createTree(int *ids, int first, int end) {
    for (int i = first; i < end; ++i) {
        const auto &p = prototypes[i];
        int id = ids[i] = create(i, p.script, ids[p.parent]);
        if (!id)
            return;
#if WITH_COMPOSITION
        nodes[id].packedRoot = i == first;
#endif
#if WITH_UNIQUE_NAMES
        int owner = id;
        for (int j = def(id).ownerDepth; j; --j)
            owner = nodes[owner].parent;
        if (owner != id) {
            nodes[id].owner = owner;
            if (def(id).unique)
                uniqueNodes[id / 32] |= 1u << (id % 32);
        }
#endif
        for (int j = p.start; j < p.end; ++j) {
            const auto &f = initialFields[j];
            nodes[id].v[f.key & 0x7fff] = (f.key & 0x8000) ? text(initialText + f.ref) : initialValues[f.ref];
        }
#if WITH_AUTOPLAY
        if (int ref = def(id).autoplay) {
            nodes[id].animation = text(initialText + (ref - 1));
#if WITH_SPACE
            scheduleAnimation(id);
#endif
        }
#endif
    }
}
