// Included only for scenes with procedural motion. The C3M resides in the
// private writable arena. These meshes never share vertices with static props.
namespace biome {
// Sweep the third-person arm against the same XY walls as core_sight.
static inline float armLength(const State& s, Vec center, Vec arm) {
    float fraction=1;
    for (int i=0; i<s.solids; ++i) {
        float a=0,b=fraction;
        for (int k=0;k<2 && a<=b;++k) {
            const float p=k?center.y:center.x, d=k?arm.y:arm.x;
            const float low=s.solid[i][k]-.12f-p, high=s.solid[i][k+2]+.12f-p;
            if (size(d)<1.e-5f) { if (low>0 || high<0) a=2; continue; }
            const float start=low/d, end=high/d;
            a=upper(a,lower(start,end));
            b=lower(b,upper(start,end));
        }
        if (a<=b && a>0) fraction=a;
    }
    return max(.05f,fraction);
}

static inline Vertex* vertices(State& s, const Object& o, unsigned& count) {
    const Mesh& m = s.pack->mesh[o.mesh];
    count = m.verts;
    return reinterpret_cast<Vertex*>(reinterpret_cast<uint8_t*>(const_cast<Pack*>(s.pack)) + m.vertAt);
}

#include "grass_tracks.h"

static inline void grass(State& s, Object& o, unsigned tick, float x, float y, const int16_t* rest=nullptr) {
    unsigned count;
    Vertex* v = vertices(s, o, count);
    for (unsigned i = 2; i < count; i += 3) {
        if (rest) v[i].z=rest[i/3];
        const int a = (v[i-1].x + v[i-2].x) / 2;
        const int b = (v[i-1].y + v[i-2].y) / 2;
        const float bend = (v[i].z-v[i-1].z) * .55f * sine(int((tick*724u + a*4u + b*3u) & 65535u));
        v[i].x = clamp(a+int(x*bend), -32768, 32767);
        v[i].y = clamp(b+int(y*bend), -32768, 32767);
    }
}

// Static daily track in flash. Values are sampled in the addon's world on the
// host. Positions and energies remain linear between consecutive samples.
struct SkySample {
    uint32_t top,horizon,ambient,sun;
    int16_t sx,sy,sz,mx,my,mz;
    uint16_t solar,lunar;
    int16_t wx,wz;
    uint8_t gust,storm,rain,snow;
    uint16_t at;
};
static_assert(sizeof(SkySample)==44);
constexpr unsigned minute=60u*30*1000, day=1440u*minute;

template<class Clock>
inline bool advanceSky(const SkySample* track,Clock& c,unsigned speed,float start) {
    unsigned previous=c.time/minute;
    c.time+=speed;
    if (c.time>=day) { c.time-=day; c.key=0; }
    c.hour=start+c.time*(1.f/(60*minute));
    if (c.hour>=24) c.hour-=24;
    unsigned now=c.time/minute;
    if (previous==now) return false;
    while (now>=track[c.key+1].at) ++c.key;
    auto& a=track[c.key];
    auto& b=track[c.key+1];
    float t=float(now-a.at)/float(b.at-a.at);
    c.x=gdLerp(a.wx,b.wx,t)*(1.f/256);
    c.z=gdLerp(a.wz,b.wz,t)*(1.f/256);
    c.gust=gdLerp(a.gust,b.gust,t)*(1.f/255);
    c.storm=a.storm;
    c.rain=int(gdLerp(a.rain,b.rain,t)+.5f);
    c.snow=int(gdLerp(a.snow,b.snow,t)+.5f);
    return true;
}

static inline unsigned mixRGB(unsigned a,unsigned b,float t) {
    unsigned rgb=0;
    for (int i=0;i<24;i+=8)
        rgb|=unsigned(gdLerp((a>>i)&255,(b>>i)&255,t)+.5f)<<i;
    return rgb;
}

static inline Vec radiance(unsigned rgb,float power) {
    auto component=[=](unsigned value) {
        float x=(value&255)*(1.f/255);
        return power*x*x;
    };
    return {component(rgb>>16),component(rgb>>8),component(rgb)};
}

static inline void illuminateSky(State& s,const SkySample* track,unsigned time,unsigned index,int sun,int moon,unsigned moonColor,float gain) {
    auto& a=track[index];
    auto& b=track[index+1];
    float t=float(time/minute-a.at)/float(b.at-a.at);
    s.skyTop=mixRGB(a.top,b.top,t);
    s.skyBottom=mixRGB(a.horizon,b.horizon,t);
    s.ambient=radiance(mixRGB(a.ambient,b.ambient,t),gain);
    auto lamp=[](Light& light,Vec direction,Vec rgb) {
        light.direction=unit(direction);
        light.r=rgb.x; light.g=rgb.y; light.b=rgb.z;
    };
    lamp(s.light[sun],{gdLerp(a.sx,b.sx,t),gdLerp(a.sy,b.sy,t),gdLerp(a.sz,b.sz,t)},
         radiance(mixRGB(a.sun,b.sun,t),gdLerp(a.solar,b.solar,t)*(1.f/1024)));
    lamp(s.light[moon],{gdLerp(a.mx,b.mx,t),gdLerp(a.my,b.my,t),gdLerp(a.mz,b.mz,t)},
         radiance(moonColor,gdLerp(a.lunar,b.lunar,t)*(1.f/1024)));
    // Refresh the background once per buffer, even on a change in light
    // direction alone. The caller rebuilds the static diffuse cache once.
#ifdef C3D_RETAIN_SIX
    if (s.pixelScale==6 && s.w==176 && s.h==100) s.relight=3;
    else
#endif
        s.valid=0;
#ifdef C3D_STATIC_LAYER
    s.layerReady=false;
#endif
#ifdef C3D_SWAY
    s.sway.ready=false;
#endif
}

template<class Clock>
inline void blades(State& s,Object& o,unsigned tick,const Clock& c,float gain,const int16_t* rest=nullptr) {
    float length=root(c.x*c.x+c.z*c.z);
    float speed=clamp(.18f*min(length,6.f)+.32f*c.gust,.14f,1.f);
    float k=length>0?-min(1.f,gain*speed)/length:0;
    grass(s,o,tick,k*c.z,k*c.x,rest);
}

#ifdef C3D_SHALLOW
static inline void shallow(State& s, Object& o, GDVector* cells, GDVector* changes,
                           const float* bed, const GDVector* exterior, float dx, float ax, float ay) {
    auto squareRoot = [](float v) { return root(v); };
    fluid::ShallowStep<GDVector,decltype(squareRoot)> solver{
        9,dx,bed,cells,changes,exterior,squareRoot};
    solver.step(1.f/30.f,4);
    unsigned count;
    Vertex* v = vertices(s,o,count);
    if (count!=81) return;
    auto height = [&](int i) { return cells[i].x+bed[i]; };
    for (int z=0; z<9; ++z) for (int x=0; x<9; ++x) {
        int i=z*9+x;
        float gx=height(x?i-1:i)-height(x<8?i+1:i);
        float gz=height(z?i-9:i)-height(z<8?i+9:i);
        // Godot local X,Z projected on C3D's horizontal plane.
        Vec n=unit({ax*gx+ay*gz,ay*gx-ax*gz,2*dx});
        v[i].z=int(clamp(height(i)*2048.f,-32768.f,32767.f));
        v[i].nx=int(127*n.x);
        v[i].ny=int(127*n.y);
        v[i].nz=int(127*n.z);
    }
}
#endif

static inline void water(State& s, Object& o, unsigned tick, float depth, float width) {
    unsigned count;
    Vertex* v = vertices(s, o, count);
    const float amplitude = min(.026f, depth*.12f);
    const float k = 32.f/width;
    for (unsigned i=0; i<count; ++i) {
        const int phase = int((tick*1100u)&65535u) + int(k*v[i].x + k*.6f*v[i].y);
        v[i].z = int((depth + amplitude*sine(phase))*2048.f);
        v[i].nx = int(-25.f*amplitude*k*cosine(phase));
        v[i].ny = int(v[i].nx*.6f);
    }
}

} // namespace biome
