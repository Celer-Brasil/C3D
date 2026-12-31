// One handle per non-pooled Joint3D. A PackedScene can leave the tree and
// return with a fresh set of Bullet bodies while its script objects survive.
struct JointBinding { int node, a, b; };
JointBinding jointBindings[APP_JOINTS];

void releaseJoints(int id) {
    for (int i=0; i<APP_JOINTS; ++i) {
        auto &binding=jointBindings[i];
        if (binding.node && (binding.node==id || binding.a==id || binding.b==id)) {
            send((3<<8)+183,i+1);
            binding={};
        }
    }
}

void openJoints() {
    for (int i=0; i<APP_JOINTS && !error; ++i) {
        auto &d=jointDefs[i];
        int id=byDef[d.def];
        if (!id || jointBindings[i].node) continue;
        int a=find(id,d.a,false), b=find(id,d.b,false);
        if (!a || !b) continue; // A sibling PackedScene may be mounted later.
        int left=bodyFor[a], right=bodyFor[b];
        if (left<0 || right<0 || left==right || states[left].id!=a || states[right].id!=b) {
            fail(110);
            return;
        }
        auto *values=jointData+d.offset;
        for (int j=0; j<d.config; ++j) send(32+j,*values++);
        send(78,d.priority);
        send(79,jointProjection);
        send(182,i+1);
        for (int j=0; j<d.count; ++j) send(32+j,*values++);
        send(95,right);
        send((left<<8)+11,d.kind);
        jointBindings[i]={id,a,b};
    }
}
