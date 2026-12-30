// Física 2D do perfil CLRN. Nenhum ponteiro sai do módulo. A ligação com o
// Duktape usa inteiros com sinal Q16.16 (Q2.30 para seno e cosseno).
#include <stdint.h>

namespace {
constexpr int bodiesMax=30, shapesMax=256, slidesMax=8;
constexpr float eps=1e-7f;
struct V {
    float x,y;
    V operator+(V v) const { return {x+v.x,y+v.y}; }
    V operator-(V v) const { return {x-v.x,y-v.y}; }
    V operator*(float k) const { return {x*k,y*k}; }
    V perp() const { return {-y,x}; }
    V turn(V v) const { return {x*v.x-y*v.y,y*v.x+x*v.y}; }
    float dot(V v) const { return x*v.x+y*v.y; }
    float len2() const { return dot(*this); }
    V slide(V n) const { float t=dot(n); return t<0?*this-n*t:*this; }
};
float absf(float x) { return x<0?-x:x; }
float small(float a,float b) { return a<b?a:b; }
float large(float a,float b) { return a>b?a:b; }
float root(float a) {
#ifdef __riscv
    float r;
    asm("fsqrt.s %0,%1":"=f"(r):"f"(a));
    return r;
#else
    return __builtin_sqrtf(a);
#endif
}
struct Shape {
    V local,axis,p,u,v,ext;
    float w,h,r;
    uint32_t layer,mask;
    bool oneWay;
    float support(V d) const { return w*absf(u.dot(d))+h*absf(v.dot(d))+r; }
    void update(V pos,V rot) {
        p=pos+rot.turn(local);
        u=rot.turn(axis); v=u.perp();
        ext={support({1,0}),support({0,1})};
    }
};
struct Contact {
    int other;
    V normal,travel,remainder,point;
};
struct Body {
    V p,rot,vel,up,anchor,platformVel,floor,wall;
    float angle,anchorAngle,margin,snap,limit;
    int start,count,base,slides,maxSlides,leave;
    uint32_t platforms;
    bool area,monitorable,grounded,stop,ceiling;
    Contact hits[slidesMax],probe;
};
Shape shapes[shapesMax];
Body bodies[bodiesMax];
int bodyCount,shapeCount;
float dt;

void sync(Body& b) {
    for (int i=b.start;i<b.start+b.count;++i) shapes[i].update(b.p,b.rot);
}
void shift(Body& b,V v) {
    b.p=b.p+v;
    for (int i=b.start;i<b.start+b.count;++i) shapes[i].p=shapes[i].p+v;
}
struct Hit {
    float t,depth;
    V n;
};
// SAT contínuo. A ordem dos eixos desempata contatos na mesma fração do passo.
bool boxes(const Shape& a,const Shape& b,V m,Hit& hit) {
    V d=a.p-b.p;
    V axes[]={a.u,a.v,b.u,b.v};
    float entry=-1e30f,exit=1e30f,depth=1e30f;
    V normal={},push={};
    for (V axis:axes) {
        float radius=a.support(axis)+b.support(axis);
        float x=d.dot(axis),speed=m.dot(axis),pen=radius-absf(x);
        if (pen<depth) { depth=pen; push=axis*(x<0?-1.f:1.f); }
        if (absf(speed)<eps) {
            if (pen<=eps) return false;
            continue;
        }
        float near=((speed<0?radius:-radius)-x)/speed;
        float far=((speed<0?-radius:radius)-x)/speed;
        if (near>entry) { entry=near;normal=axis*(speed<0?1.f:-1.f); }
        exit=small(exit,far);
        if (exit<entry || exit<=0 || entry>1) return false;
    }
    if (depth>eps) hit={0,depth,push};
    else if (entry < -eps) return false;
    else hit={large(0,entry),0,normal};
    return true;
}
// O retângulo expandido por um disco tem quatro arestas e quatro arcos.
bool rounded(const Shape& c,const Shape& b,V m,Hit& hit) {
    V d=c.p-b.p;
    float x=d.dot(b.u),y=d.dot(b.v),dx=m.dot(b.u),dy=m.dot(b.v);
    float w=b.w,h=b.h,r=c.r+b.r;
    float px=x-small(w,large(-w,x)),py=y-small(h,large(-h,y));
    float len=root(px*px+py*py);
    if (len<r-eps) {
        if (len>eps) hit={0,r-len,b.u.turn({px/len,py/len})};
        else if (w-absf(x)<h-absf(y)) hit={0,r+w-absf(x),b.u*(x<0?-1.f:1.f)};
        else hit={0,r+h-absf(y),b.v*(y<0?-1.f:1.f)};
        return true;
    }
    float vv=m.len2();
    if (vv<eps*eps) return false;
    hit.t=2;
    for (int i=-1;i<=1;i+=2) {
        if (dx*i<0) {
            float t=(i*(w+r)-x)/dx;
            if (t>=-eps && t<=1 && t<hit.t && absf(y+t*dy)<=h)
                hit={large(0,t),0,b.u*float(i)};
        }
        if (dy*i<0) {
            float t=(i*(h+r)-y)/dy;
            if (t>=-eps && t<=1 && t<hit.t && absf(x+t*dx)<=w)
                hit={large(0,t),0,b.v*float(i)};
        }
        for (int j=-1;j<=1;j+=2) {
            float vx=x-i*w,vy=y-j*h,proj=vx*dx+vy*dy;
            float disc=proj*proj-vv*(vx*vx+vy*vy-r*r);
            if (disc<=0 || proj>=0) continue;
            float t=(-proj-root(disc))/vv;
            if (t>=-eps && t<=1 && t<hit.t && (vx+dx*t)*i>=-eps && (vy+dy*t)*j>=-eps)
                hit={large(0,t),0,b.u.turn({(vx+dx*t)/r,(vy+dy*t)/r})};
        }
    }
    return hit.t<=1;
}
bool sweep(const Shape& a,const Shape& b,V m,Hit& h) {
    if (absf(a.p.x-b.p.x)>a.ext.x+b.ext.x+absf(m.x) ||
        absf(a.p.y-b.p.y)>a.ext.y+b.ext.y+absf(m.y)) return false;
    if (a.r) return rounded(a,b,m,h);
    if (!b.r) return boxes(a,b,m,h);
    if (!rounded(b,a,m*(-1),h)) return false;
    h.n=h.n*(-1);
    return true;
}
uint32_t overlap(const Body& a) {
    uint32_t bits=0;
    for (int i=0;i<bodyCount;i++) {
        const Body& b=bodies[i];
        if (&a==&b || (b.area && !b.monitorable)) continue;
        for (int j=a.start;j<a.start+a.count && !(bits&(1u<<i));j++) {
            for (int k=b.start;k<b.start+b.count;k++) {
                Hit hit;
                if ((shapes[j].mask&shapes[k].layer) && sweep(shapes[j],shapes[k],{},hit)) {
                    bits|=1u<<i;
                    break;
                }
            }
        }
    }
    return bits;
}
bool collide(Body& a,V m,Contact& out,float margin,int ignore=-1,bool test=false) {
    Hit best={2,0,{}};
    int other=-1,source=-1;
    for (int i=0;i<bodyCount;i++) {
        const Body& b=bodies[i];
        if (&a==&b || b.area || i==ignore) continue;
        for (int j=b.start;j<b.start+b.count;j++) {
            const Shape& s=shapes[j];
            for (int k=a.start;k<a.start+a.count;k++) {
                const Shape& t=shapes[k];
                if (!(t.mask&s.layer) && !(s.mask&t.layer)) continue;
                Hit h;
                if (!sweep(t,s,m,h)) continue;
                if (s.oneWay && (h.n.dot(s.v)>-0.999f || m.dot(s.v)<=0)) continue;
                if (h.t<best.t || (h.t==best.t && h.depth>best.depth)) {
                    best=h;other=i;source=k;
                }
            }
        }
    }
    if (other<0) {
        if (!test) shift(a,m);
        return false;
    }
    float gap=a.up.dot(best.n)>1-eps && !best.depth?small(margin,0.0125f):margin;
    const Shape& s=shapes[source];
    out.other=other;
    out.normal=best.n;
    out.travel=m*best.t+best.n*(best.depth+gap);
    out.remainder=m*(1-best.t);
    out.point=s.p+out.travel-best.n*s.support(best.n);
    if (!test) shift(a,out.travel);
    return true;
}
bool floorHit(const Body& b,V n) { return b.grounded && n.dot(b.up)>=b.limit; }
void land(Body& b,const Contact& hit) {
    const Body& other=bodies[hit.other];
    b.floor=hit.normal;
    b.vel=b.vel.slide(b.up);
    if (other.count && (shapes[other.start].layer & b.platforms)) {
        b.base=hit.other;
        b.anchor=other.p;
        b.anchorAngle=other.angle;
    }
}
uint32_t move(Body& b) {
    int base=b.base;
    bool grounded=b.floor.len2()>0;
    V inherited={},motion=b.vel*dt;
    b.floor={};b.wall={};b.ceiling=false;b.base=-1;b.slides=0;
    if (base>=0) {
        const Body& platform=bodies[base];
        float turn=platform.angle-b.anchorAngle;
        constexpr float pi=3.141592653589793f;
        turn-=int(turn/(2*pi))*2*pi;
        if (turn>pi) turn-=2*pi;
        if (turn<-pi) turn+=2*pi;
        V carry=platform.p-b.anchor+(b.p-b.anchor).perp()*turn;
        inherited=carry*(1/dt);
        if (carry.len2()>eps*eps) collide(b,carry,b.probe,b.margin,base);
    }
    while (b.slides<b.maxSlides && motion.len2()>eps*eps) {
        Contact& hit=b.hits[b.slides];
        if (!collide(b,motion,hit,b.margin)) break;
        ++b.slides;
        V n=hit.normal;
        motion=hit.remainder.slide(n);
        if (floorHit(b,n)) {
            land(b,hit);
            if (b.stop && b.vel.len2()<eps) break;
        } else {
            if (floorHit(b,n*(-1))) b.ceiling=true;
            else b.wall=n;
            if (!b.grounded || absf(n.dot(b.up))<eps || b.ceiling) b.vel=b.vel.slide(n);
        }
    }
    if (grounded && !b.floor.len2() && b.vel.dot(b.up)<=0 && b.snap>0 &&
        collide(b,b.up*(-b.snap),b.probe,b.margin,-1,true) && floorHit(b,b.probe.normal)) {
        shift(b,b.probe.travel);
        land(b,b.probe);
    }
    b.platformVel=b.base==base?inherited:V{};
    if (!b.floor.len2() && b.leave!=2 && base>=0) {
        if (b.wall.len2()) inherited=inherited-b.wall*inherited.dot(b.wall);
        if (b.leave==1) inherited=inherited.slide(b.up);
        b.vel=b.vel+inherited;
    }
    return b.slides | (b.floor.len2()?16:0) | (b.wall.len2()?32:0) | (b.ceiling?64:0);
}

// Chave = 256 * índice + comando. Cada corpo recebe suas formas consecutivas
// na inicialização. Apenas poses animadas e velocidades atravessam a ponte.
uint32_t pack(float v) {
    v=small(32767.998f,large(-32768.f,v));
    return uint32_t(int32_t(v*65536.f+(v<0?-0.5f:0.5f)));
}
uint32_t component(V v,int op) { return pack((op&1)?v.y:v.x); }
V probeMotion;
float probeMargin;
} // namespace

extern "C" __attribute__((aligned(4),no_reorder)) uint32_t core_world(void*,int32_t key,int32_t arg) {
    int op=key&255,id=key>>8;
    constexpr uint32_t invalid=0xffffffffu;
    if (!key) {
        if (arg<1 || arg>1000) return invalid;
        dt=1.f/arg;
        bodyCount=shapeCount=0;
        return 1;
    }
    if (id<0 || id>=bodiesMax) return invalid;
    Body& b=bodies[id];
    if (op==1) {
        if (id!=bodyCount || !dt) return invalid;
        ++bodyCount;
        b={}; b.start=shapeCount;b.base=-1;
        b.area=arg&1; b.monitorable=arg&2;
        b.grounded=arg&4; b.stop=arg&8;
        b.leave=(arg>>4)&3;
        b.maxSlides=(arg>>8)&15;
        if (b.maxSlides>slidesMax) b.maxSlides=slidesMax;
        return 1;
    }
    if (id>=bodyCount) return invalid;
    float f=float(arg)/65536.f;
    if (op==2) {
        if (id!=bodyCount-1 || shapeCount>=shapesMax) return invalid;
        Shape& s=shapes[shapeCount++];
        s={};s.oneWay=arg!=0;
        ++b.count;
        return 1;
    }
    if (op>=3 && op<=11) {
        if (!b.count) return invalid;
        Shape& s=shapes[b.start+b.count-1];
        switch (op) {
            case 3: s.local.x=f;break;
            case 4: s.local.y=f;break;
            case 5: s.w=f;break;
            case 6: s.h=f;break;
            case 7: s.r=f;break;
            case 8: s.axis.x=float(arg)/1073741824.f;break;
            case 9: s.axis.y=float(arg)/1073741824.f;break;
            case 10: s.layer=arg;break;
            case 11: s.mask=arg;break;
        }
        return 1;
    }
    switch (op) {
        case 12: b.p.x=f;break;
        case 13: b.p.y=f;sync(b);break;
        case 14: b.angle=float(arg)/1048576.f;break;
        case 15: b.rot.x=float(arg)/1073741824.f;break;
        case 16: b.rot.y=float(arg)/1073741824.f;sync(b);break;
        case 17: b.margin=f;break;
        case 18: b.snap=f;break;
        case 19: b.limit=float(arg)/1073741824.f;break;
        case 20: b.up.x=f;break;
        case 21: b.up.y=f;break;
        case 22: b.platforms=arg;break;
        case 23: return overlap(b);
        case 24: b.vel.x=f;break;
        case 25: b.vel.y=f;return move(b);
        case 26: case 27: return component(b.p,op);
        case 28: case 29: return component(b.vel,op);
        case 30: case 31: return component(b.floor,op);
        case 32: case 33: return component(b.wall,op);
        case 34: case 35: return component(b.platformVel,op);
        case 36: probeMotion.x=f;break;
        case 37: probeMotion.y=f;break;
        case 38: probeMargin=f;break;
        case 39: return collide(b,probeMotion,b.probe,probeMargin,-1,arg!=0);
        case 40: case 41:
            for (int i=b.start;i<b.start+b.count;i++) {
                if (op==40) shapes[i].layer=arg;
                else shapes[i].mask=arg;
            }
            break;
        default: {
            if (arg < -1 || arg>=b.slides) return invalid;
            const Contact& c=arg<0?b.probe:b.hits[arg];
            switch (op) {
                case 42: return c.other;
                case 44: case 45: return component(c.normal,op);
                case 46: case 47: return component(c.travel,op);
                case 48: case 49: return component(c.remainder,op);
                case 50: case 51: return component(c.point,op);
                default: return invalid;
            }
        }
    }
    return 1;
}
