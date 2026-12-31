// AUD1: mono output at 11025 Hz. Use a separate RNG so changing the
// number of impact sounds cannot change the gameplay random sequence.
extern int camera;
extern bool worldActive;
struct Voice {
    int node, clip;
    unsigned serial;
    float cursor, speed, gain;
};
Voice voices[voiceCount];
unsigned soundSerial, soundSeed = 0x3091au;
int previousChoice[sizeof(soundClips)/sizeof(SoundClip)];
bool soundOpen;
float soundRandom() {
    soundSeed = soundSeed * 1664525u + 1013904223u;
    return float(soundSeed >> 8) / 16777216.f;
}
const SoundPlayer *soundPlayer(int id) {
    if (id && nodes[id].def)
        for (auto &p : soundPlayers)
            if (p.def == nodes[id].def) return &p;
    return nullptr;
}
float soundLevel(float db) {
    // exp(db * ln(10)/20) by repeated squaring. No libm in a CLRN app.
    if (db <= -100.f) return 0;
    if (db > 48.f) db = 48.f;
    float x = db * (.11512925465f / 128);
    float z = 1 + x*(1 + x*(.5f + x*(.16666667f + x*.04166667f)));
    for (int k=0; k<7; ++k) z *= z;
    return z;
}
void soundStop(int id) {
    for (auto &v : voices) if (v.node == id) v.node = 0;
    nodes[id].v[P_playing] = boolean(false);
}
void soundPlay(int id, const SoundPlayer &player, float from) {
    auto &fields = nodes[id].v;
    int clip = fields[P_stream].i;
    if (!clip || !nodes[id].inside) return;
    float speed = 1, gain = 1;
    auto &s = soundClips[clip];
    if (s.mode) {
        int &last = previousChoice[clip];
        int choice = (last % s.count);
        if (s.mode != 3) {
            int skip = s.mode == 1 && s.count > 1 ? last-1 : -1;
            float total = 0;
            for (int i = 0; i < s.count; ++i)
                if (i != skip) total += soundChoices[s.offset+i].weight;
            float pick = soundRandom() * total;
            for (int i = 0; i < s.count; ++i) {
                if (i == skip) continue;
                choice = i;
                pick -= soundChoices[s.offset+i].weight;
                if (pick < 0) break;
            }
        }
        last = choice+1;
        clip = soundChoices[s.offset+choice].clip;
        speed = 1/s.pitch + soundRandom()*(s.pitch - 1/s.pitch);
        gain = soundLevel((2*soundRandom()-1)*s.db);
    }
    Voice *slot = nullptr, *first = nullptr;
    int count = 0;
    for (auto &v : voices) {
        if (!v.node && !slot) slot = &v;
        if (v.node == id) {
            if (!first || v.serial < first->serial) first = &v;
            ++count;
        }
    }
    if (count >= player.limit) slot = first;
    if (!slot) { fail(105); return; }
    *slot = {id,clip,++soundSerial,from > 0 ? from*11025 : 0,speed,gain};
    fields[P_playing] = boolean(true);
}
int soundListener() {
    for (int id=1; id<=high; ++id)
        if (nodes[id].inside)
            for (int d : soundListeners)
                if (nodes[id].def == d) return id;
    return camera;
}
float soundSpatial(const SoundPlayer &p, int id, int listener) {
    if (!p.unit || !listener) return 1;
    V a = transformAt(id,true), b = transformAt(listener,true);
    float x = a.x-b.x, y = a.y-b.y, z = a.z-b.z;
    float d = sqrtf(x*x+y*y+z*z);
    if (p.distance > 0 && d >= p.distance) return 0;
    float gain = 1;
    if (p.model < 3) {
        float r = p.unit / (d + .00001f);
        gain = p.model == 1 ? r*r : p.model == 2 ? sqrtf(r) : r;
        float cap = soundLevel(p.maxDb);
        if (gain > cap) gain = cap;
    }
    return p.distance > 0 ? gain*(1-d/p.distance) : gain;
}
void soundMix(const uint8_t *bank, int16_t *pcm, int count) {
    static float mixed[256];
    int listener = soundListener();
    for (int i=0; i<count; ++i) mixed[i]=0;
    for (auto &v : voices) if (v.node) {
        auto &p = *soundPlayer(v.node);
        auto &fields = nodes[v.node].v;
        auto &s = soundClips[v.clip];
        float step = v.speed * fields[P_pitch_scale].real();
        if (!(step > 0 && step < 256)) step = 1;
        float gain = v.gain * soundLevel(fields[P_volume_db].real()) * soundSpatial(p,v.node,listener);
        for (int bus=p.bus; bus>=0; bus=buses[bus].send)
            gain *= buses[bus].muted ? 0 : buses[bus].gain;
        const uint8_t *src = bank + s.offset;
        for (int i=0; i<count; ++i) {
            if (v.cursor >= s.count) {
                if (s.repeat < 0 || v.cursor > 1.e9f) {
                    int id = v.node;
                    v.node = 0;
                    bool active = false;
                    for (auto &other : voices) if (other.node == id) active = true;
                    fields[P_playing] = boolean(active);
                    break;
                }
                float span = s.count-s.repeat;
                v.cursor -= int((v.cursor-s.repeat)/span)*span;
                if (v.cursor < s.repeat || v.cursor >= s.count) v.cursor=s.repeat;
            }
            int k = int(v.cursor);
            float a = soundPCM[src[k]];
            float b = soundPCM[src[k+1<s.count ? k+1 : s.repeat>=0 ? s.repeat : k]];
            mixed[i] += gain*(a+(b-a)*(v.cursor-k));
            v.cursor += step;
        }
    }
    for (int i=0; i<count; ++i) {
        float a = mixed[i];
        pcm[i] = a > 32767 ? 32767 : a < -32768 ? -32768 : int16_t(a);
    }
}
void soundTick() {
    bool active = false;
    for (auto &v : voices) if (v.node) active = true;
    if (!active && !soundOpen) return;
    auto *out = reinterpret_cast<CelerAppFrameAudio *>(screen);
    if (screen->bytes < sizeof(*out) || out->audioAbi != CELER_APP_AUDIO_V1 || !out->soundBank || !out->pcm) {
        if (screen->log) screen->log("APP1: firmware sem suporte a AUD1");
        fail(102);
        return;
    }
    int queued = out->pcm(out->audioCtx,nullptr,0);
    if (queued < 0) { fail(106); return; }
    if (!active) {
        if (queued <= 0 || !worldActive) {
            out->pcm(out->audioCtx,nullptr,-1);
            soundOpen = false;
        }
        return;
    }
    const auto *bank = out->soundBank(out->audioCtx,bankSize,bankCRC);
    if (!bank) { fail(103); return; }
    // Replenish only the missing amount, never enqueue a frame's worth
    // of stale audio on top of a full buffer after an expensive draw.
    // First write starts the I2S drain. Submit the whole batch at once so
    // its initial DMA fill can't catch up with a sequence of small writes.
    static int16_t pcm[3308];
    int count = ((soundOpen ? 210 : 300)-queued)*11025/1000;
    if (count <= 0) return;
    if (count > 3308) { fail(106); return; }
    for (int pos=0; pos<count; pos+=256)
        soundMix(bank,pcm+pos,count-pos>256 ? 256 : count-pos);
#if APP_PROFILE
    if (!soundOpen && screen->log) {
        bool signal=false;
        for (int i=0; i<count; ++i) if (pcm[i]) { signal=true; break; }
        screen->log(signal ? "APP1 PCM signal" : "APP1 PCM silence");
    }
    if (soundOpen && !queued && screen->log) screen->log("APP1 PCM empty during playback");
#endif
    if (out->pcm(out->audioCtx,pcm,count)<0) { fail(106); return; }
    soundOpen = true;
}
