#pragma once
// The same two triangles per cell as the VaelTerrain export. X and Z below
// are the inverse horizontal basis in cells per metre, in Godot coordinates.
struct GDTerrain {
    float xx,xz,zx,zz;
    c3d::Vec origin;
    int16_t height[17*17];

    // A move beyond a cropped map slides along its edge. Return whether
    // the requested horizontal position was inside, for the AI wall test.
    bool place(c3d::Vec& pos) const {
        using namespace c3d;
        const float x=origin.y-pos.y, z=origin.x-pos.x;
        float u=xx*x+xz*z, v=zx*x+zz*z;
        bool inside=size(u)<=8 && size(v)<=8;
        if (!inside) {
            u=clamp(u,-8.f,8.f);
            v=clamp(v,-8.f,8.f);
            const float inv=1.f/(xx*zz-xz*zx);
            pos.y=origin.y-(zz*u-xz*v)*inv;
            pos.x=origin.x-(xx*v-zx*u)*inv;
        }
        u+=8; v+=8;
        int col=min(int(u),15), row=min(int(v),15);
        auto h=height+row*17+col;
        u-=col; v-=row;
        float y=u+v<=1 ? h[0]+u*(h[1]-h[0])+v*(h[17]-h[0])
                       : h[18]+(1-u)*(h[17]-h[18])+(1-v)*(h[1]-h[18]);
        pos.z=origin.z+y*(1.f/2048);
        return inside;
    }
};
