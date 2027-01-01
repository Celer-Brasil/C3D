#pragma once
static Object& put(State& s,int i,int model,Vec pos,float scale,int yaw=0) {
    auto& o=s.object[i]; o={};
    o.mesh=model; o.clip=o.oldClip=o.parent=-1;
    o.scale=o.worldScale=scale; o.speed=1; o.mode=o.oldMode=AsPacked;
    o.yaw=yaw; o.pos=pos;
    return o;
}

static void ground(State& s,float base) {
    auto& p=g.save;
    const float step=p.room?1.8f:3.6f;
    int x=floorInt(p.x/step+.5f),z=floorInt(p.z/step+.5f);
    float cx=x*step,cz=z*step,cy=p.room?0:height(cx,cz);
    float scale=p.room?1.f:2.f;
    put(s,1,groundId,{p.z-cz,p.x-cx,cy-base},scale);
    static int lastX,lastZ,lastRoom=-1;
    if(x==lastX && z==lastZ && p.room==lastRoom) return;
    lastX=x;lastZ=z;lastRoom=p.room;
    auto& m=s.pack->mesh[groundId];
    auto* raw=(uint8_t*)s.pack;
    auto* verts=(Vertex*)(raw+m.vertAt);
    auto* faces=(Face*)(raw+m.faceAt);
    for(int j=0;j<17;++j) for(int i=0;i<17;++i) {
        float wx=cx-(j-8)*step,wz=cz-(i-8)*step;
        float h=p.room?0:height(wx,wz);
        auto& v=verts[17*(j+(j>8))+i];
        v.z=int(clamp((h-cy)*2048/scale,-32767.f,32767.f));
        if(j==8) verts[153+i].z=v.z;
        if(!i || !j) continue;
        int shade=int(((x-j)*173u+(z-i)*29u)%11u);
        bool road=size(wx+step*.5f)<2 || size(wz+step*.5f)<2;
        int color=p.room?0x623d26:road?0x825930:h<-.75f?0x164351:0x315c16;
        for(int k=0;k<2;++k) {
            auto& f=faces[32*(j-1)+2*(i-1)+k];
            f.r=(color>>16)+shade; f.g=(color>>8&255)+shade; f.b8=(color&255)+shade;
        }
    }
}

static void fence(State& s,float base,int& slot) {
    auto& p=g.save;
    if(p.room) return;
    for(auto& a:fences) {
        float x=a.x*.125f,z=a.z*.125f,u=a.u*.125f,v=a.v*.125f;
        if(p.x<min(x,u)-13 || p.x>max(x,u)+13 || p.z<min(z,v)-13 || p.z>max(z,v)+13) continue;
        float dx=u-x,dz=v-z,len=sq(dx)+sq(dz);
        if(len<.001f) continue;
        float t=clamp(((p.x-x)*dx+(p.z-z)*dz)/len,0.f,1.f);
        float fx=p.x-x-t*dx,fz=p.z-z-t*dz;
        float d=root(sq(fx)+sq(fz));
        if(d<.4f && d>.0001f) {
            p.x+=fx*(.4f/d-1); p.z+=fz*(.4f/d-1);
        }
        if(slot>=10) continue;
        float length=root(len);
        int parts=max(1,int(length+.5f));
        int yaw=vael::bearing({dx,0,dz});
        for(int i=max(0,int(t*parts)-10);i<parts && i<int(t*parts)+11 && slot<10;++i) {
            float ax=x+(i+.5f)*dx/parts,az=z+(i+.5f)*dz/parts;
            put(s,slot++,postId,{p.z-az,p.x-ax,height(ax,az)-base},length/parts,yaw);
        }
    }
}
static void visit() {
    auto& p=g.save;
    if(p.room) return;
    for(int i=0;i<lengthOf(quests);++i) {
        auto& q=quests[i];
        if(p.stage[i]!=1 || q.type!=2) continue;
        for(int a=0;a<q.len;++a) {
            auto& v=visits[q.begin+a];
            if(dist(p.x,p.z,v.x*.125f,v.z*.125f)<sq(float(v.r))) p.progress[i]|=1<<a;
        }
    }
}
static void spawn(int id,float x,float z) {
    Monster* free=nullptr;
    for(auto& a:g.mobs) {
        if(a.slot==id+1) return;
        if(!a.slot) free=&a;
    }
    if(free) *free={id+1,types[objects[id].data].hp,10,0,x,z};
}
static void update(CelerAppFrame&, State& s) {
    static Page previous=Title;
    if(previous!=g.page) {
        s.valid=0;
        previous=g.page;
    } else if(g.page==Play) {
        GDOverlay<State>::invalidate(s,31,406,710,584);
        GDOverlay<State>::invalidate(s,362,60,663,102);
    }
    auto& v=s.scripts.level0;
    auto& p=g.save;
    int ticks=clamp(int(v.tick30-g.steps),0,3);
    g.steps=v.tick30;
    if(g.page!=Play) ticks=0;
    else {
        p.x=clamp(p.x-s.object[0].pos.y,-float(radius),float(radius));
        p.z=clamp(p.z-s.object[0].pos.x,-float(radius),float(radius));
        g.cooldown=max(0,g.cooldown-ticks);
        g.clock+=ticks; p.seconds+=g.clock/3; g.clock%=3;
        visit();
    }
    g.hit=max(0,g.hit-1);g.alert=max(0,g.alert-1);
    s.object[0].pos={};v.hero.at={};
    float c=cosine(g.heading),sn=sine(g.heading);
    float base=p.room?0:height(p.x,p.z);
    int slot=2;
    fence(s,base,slot);
    ground(s,base);
    s.eye={-5.6f*c,5.6f*sn,4.3f};
    s.target={1.5f*c,-1.5f*sn,.9f};
    s.focal=.78f; s.skyTop=0x497d9d; s.skyBottom=0xdadcc3;
    s.visibleMask=~ObjectMask(0);
    for(auto& a:g.mobs) if(a.slot && (p.room || dist(p.x,p.z,a.x,a.z)>sq(32))) a={};
    struct Candidate {int id; float d;};
    Candidate list[24];
    int n=0;g.nearby=-1;float near=9;
    for(auto& cell:sectors) {
        if(cell.room!=p.room || size(p.x-(cell.x*32+16))>42 || size(p.z-(cell.z*32+16))>42) continue;
        for(int i=cell.first;i<cell.first+cell.count;++i) {
            auto& o=objects[i];
            float x=o.x*.125f,z=o.z*.125f,dx=x-p.x,dz=z-p.z,d=sq(dx)+sq(dz);
            if(d>sq(26) || (o.kind!=Prop && gone(i))) continue;
            if(o.kind==EnemyUnit) {spawn(i,x,z);continue;}
            if(o.kind!=Prop && o.kind!=Tree && o.kind!=Boss && d<near) {
                near=d;g.nearby=i;
            }
            float forward=dx*sn-dz*c, side=dx*c+dz*sn;
            if(forward< -3 || size(side)>5+forward*.85f) continue;
            if((o.kind==Prop || o.kind==Tree) && forward<0 && size(side)<1.7f) continue;
            float score=(o.kind==Prop || o.kind==Tree)?d:d*.55f;
            int j=n;
            if(n==lengthOf(list) && score>=list[n-1].d) continue;
            if(j<lengthOf(list)) ++n;
            else --j;
            while(j && score<list[j-1].d) {list[j]=list[j-1];--j;}
            list[j]={i,score};
        }
    }
    int budget=1800;
    auto show=[&](const Entry& o,float x,float z,int yaw) {
        int cost=s.pack->mesh[o.model].faces;
        if(cost>budget || slot>=kObjects) return;
        budget-=cost;
        put(s,slot++,o.model,{p.z-z,p.x-x,(p.room?0:height(x,z))-base},o.scale/256.f,yaw);
    };
    for(auto& a:g.mobs) if(a.slot && a.hp>0) {
        auto& o=objects[a.slot-1];auto& e=types[o.data];
        for(int step=0;step<ticks;++step) {
            float dx=p.x-a.x,dz=p.z-a.z,d=root(sq(dx)+sq(dz));
            if(a.wait) --a.wait;
            if(a.wind) {
                if(!--a.wind && d<e.reach*.01f+.5f && !v.hero.dodge && v.hero.guard<=0)
                    p.hp=max(0,int(p.hp)-e.damage);
            } else if(d<e.reach*.01f+.25f) {
                if(!a.wait) {a.wind=max(1,e.windup);a.wait=e.cooldown+a.wind;}
            } else if(d<e.aggro) {
                float speed=e.speed/(3000.f*d);
                a.x+=dx*speed;a.z+=dz*speed;
            }
        }
        show(o,a.x,a.z,vael::bearing({p.x-a.x,0,p.z-a.z})-32768);
    }
    for(int j=0;j<n;++j) {
        auto& o=objects[list[j].id];show(o,o.x*.125f,o.z*.125f,o.yaw);
    }
    for(;slot<kObjects;++slot) s.object[slot].mesh=-1;
    if(g.page==Play && !p.hp) g.page=Death;
    v.hero.hp=g.page==Title?maxHp:p.hp;
}
