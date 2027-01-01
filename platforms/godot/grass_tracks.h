#pragma once
// Included inside biome. Keep only the four texels read by each exported
// root. Inactive blades never need a texture clear, upload or spatial lookup.
// Coordinates are Godot X,Z (stored in x,y). The third component is pressure.
namespace tracks {
inline GDVector rootAt(const Object& field, const Vertex* v) {
    return {-field.pos.y-(v[0].y+v[1].y)/4096.f, -field.pos.x-(v[0].x+v[1].x)/4096.f, 0};
}

inline float smooth(float t) {
    t=clamp(t,0.f,1.f);
    return t*t*(3.f-2.f*t);
}

// Tracks.follow and Tracks._sweep. Keep the strongest footprint even when
// neighbouring impulses point in opposite directions. Never join teleports.
static inline void follow(State& s, const Object& field, GDVector* cells, GDVector& last,
                   Vec pos, bool active, float radius, float strength, float height,
                   float step, bool dodge) {
    float reachFromCamera=height<0 ? 18.f : 17.f;
    if (!active || size(s.eye.x-pos.x)>reachFromCamera || size(s.eye.y-pos.y)>reachFromCamera) { last.z=0; return; }
    GDVector b{-pos.y,-pos.x,0};
    GDVector a=last.z ? GDVector{last.x,last.y,0} : b;
    last={b.x,b.y,1};
    if (a.distance_squared_to(b)>4.f) a=b;
    GDVector motion=b-a;
    float length=motion.length();
    if (radius<0) radius=dodge ? .68f : .38f+.16f*smooth((length*30.f-1.f)/5.f);
    GDVector along=motion*(1.f/max(.000001f,motion.length_squared()));
    GDVector drag=motion*(length>.25f ? .5f/length : 2.f);
    const float reach=radius+step;
    const float left=min(a.x,b.x)-reach, right=max(a.x,b.x)+reach;
    const float low=min(a.y,b.y)-reach, high=max(a.y,b.y)+reach;
    unsigned count;
    auto* v=vertices(s,field,count);
    for (unsigned i=0;i+2<count;i+=3, cells+=4) {
        GDVector p=rootAt(field,v+i);
        if (p.x<left || p.x>right || p.y<low || p.y>high) continue;
        if (height>=0 && size(pos.z-field.pos.z-v[i].z/2048.f)>height) continue;
        const float x=(floorInt(p.x/step-.5f)+.5f)*step;
        const float y=(floorInt(p.y/step-.5f)+.5f)*step;
        for (int j=0;j<4;++j) {
            GDVector d=GDVector{x+(j&1)*step,y+(j>>1)*step,0}-a;
            d=d-motion*clamp(d.dot(along),0.f,1.f);
            float w=(1.f-smooth((d.length()/radius-.18f)/.82f))*strength;
            if (w<=0 || cells[j].z>=w) continue;
            auto push=(d.normalized()+drag).normalized();
            cells[j]={push.x,push.y,w};
        }
    }
}

// The RGBA8 footprint image is sampled bilinearly at the blade root.
// The shader sees the new pressure before the per-tick recovery decrement.
inline GDVector sample(GDVector* cells, GDVector p, float step, float decay) {
    float x=p.x/step-.5f, y=p.y/step-.5f;
    x-=floorInt(x); y-=floorInt(y);
    GDVector track{};
    for (int j=0;j<4;++j) {
        auto& c=cells[j];
        if (c.z<.005f) { c.z=0; continue; }
        float f=((j&1)?x:1-x)*((j&2)?y:1-y);
        track.x+=f*(int(128.5f+127.f*c.x*c.z)-128)/127.f;
        track.y+=f*(int(128.5f+127.f*c.y*c.z)-128)/127.f;
        track.z+=f*int(c.z*255.f+.5f)/255.f;
        c.z-=decay;
    }
    return track;
}

// Wind has already placed the tip using its rest height. The root pair
// remains immutable, including while several actors cross a single blade.
static inline void apply(State& s,const Object& field,GDVector* cells,float step,float decay) {
    unsigned count;
    auto* v=vertices(s,field,count);
    for (unsigned i=0;i+2<count;i+=3,cells+=4) {
        if (cells[0].z<=0 && cells[1].z<=0 && cells[2].z<=0 && cells[3].z<=0) continue;
        GDVector t=sample(cells,rootAt(field,v+i),step,decay);
        if (t.z<=0) continue;
        auto& tip=v[i+2];
        const int x=(v[i].x+v[i+1].x)/2, y=(v[i].y+v[i+1].y)/2;
        const int h=tip.z-v[i].z;
        float dx=(tip.x-x)*(1-t.z)-t.y*.96f*h;
        float dy=(tip.y-y)*(1-t.z)-t.x*.96f*h;
        float k=h/max(1.f,max(float(h),root(dx*dx+dy*dy)));
        tip.x=clamp(x+int(dx*k),-32768,32767);
        tip.y=clamp(y+int(dy*k),-32768,32767);
        tip.z-=int(.91f*h*t.z);
    }
}
} // namespace tracks
