#pragma once
// Authored world positions in eighths of a metre. Raster geometry always
// stays near the player, independent of the size of the world.
namespace campaign {
using namespace c3d;
enum Kind {Prop,Tree,Pebble,Harvest,Breakable,EnemyUnit,Camp,Npc,Chime,Chest,Song,Forage,
           Portal,Landmark,Building,Shrine,Pickup,Boss,Workshop,Bed,Well,Practice};
struct Item {int label,cap,initial;};
struct Cost {int item,count;};
struct Recipe {int label,station,out,count,first,n;};
struct Visit {int x,z,r;};
struct Quest {int title,npc,target,intro,progress,complete,req,type,count,item,gold,xp,first,n,begin,len;};
struct Enemy {int title,hp,damage,speed,reach,cooldown,windup,aggro;};
struct Point {int x,z;};
struct Mark {int x,z,name;};
struct Sector {int room,x,z,first,count;};
struct Segment {int x,z,u,v;};
struct Entry {
    int16_t x,z;
    uint16_t yaw,scale,model;
    uint8_t kind;
    int8_t item;
    uint16_t count,gold,xp;
    int data,name;
};
struct Glyph {uint16_t row[18];};
#include "campaign.inc"
template<class T,unsigned N> constexpr int lengthOf(const T(&)[N]) {return N;}
static float sq(float x) {return x*x;}
static float dist(float x,float z,float a,float b) {return sq(x-a)+sq(z-b);}
static int cmp(int a,int b) {return a==b;}
static float height(float x,float z) {
    bool dense=size(x)<255 && size(z)<255;
    const char* map=dense?high:low;
    int stride=dense?513:1001;
    float u=x*(dense?1.f:.125f)+float(stride/2),v=z*(dense?1.f:.125f)+float(stride/2);
    int col=clamp(int(u),0,stride-2), row=clamp(int(v),0,stride-2);
    float dx=clamp(u-col,0.f,1.f),dz=clamp(v-row,0.f,1.f);
    auto h=[&](int offset){
        auto* q=(const uint8_t*)map+2*(row*stride+col+offset);
        return int16_t(q[0]+256*q[1])*(1.f/128);
    };
    return (1-dz)*((1-dx)*h(0)+dx*h(1))+dz*((1-dx)*h(stride)+dx*h(stride+1));
}

enum Page {Title,Play,Bag,Journal,Craft,Map,Message,Death,Pause};
enum Command {None,Use,Strike,Drink,Guard,Roll,Jump,Heavy,Next,Back,TurnL,TurnR};
struct Save {
    uint32_t version;
    float x,z,returnX,returnZ;
    uint32_t xp,seconds;
    uint16_t level,hp,cash;
    uint8_t room,used;
    uint8_t stock[lengthOf(items)],stage[lengthOf(quests)],progress[lengthOf(quests)];
    uint16_t gone[70];
};
static_assert(sizeof(Save)<=375);
struct Monster {int slot,hp,wait,wind; float x,z;};
struct World {
    Save save;
    Page page,previous;
    int selection,first,nearby,heading,message,caption,clock,steps,button,action,downX,downY;
    int keyMask,padHeld,dx,dz,prevX,prevY,chosen,hit,alert,cooldown;
    bool touching,slot,dragged;
    float axisX,axisZ;
    Monster mobs[6];
};
static World g;
static constexpr uint32_t version=0x31564145;
static constexpr char alphabet[]="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
static bool restore(const char* data,Save& s) {
    unsigned bits=0,n=0,p=0,sum=0;
    for(unsigned i=0;i<sizeof(s)+2;++i) {
        while(n<8) {
            int k=0; while(k<64 && alphabet[k]!=data[p]) ++k;
            if(k==64) return false;
            ++p; bits=(bits<<6)|k; n+=6;
        }
        n-=8; auto b=uint8_t(bits>>n);
        if(i<sizeof(s)) {reinterpret_cast<uint8_t*>(&s)[i]=b; sum=sum*31+b;}
        else if(b!=uint8_t(sum>>(8*(i-sizeof(s))))) return false;
    }
    return s.version==version && s.used<=lengthOf(s.gone) && s.room<lengthOf(entries)
        && s.level>=1 && s.level<=100 && size(s.x)<=radius && size(s.z)<=radius;
}
static void store(CelerAppFrame& f) {
    unsigned bits=0,n=0,p=0,sum=0;
    for(unsigned i=0;i<sizeof(Save)+2;++i) {
        auto b=i<sizeof(Save)?reinterpret_cast<uint8_t*>(&g.save)[i]:uint8_t(sum>>(8*(i-sizeof(Save))));
        if(i<sizeof(Save)) sum=sum*31+b;
        bits=(bits<<8)|b; n+=8;
        while(n>=6) {n-=6; f.storage[p++]=alphabet[(bits>>n)&63];}
    }
    if(n) f.storage[p++]=alphabet[(bits<<(6-n))&63];
    f.storage[p]=0; f.save=1; g.slot=true;
}
static void start(bool resume,CelerAppFrame& f) {
    Save s{};
    if(!resume || !restore(f.storage,s)) {
        s={}; s.version=version; s.x=entries[0].x*.125f; s.z=entries[0].z*.125f;
        s.level=1; s.hp=maxHp; s.cash=items[gold].initial; s.seconds=startHour*3600;
        for(int i=0;i<lengthOf(items);++i) if(i!=gold) s.stock[i]=items[i].initial;
    }
    g={}; g.save=s; g.page=Play; g.nearby=-1; g.slot=resume;
    g.touching=f.touchX>=0; g.downX=f.touchX; g.downY=f.touchY;
    g.chosen=potion;
}
static int amount(int i) {return i<0?0:i==gold?g.save.cash:g.save.stock[i];}
static void add(int i,int n) {
    if(i==gold) g.save.cash=clamp(int(g.save.cash)+n,0,65535);
    else if(i>=0) g.save.stock[i]=clamp(int(g.save.stock[i])+n,0,min(255,items[i].cap));
}
static int xpNeed() {
    int need=baseXp;
    for(int i=1;i<g.save.level && need<1000000;++i) need=(need*growth+99)/100;
    return need;
}
static void gain(int xp) {
    g.save.xp+=xp;
    while(g.save.level<100 && g.save.xp>=unsigned(xpNeed())) {
        g.save.xp-=xpNeed(); ++g.save.level; g.save.hp=maxHp;
    }
}
static bool gone(int i) {
    for(int a=0;a<g.save.used;++a) if(g.save.gone[a]==i) return true;
    return false;
}
static void take(int i) {
    auto& s=g.save;
    if(s.used<lengthOf(s.gone)) s.gone[s.used++]=i;
    else {
        // Renewable resources can regrow. Preserve chests and one-shot pickups.
        for(int j=0;j<s.used;++j) {
            auto kind=objects[s.gone[j]].kind;
            if(kind==Tree || kind==Pebble || kind==Harvest || kind==Forage) {s.gone[j]=i; return;}
        }
    }
}
static int count(int i) {
    auto& q=quests[i];
    if(q.type==1) return amount(q.item);
    if(q.type==2) {
        int n=0; for(int mask=g.save.progress[i];mask;mask&=mask-1) ++n;
        return n;
    }
    return g.save.progress[i];
}
static void questEvent(int kind,int key) {
    for(int i=0;i<lengthOf(quests);++i) {
        auto& q=quests[i];
        if(g.save.stage[i]==1 && q.type==kind && (kind==3?q.item==key:cmp(q.target,key)))
            g.save.progress[i]=min(q.count,int(g.save.progress[i])+1);
    }
}
static void say(int title,int text) {
    g.previous=g.page; g.page=Message; g.caption=title; g.message=text;
}
static void talk(const Entry& o) {
    auto& s=g.save;
    for(int i=0;i<lengthOf(quests);++i) {
        auto& q=quests[i];
        if(q.npc!=o.name || s.stage[i]==2 || (q.req>=0 && s.stage[q.req]!=2)) continue;
        if(!s.stage[i]) {s.stage[i]=1; say(q.title,q.intro);}
        else if(count(i)<q.count) say(q.title,q.progress);
        else {
            s.stage[i]=2;
            if(q.type==1) add(q.item,-q.count);
            add(gold,q.gold); gain(q.xp);
            for(int j=0;j<q.n;++j) {auto& reward=prizes[q.first+j]; add(reward.item,reward.count);}
            say(q.title,q.complete);
        }
        return;
    }
    say(o.name,o.data);
}
static bool possible(const Recipe& r) {
    if(r.out<0 || amount(r.out)+r.count>min(items[r.out].cap,255)) return false;
    for(int j=0;j<r.n;++j) {
        auto& c=costs[r.first+j];
        if(c.item<0 || amount(c.item)<c.count) return false;
    }
    return true;
}
static void craft(int index) {
    auto& r=recipes[index];
    if(!possible(r)) {g.alert=60;return;}
    for(int j=0;j<r.n;++j) {auto& c=costs[r.first+j];add(c.item,-c.count);}
    add(r.out,r.count); questEvent(3,r.out); g.hit=35;
}
static void use() {
    if(g.nearby<0) {g.alert=40;return;}
    int id=g.nearby;
    auto& o=objects[id];
    auto& s=g.save;
    switch(o.kind) {
    case Npc: talk(o); break;
    case Portal: {
        if(!s.room) {s.returnX=s.x;s.returnZ=s.z;}
        s.room=o.data;
        s.x=s.room?entries[s.room].x*.125f:s.returnX;
        s.z=s.room?entries[s.room].z*.125f:s.returnZ;
        g.nearby=-1;
        break;
    }
    case Camp: case Bed: case Well: case Shrine: s.hp=maxHp; s.seconds+=3600; g.hit=50; break;
    case Workshop: g.page=Craft;g.first=0;break;
    case Landmark: case Building: case Practice: case Chime: say(o.name,0);break;
    default:
        if(o.item>=0 && amount(o.item)>=items[o.item].cap) {g.alert=40;break;}
        add(o.item,o.count);add(gold,o.gold);gain(o.xp);
        take(id);g.nearby=-1;g.hit=40;break;
    }
}
static int listSize() {
    if(g.page==Craft) return lengthOf(recipes);
    if(g.page==Map) return lengthOf(marks);
    if(g.page==Journal) return lengthOf(quests);
    int n=0; for(int i=0;i<lengthOf(items);++i) if(amount(i)>0) ++n;
    return n;
}
static int bagIndex(int row) {
    for(int i=0;i<lengthOf(items);++i) if(amount(i)>0 && row--==0) return i;
    return -1;
}
static void menu(int x,int y,CelerAppFrame& f) {
    if(g.page==Message) {g.page=g.previous;return;}
    if(g.page==Death) {start(g.slot,f);return;}
    if(g.page==Title) {
        if(x<300 || x>=724) return;
        if(y>=320 && y<390) start(false,f);
        else if(y>=406 && y<476 && g.slot) start(true,f);
        return;
    }
    if(y<95) {
        int tab=x/171;
        if(tab==4) {store(f);g.hit=40;g.page=Play;}
        else {g.page=tab<4?Page(int(Bag)+tab):Play;g.first=0;}
        return;
    }
    if(g.page==Play) return;
    if(y>=490) {
        if(x<340) g.first=max(0,g.first-6);
        else if(x>684) {if(g.first+6<listSize())g.first+=6;}
        else g.page=Play;
        return;
    }
    if(y<125 || y>=485) return;
    int i=g.first+(y-125)/60;
    if(i>=listSize()) return;
    if(g.page==Bag) {
        int id=bagIndex(i); if(id>=0) g.chosen=id;
        g.page=Play;
    } else if(g.page==Craft) craft(i);
    else if(g.page==Journal) {auto& q=quests[i];say(q.title,g.save.stage[i]==2?q.complete:q.intro);}
    else if(g.page==Map) {
        g.save.x=marks[i].x*.125f;g.save.z=marks[i].z*.125f;g.save.room=0;
        g.page=Play; g.nearby=-1;
    }
}
static void sample(CelerAppFrame& f) {
    int x=f.touchX,y=f.touchY;
    if(x>=0 && y>=0) {
        if(!g.touching) {
            g.downX=x;g.downY=y;g.prevX=x;g.prevY=y;g.dragged=false;
            if(g.page==Play && y>=95) {
                if(y>=503 && x>=300) {
                    static constexpr int actions[]={Use,Strike,Drink,Roll,Jump,Heavy};
                    g.action=actions[min(5,(x-300)/121)];
                } else if(x>=810 && y<490) g.action=Strike;
            }
        }
        int dx=x-g.downX, dz=y-g.downY;
        if(dx*dx+dz*dz>100) g.dragged=true;
        if(g.page==Play && g.downY>=95 && g.downX<410) {
            g.dx=dx;g.dz=dz;
        } else if(g.page==Play && g.downY>=95 && g.downY<500 && g.dragged)
            g.heading=(g.heading+(x-g.prevX)*62)&65535;
        g.prevX=x;g.prevY=y;
    } else if(g.touching) {
        if(!g.dragged && (g.page!=Play || g.downY<95)) g.button=1;
        else if(!g.dragged && g.downY<500 && g.downX>=410 && g.downX<810) g.action=Use;
        g.dx=g.dz=0;
    }
    g.touching=x>=0 && y>=0;
#ifdef CELER_APP_INPUT_V1
    auto* api=reinterpret_cast<CelerAppFrameInput*>(&f);
    if(f.bytes>=sizeof(*api) && api->inputAbi==CELER_APP_INPUT_V1) {
        api->requestInput=CELER_APP_INPUT_V1;
        for(unsigned i=0;i<api->keyCount && i<16;++i) {
            int k=api->keys[i].usage;
            int mask=k==4?1:k==7?2:k==26?4:k==22?8:0;
            if(api->keys[i].down) {
                g.keyMask|=mask;
                if(k==9 || k==40) g.action=Use;
                if(k==13) g.action=Strike;
                if(k==44) g.action=Jump;
                if(k==41) g.action=Back;
            } else g.keyMask&=~mask;
        }
        auto pad=api->pad;
        unsigned tap=pad.buttons&~g.padHeld;
        g.padHeld=pad.buttons;
        if(tap&1) g.action=g.page==Play?Jump:Use;
        if(tap&2) g.action=g.page==Play?Roll:Back;
        if(tap&4) g.action=Drink;
        if(tap&8) g.action=Heavy;
        if(tap&32) g.action=Strike;
        if(tap&16) g.action=Use;
        g.axisX=(int(bool(g.keyMask&2))-int(bool(g.keyMask&1))+int(bool(pad.dpad&2))-int(bool(pad.dpad&8)))*96.f+(size(float(pad.lx))>25?float(pad.lx):0);
        g.axisZ=(int(bool(g.keyMask&8))-int(bool(g.keyMask&4))+int(bool(pad.dpad&4))-int(bool(pad.dpad&1)))*96.f+(size(float(pad.ly))>25?float(pad.ly):0);
    }
#endif
}
static bool prepare(CelerAppFrame& f,unsigned& axes,unsigned& actions,bool first) {
    if(first) {
        Save saved{};
        g.slot=restore(f.storage,saved);
        g.nearby=-1;
    }
    if(g.button) {g.button=0;menu(g.downX,g.downY,f);}
    int action=g.action;g.action=None;
    if(action==Back) {if(g.page==Title) return true; g.page=Play;}
    if(action==Use && g.page!=Play) menu(512,350,f);
    else if(action==Use) use();
    if(action==Drink && g.chosen==potion && amount(potion) && g.save.hp<maxHp) {
        add(potion,-1); g.save.hp=min(maxHp,g.save.hp+40);
    }
    if(g.page==Play) {
        float x=g.axisX+g.dx,z=g.axisZ+g.dz;
        float m=32767.f/max(91.f,root(x*x+z*z));
        float c=cosine(g.heading),s=sine(g.heading);
        axes=uint16_t(int(clamp((x*c-z*s)*m,-32767.f,32767.f))) |
            uint32_t(int(clamp((x*s+z*c)*m,-32767.f,32767.f)))<<16;
        actions=(action==Strike?65536u:action==Heavy?16u<<21:action==Roll?2u<<21:action==Jump?4u<<21:0u);
        if((action==Strike || action==Heavy) && !g.cooldown) {
            int target=-1;float best=9;
            for(int i=0;i<lengthOf(g.mobs);++i) {
                auto& a=g.mobs[i]; if(!a.slot || !a.hp) continue;
                float d=dist(a.x,a.z,g.save.x,g.save.z);
                if(d<best) {best=d;target=i;}
            }
            if(target>=0) {
                auto& a=g.mobs[target];
                a.hp=max(0,a.hp-power*(action==Heavy?2:1));
                if(!a.hp) {questEvent(0,objects[a.slot-1].name);gain(30);add(gold,4);}
                g.hit=9;
            }
            g.cooldown=action==Heavy?20:10;
        }
    } else axes=actions=0;
    return false;
}
#include "world.h"
#include "hud.h"
} // namespace campaign
static void campaignHUD(CelerScreen& screen) {campaign::paint(screen);}
