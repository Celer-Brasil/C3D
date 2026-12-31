// Bounded, sequential property tweens. A handle includes the serial of its
// allocation so a stale script reference cannot affect a reused slot.
int nextTweenSerial() {
    return tweenSerial = tweenSerial == 0xffffff ? 1 : tweenSerial+1;
}
TweenState *tweenState(V v) {
    if ((v.t != TWEEN && v.t != TWEEN_SIGNAL) || v.i < 1 || v.i > MAX_TWEENS) return nullptr;
    auto &t=tweens[v.i];
    return t.serial && t.serial==v.x ? &t : nullptr;
}
V createTween(V owner) {
    for (int i=1; i<=MAX_TWEENS; ++i) {
        auto &t=tweens[i];
        if (t.serial) continue;
        t={};
        t.serial=nextTweenSerial();
        t.ease=2; // EASE_IN_OUT
        t.owner=owner;
        return {TWEEN,i,float(t.serial)};
    }
    fail(108);
    return {};
}
void clearTween(TweenState &t, bool finished=false) {
#if WITH_FRAMES
    if (!finished)
        for (auto &task : suspended)
            if (task.phase == 4 && task.serial == t.serial) task.id = 0;
#endif
    for (int k=t.first; k;) {
        auto &step=tweenSteps[k];
        k=step.next;
        step.serial=0;
    }
    t.serial=0;
}
V tweenStatus(V v, bool kill) {
    auto *t=tweenState(v);
    if (t && kill) clearTween(*t);
    return kill ? V{} : boolean(t!=nullptr);
}
V tweenPauseMode(V v, int mode) {
    auto *t = tweenState(v);
    if (!t || mode < 0 || mode > 2) fail(109);
    else t->pauseMode = mode;
    return v;
}
V tweenMode(V v, bool ease, int value) {
    // TRANS_LINEAR, TRANS_SINE, TRANS_QUINT, TRANS_QUART, TRANS_QUAD.
    if (value<0 || value>(ease ? 3 : 4)) { fail(109); return {}; }
    if (auto *t=tweenState(v)) {
        (ease ? t->ease : t->trans)=value;
    } else if (v.t==TWEEN_STEP && v.i>0 && v.i<=MAX_TWEEN_STEPS && tweenSteps[v.i].serial==v.x) {
        auto &s=tweenSteps[v.i];
        (ease ? s.ease : s.trans)=value;
    } else fail(109);
    return v;
}
V tweenProperty(V handle, V target, int prop, V end, float seconds) {
    auto *t=tweenState(handle);
    if (!t || !validNode(target) || !(seconds>=0) || !__builtin_isfinite(seconds) ||
        !(end.t==INT || end.t==REAL || end.vector() || end.t==VEC3 || end.t==COLOR)) {
        fail(109);
        return {};
    }
    for (int i=1; i<=MAX_TWEEN_STEPS; ++i) {
        auto &s=tweenSteps[i];
        if (s.serial) continue;
        s={};
        s.serial=nextTweenSerial();
        s.target=target;
        s.prop=prop;
        s.end=end;
        s.duration=seconds;
        s.trans=t->trans;
        s.ease=t->ease;
        if (t->last) tweenSteps[t->last].next=i;
        else t->first=i;
        t->last=i;
        return {TWEEN_STEP,i,float(s.serial)};
    }
    fail(108);
    return {};
}
V tweenSignal(V handle) {
    handle.t=TWEEN_SIGNAL;
    return handle;
}
void tweenFinished(V handle, V callback) {
    auto *t=tweenState(handle);
    int id=callback.t==FUNCTION ? int(callback.y) : callback.t==CALLABLE ? callback.i : 0;
    if (!t || t->callback.t || !id || id>high || !nodes[id].def) { fail(109); return; }
    t->callback=callback;
    t->callbackGen=nodes[id].gen;
}
float tweenIn(int trans, float x) {
    float q=x*x;
    switch (trans) {
        case 1: {
            // 1 - cos(pi*x/2), evaluated only on [0,1] (also used by 2D APP1).
            float u=q*2.46740110027f;
            return u*(.5f-u*(1.f/24-u*(1.f/720-u*(1.f/40320-u*(1.f/3628800-u/479001600)))));
        }
        case 2: return q*q*x;
        case 3: return q*q;
        case 4: return q;
        default: return x;
    }
}
float tweenWeight(int trans, int ease, float x) {
    if (!trans || x<=0 || x>=1) return x;
    if (ease==0) return tweenIn(trans,x);
    if (ease==1) return 1-tweenIn(trans,1-x);
    if (ease==2) return x<.5f ? .5f*tweenIn(trans,2*x) : 1-.5f*tweenIn(trans,2-2*x);
    return x<.5f ? .5f-.5f*tweenIn(trans,1-2*x) : .5f+.5f*tweenIn(trans,2*x-1);
}
V tweenMix(V a,V b,float f) {
    auto mix=[f](float x,float y) { return x+(y-x)*f; };
    if ((a.t==INT || a.t==REAL) && (b.t==INT || b.t==REAL)) {
        float v=mix(a.real(),b.real());
        return a.t==INT ? integer(roundToInt(v)) : number(v);
    }
    if (a.t==b.t) {
        if (a.vector()) return vec(mix(a.x,b.x),mix(a.y,b.y),a.t);
#if WITH_SPACE
        if (a.t==VEC3) return mix3(a,b,f);
#endif
        if (a.t==COLOR) {
            unsigned c=0;
            for (int i=0;i<32;i+=8)
                c |= unsigned(roundToInt(mix((unsigned(a.i)>>i)&255,(unsigned(b.i)>>i)&255)))<<i;
            return rgba8(c);
        }
    }
    fail(109);
    return {};
}
void advanceTweens(float dt) {
    // Callbacks may create new tweens. Their first update is next frame.
    int pending[MAX_TWEENS+1];
    for (int i=1;i<=MAX_TWEENS;++i) pending[i]=tweens[i].serial;
    for (int i=1;i<=MAX_TWEENS && !error;++i) {
        auto &t=tweens[i];
        if (!pending[i] || t.serial!=pending[i]) continue;
        if (t.owner.t) {
            if (!validNode(t.owner)) { clearTween(t); continue; }
            if (!nodes[t.owner.i].inside) continue;
        }
        // BOUND follows the owner. An unbound tween defaults to STOP.
        if (t.pauseMode == 0 && t.owner.t ? !canProcess(t.owner.i) :
            treePaused && t.pauseMode != 2) continue;
        float left=dt;
        while (t.first && !error) {
            auto &s=tweenSteps[t.first];
            if (!validNode(s.target)) { clearTween(t); break; }
            if (!s.started) {
                V start=read(s.target,s.prop);
                if (t.serial!=pending[i]) break;
                s.start=start;
                s.started=true;
            }
            s.elapsed+=left;
            bool done=s.elapsed>=s.duration;
            float x=done ? 1.f : tweenWeight(s.trans,s.ease,s.elapsed/s.duration);
            V value=tweenMix(s.start,s.end,x);
            if (error) break;
            write(s.target,s.prop,value);
            if (!done || t.serial!=pending[i]) break;
            left=s.elapsed-s.duration;
            t.first=s.next;
            s.serial=0;
            if (left<=0 && t.first) break;
        }
        if (t.serial!=pending[i] || t.first || error) continue;
        V fn=t.callback;
        int id=fn.t==FUNCTION ? int(fn.y) : fn.i;
        int gen=t.callbackGen;
        clearTween(t, true);
#if WITH_FRAMES
        resumeFrames(TweenFinished, 0, pending[i]);
#endif
        if (!id || !nodes[id].def || nodes[id].gen!=gen) continue;
        if (fn.t==CALLABLE) invoke(node(id),int(fn.x),{});
        else if (length(fn)>1) invoke(node(id),at(fn,0).i,{at(fn,1)});
        else invoke(node(id),at(fn,0).i,{});
    }
}
