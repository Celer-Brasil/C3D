// Sample bounded local tracks once per draw. Scratch storage is shared by
// bones and actors, independent of the height of the authored blend tree.
extern "C" void rasterBone(int, int, const float *);
static int16_t motion[motionDataBytes / 16][8];
static float clocks[rigOpCount];
bool loadMotion() {
    for (auto &t : clocks) t = 0;
    return unpackBlock(motionData, sizeof motionData,
                       reinterpret_cast<uint8_t *>(motion), motionDataBytes);
}

struct JointPose { float v[8]; };
JointPose samplePose(int i) {
    JointPose p;
    for (int k = 0; k < 8; ++k)
        p.v[k] = motion[i][k] * (k < 4 ? 1.f / 32767 : 1.f / 2048);
    return p;
}
JointPose interpolatePose(const JointPose &a, const JointPose &b, float t) {
    float dot = 0;
    for (int k = 0; k < 4; ++k) dot += a.v[k] * b.v[k];
    float weight = dot < 0 ? -t : t, norm = 0;
    JointPose p;
    for (int k = 0; k < 4; ++k) {
        p.v[k] = (1-t)*a.v[k] + weight*b.v[k];
        norm += p.v[k]*p.v[k];
    }
    float inv = 1.f / sqrtf(norm);
    for (int k = 0; k < 4; ++k) p.v[k] *= inv;
    for (int k = 4; k < 8; ++k) p.v[k] = a.v[k] + t*(b.v[k]-a.v[k]);
    return p;
}
void updateRigs(float dt) {
    static JointPose pose[rigScratch];
    static float mix[rigScratch];
    static int start[rigScratch];
    static unsigned active[rigScratch];
    for (const auto &rig : rigs) {
        int id = byDef[rig.def];
        if (!id || !nodes[id].inside || nodes[id].def != rig.def) continue;
        int pivot = find(id, rig.pivot);
        if (!pivot) { fail(81); return; }
        V p = transformAt(pivot, true);
        int k = rig.slot << 8;
        setPose(k+33, (roundToInt(-p.z*256)&65535) | (unsigned(roundToInt(-p.x*256))<<16));
        setPose(k+34, roundToInt(p.y*1000));
        setPose(k+35, roundToInt(p.ry*10430.37835f));
        setPose(k+36, roundToInt(-p.rx*10430.37835f));
        setPose(k+37, roundToInt(-p.rz*10430.37835f));
        const RigOp *ops = rigOps + rig.start;
        // Unconnected branches of a non-synchronized Blend2 pause their clocks.
        for (int i=0;i<rig.count;++i) active[i]=0;
        int output=rig.count-1;
        if (rig.direct) {
            output=0;
            while (output<rig.count && !same(rigClipNames[rig.start+output],str(nodes[id].animation))) ++output;
            if (output==rig.count) continue;
        }
        active[output]=(1u<<rig.bones)-1;
        for (int i=rig.count-1;i>=0;--i) {
            if (!active[i]) continue;
            const auto &op=ops[i];
            float v = op.key ? nodes[id].v[op.key].real() : 1;
            if (!op.length) {
                mix[i] = v<0 ? 0 : v>1 ? 1 : v;
                active[op.a] |= v>=1 ? active[i]&~op.mask : active[i];
                if (v>0) active[op.b] |= active[i]&op.mask;
            } else {
                float &t=clocks[rig.start+i];
                t=rig.direct ? nodes[id].at : t+dt*v;
                if (op.loop) {
                    t -= int(t/op.length)*op.length;
                    if (t<0) t+=op.length;
                } else t=t<0 ? 0 : t>op.length ? op.length : t;
                float frame = t*op.b/op.length;
                int f = frame>=op.b ? op.b-1 : int(frame);
                start[i]=op.a+f*rig.bones;
                mix[i]=frame-f;
            }
        }
        for (int j=0;j<rig.bones;++j) {
            unsigned bit=1u<<j;
            for (int i=0;i<rig.count;++i) {
                if (!(active[i]&bit)) continue;
                const auto &op=ops[i];
                if (op.length) {
                    int at=start[i]+j;
                    pose[i]=interpolatePose(samplePose(at),samplePose(at+rig.bones),mix[i]);
                } else if (!(active[op.b]&bit)) pose[i]=pose[op.a];
                else if (!(active[op.a]&bit)) pose[i]=pose[op.b];
                else pose[i]=interpolatePose(pose[op.a],pose[op.b],mix[i]);
            }
            rasterBone(rig.index,j,pose[output].v);
        }
    }
}
