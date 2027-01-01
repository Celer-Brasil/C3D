#pragma once
#include "noetic.h"

// Compact Noetic host. The horizontal plane here is Godot X,Z. Object and
// camera coordinates are converted once on entry and once on exit.
namespace wild {
using namespace c3d;
using fauna::Factor;
constexpr float dt=1.f/30, decision=dt*3, hours=decision/60;
struct P {
    float x,y;
    P operator+(P p) const { return {x+p.x,y+p.y}; }
    P operator-(P p) const { return {x-p.x,y-p.y}; }
    P operator*(float k) const { return {x*k,y*k}; }
    float length() const { return root(x*x+y*y); }
    float dot(P p) const { return x*p.x+y*p.y; }
    P normal() const { float d=length(); return d>0 ? (*this)*(1.f/d) : P{}; }
    P limit(float k) const { float d=length(); return d>k ? (*this)*(k/d) : *this; }
};
inline P plane(Vec v) { return {-v.y,-v.x}; }
inline P direction(float angle) {
    int phase=int(angle*10430.37835f);
    return {cosine(phase),sine(phase)};
}
inline float bound(float v) { return clamp(v,0.f,100.f); }

enum Kind : uint8_t { Away,Food,Water,Burrow,Bush,Tree,Cover,Mud,Home,Rival,MarkSpot,
                      Carcass,Always,Shelter,Injured,Sentinel,Prey,Pack };
enum Op : uint8_t { Idle,GoTo,Wander,Rest,Sniff,Watch,Groom,Mark,Eat,Drink,Dig,Fight,Teach,
                    Freeze,Flee,Hide,Thump,TailFlag };
enum Routine : uint8_t { Crepuscular,Nocturnal,Diurnal,MorningAfternoon };
struct Step { Op op; Kind dest; float lo,hi; };
struct Activity {
    uint16_t start;
    uint8_t count,rank;
    Kind condition;
    Factor need,curve;
    float weight;
};
struct Reaction { uint16_t start,count; Op op; Kind dest; float duration; };
struct Edge { int dest; float weight; };
struct Site { Kind kind; P at; float radius; };
struct Species {
    int start,first,options,shelter,hunt,feast,fight;
    Kind refuge;
    Routine routine;
    bool hop,predator,flock,mark,safe;
    unsigned prey;
    float noise,hunger,thirst,fatigue,threshold,interval,lasts;
    float vision,cosine,hearing,smell,night,walk,run;
    float health,limp,heal,resist,rate,shift,forget;
    float hungry,stalk,chase,bite,reach,giveUp;
    bool awake(float h) const {
        if (routine==Crepuscular) return (h>=5 && h<9) || (h>=17 && h<21);
        if (routine==Nocturnal) return h>=20 || h<6;
        if (routine==MorningAfternoon) return (h>=6 && h<10) || (h>=15 && h<19);
        return h>=6 && h<19;
    }
};
struct Origin {
    uint8_t slot,species,group,seat;
    uint16_t quirks;
    P center,half,formation;
    uint64_t state,stream;
    float fear,curiosity,energy,appetite,aggro,stubborn;
    float hunger,thirst,fatigue,mark,fight,safety;
    float walkRate,runRate,radius,ease,turn,reach,strength,limit;
};
struct Tables {
    const Origin* origin;
    const Species* species;
    const Activity* activities;
    const Step* steps;
    const Reaction* nodes;
    const Edge* edges;
    const Site* sites;
    int count,places;
    float civilHour;
    bool storm;
    P wind;
    const GDTerrain* terrain;
};
struct Clock { float hour,elapsed; P player; };
struct Memory { P at; float left; };
struct Animal {
    fauna::Rng rng;
    P at,heading,goal,target,threat,velocity;
    float hunger,thirst,fatigue,mark,fight,fear,hp,habit,left,speed,measured;
    float danger,started,bite,breath,panic;
    float bias[16],learned[9];
    unsigned visited;
    Memory spots[4],scent;
    int act,node,index,prey;
    bool hasGoal,hasTarget,hasThreat,running,limping;
    Op alarm;
    int victim;
    float injury;
    void clear() {
        act=prey=-1;
        node=index=0;
        hasGoal=false;
        left=0;
    }
    void spawn(const Origin& o, const Species& sp,P pos) {
        *this={};
        clear();
        rng.state=o.state;
        rng.inc=o.stream;
        at=pos;
        heading={1,0};
        hunger=o.hunger; thirst=o.thirst; fatigue=o.fatigue; mark=o.mark; fight=o.fight;
        hp=sp.health;
    }
    void hurt(float amount,const Species& sp,P from) {
        hasThreat=true; threat=from;
        hp=max(0.f,hp-amount);
        limping=hp<sp.health*sp.limp;
        fear=bound(fear+2*amount*(1-sp.resist));
        if (!hp) { clear(); speed=0; hasTarget=false; }
    }
};

struct Brain {
    const Tables& t;
    Animal* animals;
    int i;
    Animal& a;
    const Origin& o;
    const Species& sp;

    Brain(const Tables& tables,Animal* all,int k):
        t(tables),animals(all),i(k),a(all[k]),o(t.origin[k]),sp(t.species[o.species]) {}

    bool near(P p,Kind kind,P& result) const {
        if (kind==Away) return false;
        if (kind==Shelter || kind==MarkSpot) kind=sp.refuge;
        bool found=false;
        float best=300;
        auto add=[&](P q,float radius) {
            P d=p-q;
            float dist=max(0.f,d.length()-radius);
            if (dist>best || (found && dist==best)) return;
            found=true;
            best=dist;
            result=dist==0?p:q+d.normal()*radius;
        };
        // Carcasses are host resources. A dead agent is not by itself a food site.
        if (kind==Rival) {
            for (int j=0;j<t.count;++j) if (j!=i && animals[j].hp && o.species==t.origin[j].species)
                add(animals[j].at,0);
        } else for (int j=0;j<t.places;++j) {
            const auto& site=t.sites[j];
            if (site.kind==kind) add(site.at,site.radius);
        }
        return found;
    }
    bool sheltered(int j) const {
        P goal;
        P p=animals[j].at;
        return near(p,t.species[t.origin[j].species].refuge,goal) && (p-goal).length()<=1.5f;
    }
    int victim() const {
        float best=sp.vision;
        int id=-1;
        for (int j=0;j<t.count;++j) if (j!=i && animals[j].hp &&
            (sp.prey & (1u<<t.origin[j].species)) && !sheltered(j)) {
            float d=(animals[j].at-a.at).length();
            if (d<best) { id=j; best=d; }
        }
        return id;
    }
    bool eligible(Kind test) const {
        if (test==Always) return true;
        bool injured=a.hp<sp.health*.45f;
        if (test==Injured) return injured;
        if (test==Sentinel) return !o.seat || o.seat%3==1;
        if (test==Prey || test==Pack) {
            bool hunting=false;
            for (int j=0;j<t.count;++j)
                if (o.group==t.origin[j].group && animals[j].prey>=0) hunting=true;
            return (test!=Pack || hunting) && !injured && a.hunger>=sp.hungry*(hunting?.5f:1.f) && victim()>=0;
        }
        P ignored;
        return near(a.at,test,ignored);
    }
    const Activity& activity(int index) const { return t.activities[sp.start+index]; }
    const Step& step() const { return t.steps[activity(a.act).start+a.index]; }
    void learn(float& weight,bool good) {
        weight=clamp(weight+(good?sp.rate:-sp.rate),-sp.shift,sp.shift);
    }
    void enter() {
        a.hasGoal=false;
        if (a.index>=activity(a.act).count) {
            learn(a.bias[a.act],a.hp>a.started-.01f);
            a.clear(); return;
        }
        if (!a.index) a.started=a.hp;
        const Step& task=step();
        a.left=a.rng.range(task.lo,task.hi);
    }
    void choose(bool awake) {
        float high=-1;
        for (int k=0;k<sp.options;++k) {
            const auto& opt=activity(k);
            if (!eligible(opt.condition)) continue;
            float x=0;
            switch (opt.need) {
                case Factor::Hunger: x=a.hunger; break;
                case Factor::Thirst: x=a.thirst; break;
                case Factor::Fatigue: x=a.fatigue; break;
                case Factor::Safety: x=o.safety; break;
                case Factor::Mark: x=a.mark; break;
                case Factor::Fight: x=a.fight; break;
                default: break;
            }
            float value=fauna::utility(opt.need,opt.curve,x,a.fear,awake,a.limping,opt.weight,
                [&](Factor key) { return key==Factor::Curiosity?o.curiosity:key==Factor::Energy?o.energy:o.appetite; },
                [](float v){ return root(v); });
            value*=1+a.bias[k];
            if (o.quirks & (1u<<k)) value*=1.2f;
            value*=1+sp.noise*(2*a.rng.unit()-1);
            if (value>high || (value==high && a.act>=0 && opt.rank<activity(a.act).rank)) {
                high=value; a.act=k;
            }
        }
        if (a.act>=0) enter();
    }
    void react() {
        int node=a.node;
        auto& from=t.nodes[sp.first+node];
        if (from.count) {
            auto weight=[&](const Edge& e) { return e.weight*max(0.f,1+a.learned[e.dest]); };
            float total=0;
            for (int k=0;k<from.count;++k) total+=weight(t.edges[from.start+k]);
            float pick=a.rng.unit()*total;
            for (int k=0;k<from.count;++k) {
                auto& edge=t.edges[from.start+k];
                pick-=weight(edge);
                if (pick<0) { node=edge.dest; break; }
            }
        } else if (a.fear<=sp.threshold) {
            if (a.hp<a.started-.01f || !a.hasThreat || (a.at-a.threat).length()>=a.danger)
                for (int k=1;k<=8;++k) if (a.visited & (1u<<k)) learn(a.learned[k],a.hp>=a.started-.01f);
            a.visited=0;
            a.clear(); a.hasThreat=false; return;
        }
        if (!node) return;
        if (!a.node) {
            a.started=a.hp;
            a.danger=a.hasThreat?(a.at-a.threat).length():0;
            Memory* hint=a.spots;
            for (auto& spot:a.spots) {
                if (spot.left>0 && (a.at-spot.at).length()<=5) { hint=&spot; break; }
                if (spot.left<hint->left) hint=&spot;
            }
            *hint={a.at,24};
        }
        a.visited|=1u<<node;
        a.clear(); a.node=node;
        const auto& r=t.nodes[sp.first+node];
        a.left=.5f;
        if (r.op==Freeze) a.left=r.duration*(1.4f-a.fear/100*.8f);
        if (r.op==Hide) a.left=sheltered(i)?8+o.fear*.25f:3;
        if (r.op==Thump || r.op==TailFlag) a.alarm=r.op;
        if (r.op==Flee) {
            a.left=9;
            if (!near(a.at,r.dest,a.goal) || (a.goal-a.at).length()>60) {
                P origin=a.at;
                if (sp.flock) for (int j=0;j<i;++j)
                    if (o.species==t.origin[j].species && animals[j].hp && (animals[j].at-a.at).length()<=40) {
                        origin=animals[j].at; break;
                    }
                P away=a.hasThreat?(origin-a.threat).normal():a.heading;
                a.goal=a.at+(away.dot(away)>0?away:a.heading)*28;
            }
            a.hasGoal=true;
        }
    }
    void think(float hour,P player,float pace) {
        auto fade=[&](float& w) {
            w*=max(0.f,1-sp.forget*hours);
            if (size(w)<.0001f) w=0;
        };
        for (float& w:a.bias) fade(w);
        for (float& w:a.learned) fade(w);
        bool active=sp.awake(hour);
        a.thirst=bound(a.thirst+sp.thirst*hours);
        a.hunger=bound(a.hunger+sp.hunger*(.6f+o.appetite/125)*hours);
        bool resting=a.act>=0 && step().op==Rest;
        if (!resting) a.fatigue=bound(a.fatigue+sp.fatigue*(active?1.f:1.6f)*(1.3f-o.energy/150)*hours);
        a.fight=bound(a.fight+6*(o.aggro/100)*hours);
        if (sp.mark && sp.interval>0) a.mark=bound(a.mark+6000/sp.interval*hours);
        if (a.hp<sp.health) {
            a.hp=min(sp.health,a.hp+sp.heal*hours*(resting?2:1));
            a.limping=a.hp<sp.health*sp.limp;
        }
        float day=clamp(min(hour-5,20-hour)/2,0.f,1.f);
        float light=.05f+.95f*day*day*(3-2*day);
        float vision=sp.vision*(sp.night+(1-sp.night)*light);
        float best=0;
        bool running=false,still=false;
        auto perceive=[&](P p,float speed,bool noise) {
            P d=p-a.at;
            float dist=d.length();
            auto strength=[&](float reach) { return reach>0?max(0.f,1-dist/reach):0.f; };
            bool cover=false;
            if (speed<.5f) for (int j=0;j<t.places;++j) {
                auto& site=t.sites[j];
                if (site.kind==Cover && (site.at-p).length()<=site.radius) cover=true;
            }
            float sight=a.heading.dot(d)>=sp.cosine*dist ?
                strength(vision)*(speed<.5f?.6f:speed<3?1.f:1.3f)*(cover?.35f:1.f) : 0;
            float hearing=strength(min(sp.hearing,speed<.5f?0.f:speed<3?15.f:40.f));
            float downwind=!noise && dist>0 ? max(0.f,-t.wind.dot(d)/dist) : 0.f;
            float smell=noise?0:strength(sp.smell*(.3f+.7f*downwind));
            float value=min(1.f,max(sight,max(hearing,smell)))*(noise?1:1-a.habit);
            if (!noise && value>0) {
                running|=speed>=3;
                still|=speed<.5f && sight>=max(hearing,smell);
            }
            if (value>best) { best=value; a.threat=p; a.hasThreat=true; }
        };
        perceive(player,pace,false);
        bool scared=false,safe=false;
        for (auto& spot:a.spots) {
            spot.left=max(0.f,spot.left-hours);
            if (spot.left && (a.at-spot.at).length()<=10) scared=true;
        }
        for (int j=0;j<t.count;++j) {
            auto& b=animals[j];
            if (sp.predator && b.hp && (t.species[t.origin[j].species].prey & (1u<<o.species)))
                perceive(b.at,b.measured,true);
            if (b.scent.left>0 && o.species==t.origin[j].species && (a.at-b.scent.at).length()<=6) safe=true;
        }
        if (running && !a.running) a.habit=max(0.f,a.habit-.3f);
        else if (!running && still && !a.node && a.fear<sp.threshold) a.habit=min(.8f,a.habit+.02f*decision);
        a.running=running;
        a.fear=fauna::fear_step(a.fear,o.fear,best,decision,scared,safe);
        if (a.node?a.left<=0:a.fear>sp.threshold) react();
        if (!a.node && a.act<0) choose(active);
    }
    void move(float elapsed) {
        a.speed=0; a.hasTarget=false;
        a.bite=max(0.f,a.bite-dt);
        if (!a.hp) return;
        if (a.node) {
            a.left-=dt;
            if (a.hasGoal && (a.goal-a.at).length()<=.75f) a.left=0;
        } else {
            if (t.storm && sp.shelter>=0 && (sp.hunt<0 || a.act!=sp.hunt) && a.act!=sp.shelter && eligible(Shelter)) {
                a.clear(); a.act=sp.shelter; enter();
            }
            if (a.act>=0) {
                Step task=step();
                if (task.op==GoTo && !a.hasGoal) {
                    a.hasGoal=near(a.at,task.dest,a.goal);
                    if (!a.hasGoal && task.dest==MarkSpot) { a.hasGoal=true; a.goal=a.at; }
                    if (!a.hasGoal) a.clear();
                }
                if (task.op==Wander && !a.hasGoal) {
                    P dir=direction(a.rng.range(0,6.2831853f));
                    a.goal=a.at+dir*a.rng.range(3,10);
                    a.hasGoal=true;
                }
                float ran=clamp(a.left,0.f,dt);
                a.left-=dt;
                if (task.op==Eat) a.hunger=bound(a.hunger-14*ran);
                if (task.op==Drink) a.thirst=bound(a.thirst-20*ran);
                if (task.op==Rest) a.fatigue=bound(a.fatigue-9*ran);
                if (a.act>=0 && (a.left<=0 || (a.hasGoal && (task.op==GoTo || task.op==Wander)
                                               && (a.goal-a.at).length()<=.5f))) {
                    if (task.op==Mark && sp.mark) {
                        a.rng.next(); a.mark=0;
                        if (sp.safe) a.scent={a.at,sp.lasts};
                    }
                    if (task.op==Fight) for (int j=0;j<t.count;++j) {
                        if (i==j || !animals[j].hp || o.species!=t.origin[j].species ||
                            (a.at-animals[j].at).length()>4) continue;
                        a.fight=0;
                        a.victim=j;
                        a.injury=(2+o.aggro/20)*a.rng.range(.7f,1.3f);
                        break;
                    }
                    ++a.index; enter();
                }
            }
        }
        bool fleeing=a.node!=0;
        if (a.act>=0 && a.act==sp.hunt) {
            if (a.prey<0 || !animals[a.prey].hp || sheltered(a.prey)) {
                a.prey=victim();
                for (int j=0;j<t.count;++j) if (j!=i && o.group==t.origin[j].group) {
                    auto& b=animals[j];
                    if (b.prey>=0 && animals[b.prey].hp && (a.at-b.at).length()<45 && !sheltered(b.prey)) {
                        a.prey=b.prey; break;
                    }
                }
            }
            if (a.prey<0) a.clear();
            else {
                auto& b=animals[a.prey];
                a.goal=b.at; a.hasGoal=true;
                float distance=(b.at-a.at).length();
                fleeing=a.panic>=3 || distance<sp.stalk || b.node ||
                        b.measured>t.species[t.origin[a.prey].species].walk*1.2f;
                a.breath=clamp(a.breath+(fleeing?dt:-.65f*dt),0.f,13.f);
                a.panic+=dt;
                if (distance<=sp.reach && !a.bite) {
                    a.bite=1; a.victim=a.prey; a.injury=sp.bite;
                }
                if (a.panic>25 || distance>max(10.f,sp.giveUp)) a.clear();
            }
        } else {
            a.breath=max(0.f,a.breath-.65f*dt);
            a.prey=-1; a.panic=0;
        }
        if (!fleeing && a.prey<0 && o.seat && (a.act<0 || (step().op!=GoTo && step().op!=Wander))) {
            for (int j=0;j<i;++j) if (t.origin[j].group==o.group && animals[j].hp) {
                P slot=animals[j].at+o.formation;
                if ((a.at-slot).dot(a.at-slot)>64) { a.goal=slot; a.hasGoal=true; }
                break;
            }
        }
        if (!a.hasGoal) return;
        a.hasTarget=true; a.target=a.goal;
        if (!fleeing && a.prey<0) a.target=o.center+(a.goal-o.center).limit(o.half.length());
        a.speed=(fleeing?sp.run:sp.walk)*(a.limping?.6f:1.f);
        if (a.prey>=0) {
            if (fleeing) a.speed=sp.chase*(1-max(0.f,a.breath-5)/16);
            if ((a.at-a.goal).length()<sp.reach*.75f) a.speed=0;
        } else if (fleeing && sp.hop) {
            P delta=a.goal-a.at;
            float d=delta.length();
            if (d>2.5f) {
                float k=direction(elapsed*7+((i+1)%97)*.37f).y*min(2.f,d*.22f)/d;
                a.target=a.goal+P{delta.y,-delta.x}*k;
            }
        }
    }
};

// Preserve the kernel's ordering: observe all bodies, share warnings, decide
// by staggered agent ID, resolve movement intents, then deliver the events.
template<class S,class Slide> inline void tick(S& s,const Tables& t,Animal* all,Clock& clock,unsigned frame,Vec focus,Slide slide) {
    P player=plane(focus);
    if (frame==1) {
        clock={8.f,0,player};
        for (int i=0;i<t.count;++i) {
            auto& o=t.origin[i];
            all[i].spawn(o,t.species[o.species],plane(s.object[o.slot].pos));
        }
    }
    float pace=(player-clock.player).length()/dt;
    clock.player=player;
    clock.elapsed+=dt;
    clock.hour=t.civilHour>=0?t.civilHour:clock.hour+dt/60;
    if (clock.hour>=24) clock.hour-=24;
    for (int i=0;i<t.count;++i) {
        auto& a=all[i];
        P p=plane(s.object[t.origin[i].slot].pos);
        P delta=p-a.at;
        a.measured=delta.length()/dt;
        if (a.measured*dt>.0001f) a.heading=delta.normal();
        a.at=p; a.alarm=Idle; a.injury=0;
    }
    for (int i=0;i<t.count;++i) {
        auto& o=t.origin[i];
        auto& sp=t.species[o.species];
        auto& a=all[i];
        if (!a.hp || sp.threshold>=99 || a.prey>=0 || a.fear>=sp.threshold+12) continue;
        for (int j=0;j<t.count;++j) {
            auto& b=all[j];
            if (!b.hp || t.origin[j].group!=o.group || !b.hasThreat || (!b.node && b.fear<=sp.threshold)) continue;
            if (i!=j && (a.at-b.threat).length()<max(45.f,sp.hearing)) {
                a.fear=bound(sp.threshold+12); a.hasThreat=true; a.threat=b.threat;
            }
            break;
        }
    }
    for (int i=0;i<t.count;++i)
        if (all[i].hp && (frame+i)%3==0) Brain(t,all,i).think(clock.hour,player,pace);
    for (int i=0;i<t.count;++i) Brain(t,all,i).move(clock.elapsed);
    for (int i=0;i<t.count;++i) {
        auto& a=all[i];
        if (a.alarm) for (int j=0;j<t.count;++j) {
            auto& b=all[j];
            if (i==j || !b.hp) continue;
            float strength=t.origin[j].species==t.origin[i].species?1.f:a.alarm==Thump?.5f:0.f;
            float k=max(0.f,1-(a.at-b.at).length()/(a.alarm==Thump?15.f:40.f))*strength*(.5f+t.origin[j].fear/100);
            if (k>0) { b.fear=bound(b.fear+60*k); b.threat=a.hasThreat?a.threat:a.at; b.hasThreat=true; }
        }
        if (a.injury>0) {
            auto& b=all[a.victim];
            if (b.hp) b.hurt(a.injury,t.species[t.origin[a.victim].species],a.at);
            if (!b.hp && a.prey>=0) {
                Brain predator(t,all,i);
                a.clear();
                if (a.hunger>=15 && predator.sp.feast>=0) { a.act=predator.sp.feast; predator.enter(); }
            }
        }
        a.scent.left=max(0.f,a.scent.left-dt/60);
    }
    for (int i=0;i<t.count;++i) {
        const auto& o=t.origin[i];
        auto& a=all[i];
        auto& obj=s.object[o.slot];
        if (!a.hp) { s.visibleMask&=~(decltype(s.visibleMask)(1)<<o.slot); continue; }
        P desired=a.hasTarget?(a.target-a.at).limit(a.speed*dt):P{};
        P move=desired;
        if (o.radius>0) {
            P away{};
            for (int j=0;j<t.count;++j) {
                if (j==i || !all[j].hp) continue;
                P d=a.at-all[j].at;
                if (d.dot(d)<o.reach*o.reach) away=away+d.normal()*o.strength;
            }
            P velocity=desired*(1.f/dt)+away.limit(o.limit);
            a.velocity=a.velocity+(velocity-a.velocity)*o.ease;
            move=a.velocity*dt;
        }
        P p=a.at+move;
        p.x=clamp(p.x,o.center.x-o.half.x,o.center.x+o.half.x);
        p.y=clamp(p.y,o.center.y-o.half.y,o.center.y+o.half.y);
        if (desired.dot(desired)>.000001f) {
            int angle=int(gdAtan2(desired.x,desired.y)*10430.378f);
            int turn=int16_t(angle-obj.yaw);
            obj.yaw=int16_t(obj.yaw+(o.radius>0?int(turn*o.turn):clamp(turn,-2400,2400)));
        }
        obj.pos.x=-p.y; obj.pos.y=-p.x;
        if (o.radius>0) {
            slide(s,o.radius,obj.pos.x,obj.pos.y);
            a.velocity=(plane(obj.pos)-a.at)*(1.f/dt);
            const auto& sp=t.species[o.species];
            float speed=a.velocity.length();
            int gait=!a.hasTarget || speed<.1f ? 0 : a.speed>sp.walk*1.2f ? 2 : 1;
            float rate=gait==2?o.runRate:gait==1?o.walkRate:1.f;
            if (gait) rate*=clamp(speed/max(.1f,gait==2?sp.run:sp.walk),.5f,1.15f);
            if (obj.clip!=gait) {
                obj.oldClip=obj.clip; obj.oldTime=obj.time; obj.oldMode=obj.mode;
                obj.clip=gait; obj.mode=0; obj.time=0;
                obj.blend=obj.blendLength=.1f;
            }
            obj.speed=0;
            obj.time+=dt*rate;
        }
        if (t.terrain) t.terrain->place(obj.pos);
    }
}
} // namespace wild
