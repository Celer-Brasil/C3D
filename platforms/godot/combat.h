#pragma once
// Emitted only for levels with a VaelGo Creature. The tree compiler emits
// short-circuit expressions over these operations, never a per-frame VM.
namespace vael {
using namespace c3d;
constexpr float dt = 1.f/30.f;
enum StateId { Idle, Flee, Chase, Windup, Charge, Recover, Stagger, Ritual, Burrow, Rage, Dead };
enum Attack { None, Hit, Special, Rush, Ranged, Caster, Emerge };
enum Style { Close, Circle, Back, Brace, Intercept, Weave, Surge, Screen, Escape };
enum Route { Wander, Perimeter, Line, Watch, Nocturnal };
enum Rule { Witch, Briar, Fang, Jaws, Mire, Tether, Anvil, Quake, Howl, Hunt, Bell, Steps, Rime, Thaw };
enum Result { Pending, Broken, Done };

inline GDVector flat(GDVector a) { a.y=0; return a; }
inline float distance(GDVector a, GDVector b) { return flat(a-b).length(); }
inline GDVector side(GDVector a) { return {a.z,0,-a.x}; }
inline int bearing(GDVector v) { return int(gdAtan2(v.x,v.z)*10430.378f); }

struct Strike {
    Attack id;
    int windup;
    float mult, radius, inner, width, speed, venom, frost;
    int recovery;
    bool targeted;
};
struct Zone {
    GDVector at;
    float radius;
    bool contains(GDVector point) const { return distance(at,point)<=radius; }
};
struct Rite {
    Rule id;
    float windup, reach, mult, cue, hold, escape, goalRadius, interval, margin, heal, venom, frost;
    // Relative coordinates in the cast's local frame. The addon samples
    // VaelRitual.layout twice so the dependence on target distance survives.
    struct Local { float across, forward, tracking, radius; };
    int duration, dangers, goals;
    Local danger[3], goal[2];
};
struct Player {
    GDVector at, velocity;
    float hp, reload, venom, frost, guard;
    int turn, commands, held, roll, jump;
    bool strike, heavy, heavySwing, gone, crouched, airborne, dodge;
    void control(int buttons) {
        commands|=buttons & ~held;
        held=buttons;
    }
    void act() {
        if (commands&1) guard=.24f;
        if (commands&2) roll=8;
        if (commands&4) jump=12;
        crouched=(held&8)!=0;
        dodge=roll>0;
        airborne=jump>0;
        if (dodge) --roll;
        if (airborne) --jump;
        heavy=(commands&16)!=0;
        strike|=heavy;
        commands=0;
    }
    bool hurt(float amount, float poison=0, float chill=0) {
        if (gone || guard>0 || dodge) return false;
        hp=max(0.f,hp-amount);
        venom=max(venom,poison);
        frost=max(frost,chill);
        gone=hp<=0;
        return true;
    }
};
struct Stats {
    float hp, chase, wander, aggro, deaggro, leash, range, damage;
    int recover;
    float poise, enrage;
    float radius, body, height, shieldArc, reduce;
    bool nocturnal, night;
    int index;
};
struct Foe {
    StateId state;
    Strike move;
    int phase, count, waypoint, heading, pathAngle;
    unsigned rng;
    GDVector at, home, goal, aim, dir, steer, look, to;
    int clock, wait, duration;
    float hp, specialWait, posture, flinch, calm, alert, gap, pace, fury;
    float riteWait, trickWait, burstTime, flight;
    GDVector arrow, arrowWay;
    bool hitting, wall, second, nextRite;
    Result result;
    float remaining, hold;
    int lit, zones, goals;
    float windup;
    Rule rule;
    Zone danger[3], goalZone[2];

    unsigned random() { rng=1664525u*rng+1013904223u; return rng>>16; }
    bool hidden() const { return state==Burrow || (state==Windup && move.id==Emerge); }
    void spawn(GDVector start, StateId initial, float health, int delay, float special, unsigned seed) {
        *this={};
        at=home=goal=start;
        state=initial; phase=-1; hp=health; wait=delay; specialWait=special;
        riteWait=4; trickWait=5; rng=seed; pathAngle=int(random());
    }
};

// References live only for the current decision. No retained pointers into
// the CLRN image or the scratch buffer, including when changing scenes.
struct Tick {
    Foe& a;
    Player& hero;
    const Stats& d;
    int slot;
    float time;
    bool turn() const { return hero.turn<0 || hero.turn==slot; }
    bool change(StateId state,int duration=0,bool home=false) {
        if (home) a.home=a.at;
        if (state!=Windup && state!=Charge && state!=Ritual && hero.turn==slot) hero.turn=-1;
        a.state=state; a.clock=duration;
        return true;
    }
    void begin() {
        a.to=hero.at-a.at; a.gap=flat(a.to).length();
        --a.clock; --a.wait; a.specialWait-=dt;
        a.posture=max(0.f,a.posture-12.f*dt);
        a.flinch=max(0.f,a.flinch-dt*d.hp*.1f);
        a.fury=a.hp<d.hp*d.enrage ? 1.2f : 1.f;
        a.steer=a.look={}; a.pace=0;
        if (a.flight>0) {
            a.flight-=dt;
            a.arrow=a.arrow+a.arrowWay*(16.f*dt);
            if (a.arrow.distance_to(hero.at)<.55f) { hero.hurt(d.damage); a.flight=0; }
        }
    }
    bool notice(float height,float daylight,float stealth) const {
        if (time>=a.alert && (time<a.calm || a.at.distance_to(a.home)>d.leash*.9f)) return false;
        if (d.nocturnal && !d.night && a.gap>daylight) return false;
        return a.gap<d.aggro*(hero.crouched?stealth:1.f) && size(a.to.y)<height;
    }
    bool patrol(Route route,float lo,float hi,float arrival,float radius,int corners) {
        if (a.wait<=0) {
            a.wait=int(30.f*gdLerp(lo,hi,float(a.random())/65536.f)+.99999f);
            int angle=a.pathAngle;
            if (route==Perimeter) angle+=65536*(a.waypoint%corners)/corners;
            else if (route==Line) angle+=32768*(a.waypoint&1);
            else if (route==Watch) radius=0;
            else { angle=int(a.random()); radius*=float(a.random())/65536.f; }
            a.goal=a.home+GDVector{cosine(angle),0,sine(angle)}*(radius*d.radius);
            ++a.waypoint;
        }
        if (route==Nocturnal && !d.night) a.goal=a.home;
        a.steer=flat(a.goal-a.at);
        if (a.steer.length()>arrival) a.pace=d.wander;
        else a.steer={};
        return true;
    }
    bool pursue() { a.steer=a.to; a.pace=d.chase*a.fury; return true; }
    bool disengage(int wait,float calm) {
        if (!hero.gone && (time<a.alert || (a.gap<=d.deaggro && a.at.distance_to(a.home)<=d.leash))) return false;
        a.calm=time+calm; a.goal=a.home; a.wait=wait;
        return change(Idle);
    }
    bool maneuver(Style style,float near,float far,float speed,float advance,float period,float delay,
                  float below,float burst,float rest,const Foe* ally) {
        if (a.gap<near || a.gap>far || a.hp>d.hp*below || (delay>0 && a.wait*dt<delay)) return false;
        if (burst>0) {
            if (a.burstTime==0 || time-a.burstTime>=burst+rest) a.burstTime=time;
            else if (time-a.burstTime>=burst) return false;
        }
        GDVector to=flat(a.to), front=to.normalized(), way=front;
        float pace=d.chase*a.fury*speed;
        const int angle=int(65536.f*(time/max(period,.1f)+d.index*.15915494f));
        switch (style) {
            case Circle: way=side(front)*(((d.index+a.count)&1)?-1.f:1.f)+front*advance; break;
            case Back: case Escape: way=front*(-1.f); break;
            case Brace: pace=0; break;
            case Intercept: way=to+flat(hero.velocity)*(period*min(1.f,6.f/max(.001f,flat(hero.velocity).length()))); break;
            case Weave: way=front+side(front)*(sine(angle)*advance); break;
            case Surge: pace*=.65f+.55f*sine(angle); break;
            case Screen:
                if (!ally || ally->state==Idle || ally->state==Dead || a.at.distance_to(ally->at)>=10) return false;
                way=flat(ally->at.lerp(hero.at,.38f)-a.at);
                pace=min(way.length()*2,pace); break;
            case Close: break;
        }
        a.look=style==Escape?way:to;
        a.steer=way; a.pace=pace;
        return true;
    }
    bool prepare(Strike move,int wait) {
        ++a.count; a.move=move; a.wait=wait;
        a.aim=move.targeted?hero.at:a.at;
        a.pace=0; a.look=a.to;
        hero.turn=slot;
        return change(Windup,move.windup);
    }
    bool impact() {
        const Strike& m=a.move;
        if (m.id==Rush) {
            a.hitting=false; a.dir=a.to.normalized();
            return change(Charge,int(30.f*clamp(a.to.length()/m.speed+.35f,.4f,1.3f)+.99999f));
        }
        if (m.id==Ranged) {
            a.arrow=a.at; a.arrowWay=a.to.normalized(); a.flight=2.f;
        } else {
            const GDVector front{sine(a.heading),0,cosine(a.heading)};
            const bool hit=m.id==Hit ? a.gap<=d.range+.7f && size(a.to.y)<=2.2f && front.dot(a.to)>0 :
                distance(hero.at,a.aim)<=m.radius && distance(hero.at,a.aim)>=m.inner && size(a.to.y)<=2.5f;
            if (hit) hero.hurt(d.damage*m.mult,m.venom,m.frost);
        }
        return change(Recover,d.recover);
    }
    bool charge() {
        a.steer=a.dir; a.pace=a.move.speed;
        if (!a.hitting && a.gap<a.move.width) {
            a.hitting=true;
            hero.hurt(d.damage*a.move.mult);
        }
        return a.state==Charge;
    }
    bool stagger(int duration) { a.posture=0; return change(Stagger,duration); }
    bool phase(int last,float first,float second,int roar,float delay) {
        if (a.phase>=last || a.hp>d.hp*(a.phase<0?first:min(first,second))) return false;
        ++a.phase; a.trickWait=delay;
        return change(Rage,roar);
    }
    bool blink(float interval,float radius) {
        if (a.trickWait>0) return false;
        int angle=int(a.random());
        a.trickWait=interval; a.pace=0;
        a.at=hero.at+GDVector{cosine(angle),0,sine(angle)}*radius;
        return true;
    }
    bool dive(float interval,int under) {
        if (a.trickWait>0) return false;
        a.trickWait=interval; a.pace=0;
        return change(Burrow,under);
    }
    bool emerge(Strike move,int reload) {
        a.at=a.at+flat(a.to); a.aim=hero.at; a.wait=reload; a.move=move;
        return change(Windup,move.windup);
    }
    bool ritual(const Rite& spell,float interval,float enraged) {
        if (!turn() || a.riteWait>0 || a.gap>spell.reach || size(a.to.y)>2.2f) return false;
        a.second=a.nextRite; a.nextRite=!a.nextRite;
        a.riteWait=(a.fury>1?enraged:interval)+spell.windup;
        a.duration=spell.duration; a.remaining=spell.windup; a.zones=spell.dangers; a.goals=spell.goals;
        a.rule=spell.id; a.windup=spell.windup;
        a.hold=-1; a.lit=0; a.result=Pending; a.pace=0; a.look=a.to;
        a.heading=bearing(a.to);
        GDVector ahead=flat(a.to).normalized();
        if (a.gap<.001f) ahead={0,0,1};
        auto place=[&](Rite::Local p) {
            return Zone{a.at+side(ahead)*p.across+ahead*p.forward+flat(a.to)*p.tracking,p.radius};
        };
        for (int i=0;i<spell.dangers;++i) a.danger[i]=place(spell.danger[i]);
        for (int i=0;i<spell.goals;++i) a.goalZone[i]=place(spell.goal[i]);
        hero.turn=slot;
        return change(Ritual);
    }
    bool channel(const Rite& spell) {
        a.remaining-=dt;
        const auto at=hero.at;
        const bool level=size(a.to.y)<=2.4f;
        const auto rule=spell.id;
        const bool inside=a.danger[0].contains(at);
        const bool goal=spell.goals && a.goalZone[0].contains(at);
        if (rule==Bell && a.remaining<=spell.hold) {
            if (!a.lit) { a.goalZone[0]={at,spell.goalRadius}; a.lit=1; a.goals=1; }
            if (!a.goalZone[0].contains(at)) { a.lit=2; a.goals=0; }
        }
        if (rule==Rime && level)
            for (int i=0;i<2;++i) if (a.goalZone[i].contains(at)) a.lit|=1<<i;
        if (rule==Briar && level && !goal) a.lit=1;
        if (rule==Steps && a.zones<3 && a.remaining>=spell.margin &&
                a.remaining<=spell.windup-a.zones*spell.interval)
            a.danger[a.zones++]={at,spell.danger[0].radius};
        if (rule==Thaw) a.hold=level && goal?(a.hold<0?a.remaining:a.hold):-1;
        if (rule==Quake && !hero.airborne) a.lit=1;
        if ((rule==Mire && a.lit) || (level && rule==Thaw && a.hold-max(0.f,a.remaining)>=spell.hold) ||
            (level && rule==Tether && !inside && a.gap<spell.escape)) { a.result=Broken; return true; }
        if (--a.duration>0) return true;
        bool hit=false;
        for (int i=0;i<a.zones;++i) hit|=a.danger[i].contains(at);
        bool solved=(rule==Fang && goal) || (rule==Anvil && !goal && a.goalZone[1].contains(at)) ||
            (rule==Howl && hit && hero.crouched) || (rule==Bell && hit && a.lit==1) ||
            (rule==Rime && a.lit==3) || (rule==Briar && a.lit && goal) ||
            (rule==Jaws && (goal || a.goalZone[1].contains(at))) ||
            (rule==Quake && hit && a.lit && hero.airborne) ||
            (rule==Steps && a.zones==3 && !hit && a.gap<spell.escape) ||
            (hit && ((rule==Witch && hero.guard>0) || (rule==Hunt && hero.dodge)));
        a.result=level && solved?Broken:Done;
        if (level && hit && !solved && hero.hurt(d.damage*spell.mult,spell.venom,spell.frost) && rule==Mire)
            a.hp=min(d.hp,a.hp+d.hp*spell.heal);
        return true;
    }
};

// Plot warnings directly in the final RGB565 overlay. Mark only the dots
// in this buffer for restoration next frame. No extra geometry or depth pass.
template<class State>
void warnings(GDOverlay<State>& hud, const Foe& a, const Player& player, float reach) {
    if (a.state!=Windup && a.state!=Charge && a.state!=Ritual && a.flight<=0) return;
    const auto& s=hud.s;
    constexpr uint16_t danger=0x85fa, goal=0xfa57, ready=0x88fe;
    auto dotAt=[&](GDVector at,int radius,uint16_t color) {
        const auto rel=at.world()-s.eye;
        const float z=dot(rel,s.fwd);
        if (z<.08f) return;
        const float k=s.zoom*s.pixelScale/z;
        const float u=.5f*s.w*s.pixelScale-s.trimX+dot(rel,s.right)*k;
        const float v=.5f*s.h*s.pixelScale-dot(rel,s.up)*k;
        if (!(u>=radius+1 && u<1023-radius && v>=radius+1 && v<599-radius)) return;
        int x=int(u),y=int(v);
        hud.mark(x-radius-1,y-radius-1,x+radius+1,y+radius+1);
        gdBox(hud.screen,x-radius-1,y-radius-1,x+radius+1,y+radius+1,0x0621);
        gdBox(hud.screen,x-radius,y-radius,x+radius,y+radius,color);
    };
    auto arc=[&](Zone zone, int start, int count, uint16_t color, float progress) {
        for (int j=0;j<count;++j) {
            const int angle=start+j*1024;
            GDVector at=zone.at+GDVector{sine(angle),0,cosine(angle)}*zone.radius;
            dotAt(at, j<count*progress?3:2, color);
        }
    };
    if (a.flight>0) dotAt(a.arrow+GDVector{0,.8f,0},5,ready);
    if (a.state==Ritual) {
        for (int j=0;j<a.zones;++j) arc(a.danger[j],0,64,danger,1.f-a.remaining/a.windup);
        for (int j=0;j<a.goals;++j)
            if (a.rule!=Rime || !(a.lit&(1<<j))) arc(a.goalZone[j],0,64,goal,0);
    } else if (a.state==Charge || (a.state==Windup && (a.move.id==Rush || a.move.id==Ranged))) {
        const auto target=a.state==Charge?a.at+a.dir*(a.clock*dt*a.move.speed):player.at;
        const auto along=flat(target-a.at);
        const auto offset=side(along.normalized())*(a.move.id==Rush?a.move.width:0.f);
        for (int j=0;j<=24;++j) {
            const auto p=a.at+along*(j/24.f);
            dotAt(p+offset,2,ready);
            if (a.move.id==Rush) dotAt(p-offset,2,ready);
        }
    } else if (a.state==Windup) {
        const float progress=1.f-float(a.clock)/max(1,a.move.windup);
        if (a.move.id==Hit) arc({a.at,reach+.7f},a.heading-16384,33,ready,progress);
        else {
            arc({a.aim,a.move.radius},0,64,danger,progress);
            if (a.move.inner>0) arc({a.aim,a.move.inner},0,64,goal,0);
        }
    }
}
}
