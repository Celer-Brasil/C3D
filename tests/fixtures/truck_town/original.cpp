#include <cassert>
#include <cmath>
using namespace app;
extern "C" void rasterCameraPose(float *);
extern "C" float rasterMeshClearance(int,const float *,const float *,float *);
extern "C" float rasterTerrainDelta(float, float, float);

static void tap(int id) {
    assert(id && last[id].active);
    Rect box=last[id].box;
    assert(box.r>box.x && box.b>box.y);
    stepHost(17,(box.x+box.r)/2,(box.y+box.b)/2);
    stepHost(17);
}

int main() {
    frame.abi=CELER_APP_V1;
    frame.bytes=sizeof(frame);
    frame.width=frame.stride=1024;
    frame.height=600;
    frame.pixels=pixels;
    frame.log=logLine;
    frame.micros=micros;
    stepHost(0);
    stepHost(17);
    capture("menu.raw");
    int baseline=high, connections=linkCount;
    const char *cars[]={"MiniVan","TrailerTruck","TowTruck"};
    for (int run=0; run<3; ++run) {
        assert(!worldActive && !camera && !error && high==baseline);
        tap(find(root,"%Night"));
        char path[64];
        snprintf(path,sizeof path,"CarContainer/%s",cars[run]);
        fprintf(stderr,"Opening %s\n",path);
        tap(find(root,path));
        assert(worldActive && camera && !error);
        int town=nodes[root].next, body=find(town,"InstancePos/car/Body");
        assert(body && nodes[town].v[FIELD_mood].num()==3);
        int attached=0;
        for (auto &j:jointBindings) attached += j.node!=0;
        fprintf(stderr,"Attached %d joints\n",attached);
        assert(attached==(run==2 ? 6 : run));
        int l=find(body,"HeadlightL"), r=find(body,"HeadlightR");
        assert(l && r);
        for (int i=0;i<60;++i) stepHost(i%3==0?16:17);
        auto p=nodes[body].v[P_position];
        printf("VEHICLE %d %.7f %.7f %.7f %.7f\n",run,p.x,p.y,p.z,nodes[camera].v[P_fov].real());
        assert(std::isfinite(p.x) && p.x<36 && p.x>23 && p.y>7 && p.y<11);
        snprintf(path,sizeof path,"%s.raw",cars[run]);
        capture(path);
        for (int lamp:{l,r}) {
            assert(nodes[lamp].v[P_light_energy].real()==2);
            assert(truth(nodes[lamp].v[P_visible]));
        }
        stepHost(0, pads[5].x, pads[5].y);
        assert(strength("toggle_headlights") && !strength("turn_right"));
        stepHost(0);
        for (int i=1;i<=5;++i) {
            stepHost(50);
            collect();
            auto &v=nodes[l].v;
            printf("FADE %d %d %.8f %d\n",run,i,v[P_light_energy].real(),truth(v[P_visible]));
            assert(equal(v[P_light_energy],nodes[r].v[P_light_energy]));
            assert(equal(v[P_visible],nodes[r].v[P_visible]));
        }
        assert(!truth(nodes[l].v[P_visible]) && !nodes[l].v[P_light_energy].real());
        for (int i=0; i<3; ++i) {
            stepHost(0, pads[2].x, pads[2].y);
            assert(strength("cycle_camera") && !strength("turn_left"));
            stepHost(0, pads[2].x+1, pads[2].y);
            stepHost(0);
            if (i<2) {
                auto marker=find(body,i==0 ? "InteriorCameraPosition" : "TopDownCameraPosition");
                assert(marker);
                V a=transformAt(camera,true), b=transformAt(marker,true);
                auto near=[](V p, V q) {
                    return std::fabs(p.x-q.x)<.001f && std::fabs(p.y-q.y)<.001f && std::fabs(p.z-q.z)<.001f;
                };
                assert(near(a,b));
                for (int axis=0;axis<3;++axis)
                    assert(near(axisOf({BASIS,a.i,a.rx,a.ry,a.rz},axis),axisOf({BASIS,b.i,b.rx,b.ry,b.rz},axis)));
                float view[12];
                rasterCameraPose(view);
                assert(near(vec3(-view[1], view[2], -view[0]), b));
                V ahead = rotate(vec3(0,0,-1), vec3(b.rx,b.ry,b.rz));
                assert(near(vec3(-view[4], view[5], -view[3]), vec3(b.x+ahead.x,b.y+ahead.y,b.z+ahead.z)));
                V axes{BASIS,0,b.rx,b.ry,b.rz};
                assert(near(vec3(-view[7], view[8], -view[6]), axisOf(axes,0)));
                assert(near(vec3(-view[10], view[11], -view[9]), axisOf(axes,1)));
                // At the next physics tick the upstream top-down camera
                // resets its orientation in degrees, independently of the car.
                stepHost(17);
                if (i==1) {
                    rasterCameraPose(view);
                    assert(near(vec3(-view[7],view[8],-view[6]),vec3(-1,0,0)));
                    assert(near(vec3(-view[10],view[11],-view[9]),vec3(0,0,1)));
                }
                if (run==0) capture(i==0 ? "inside.raw" : "overhead.raw");
            }
            printf("CAMERA %d %d %d\n",run,nodes[camera].v[FIELD_camera_type].num(),
                   int(truth(nodes[camera].v[P_top_level])));
        }
        // These transparent pass-by buttons still receive a drag outside
        // the exported pads. The reverse pad covers the right-hand button.
        for (int x : {185, 512, 840, 968}) {
            stepHost(0, x, 300);
            assert(bool(strength("turn_left")) == (x==185));
            assert(bool(strength("reverse")) == (x==512 || x==968));
            assert(bool(strength("turn_right")) == (x==840));
        }
        stepHost(0);
        assert(!strength("reverse"));
        stepTouches(17, {{56, 300, 4, 1}, {968, 144, 7, 1}});
        assert(strength("turn_right") && strength("boost") && !strength("turn_left"));
        stepTouches(17, {{968, 144, 7, 1}});
        assert(!strength("turn_right") && strength("boost"));
        stepTouches(17, {});
        assert(!strength("boost"));
        tap(find(town,"%Back"));
        stepHost(17);
        assert(!worldActive && !camera && !error && high==baseline && linkCount==connections);
        for (auto &j:jointBindings) assert(!j.node);
        assert(!soundOpen && !queuedSamples);
    }
    // Slow presentation on the S31 reaches the eight-step physics cap.
    // Replay the climb, jump and descent. Check the *packed* terrain at the
    // suspension ray hit, not the wheel center or the undeformed source mesh.
    tap(find(root,"CarContainer/MiniVan"));
    int body=find(nodes[root].next,"InstancePos/car/Body");
    assert(body && worldActive);
    int contacts=0, airborne=0;
    float low=0, highDelta=0, sum=0;
    for (int i=0;i<95;++i) {
        stepHost(140);
        assert(!error && camera && worldActive);
        auto p=nodes[body].v[P_position];
        printf("ROUTE %d %.7f %.7f %.7f\n",i,p.x,p.y,p.z);
        // Sample the chassis independently. A wheel correction cannot fix
        // overhang below or beyond the collision box authored in the scene.
        float shell=1e6f;
        const float zero[]={0,0,0}, up[]={0,1,0};
        for (int slot=0; slot<BODY_COUNT; ++slot) if (states[slot].id==body) {
            for (auto mask=bodies[slot].meshes; mask; mask&=mask-1)
                rasterMeshClearance(ctzMask(mask),zero,up,&shell);
        }
        printf("SHELL %d %.7f\n",i,shell);
        int before=contacts;
        for (const auto &w:wheels) {
            if (!w.live() || states[w.slot].id!=body)
                continue;
            bool grounded=world((w.slot<<8)+152,w.index)!=0;
            printf("HUB %d %d %.7f %d\n",i,w.index,float(transformAt(w.id,true).y),grounded);
            if (!grounded) continue;
            const float point[] = {w.read(157),w.read(158),w.read(159)};
            const float normal[] = {w.read(160),w.read(161),w.read(162)};
            float tire = 1e6f, road = 1e6f;
            unsigned mask = wheelDefs[&w-wheels].meshes;
            for (; mask; mask &= mask-1)
                tire = fminf(tire,rasterMeshClearance(__builtin_ctz(mask),point,normal,&road));
            printf("TIRE %d %d %.7f\n",i,w.index,tire);
            printf("TREAD %d %d %.7f\n",i,w.index,road);
            float d=rasterTerrainDelta(point[0],point[1],point[2]);
            if (fabsf(d)>.05f)
                fprintf(stderr,"Terrain mismatch at frame %d wheel %d: %f m\n",i,w.index,d);
            assert(fabsf(d)<=.05f);
            low=fminf(low,d);
            highDelta=fmaxf(highDelta,d);
            sum+=fabsf(d);
            ++contacts;
        }
        // Side view of the same solved pose, without running another physics step.
        if (i==36 || i==56 || i==73) {
            const float view[]={-p.z-2.6f,-p.x,p.y+.60f, .9968f,0,-.08f, 0,-1,0};
            rasterCamera(view);
            int rect[]={0,0,1024,600};
            uint32_t ticks[6]{};
            assert(rasterDraw(&frame,rect,ticks));
            char name[46];
#ifdef C3D_WHEEL_FIT
            snprintf(name,46,"adjusted-%d.raw",i);
#else
            snprintf(name,46,"stock-%d.raw",i);
#endif
            capture(name);
        }
        airborne+=contacts==before;
        if (i==37 || i==74) capture(i==37 ? "climb.raw" : "descent.raw");
    }
    assert(contacts>180 && airborne>0 && nodes[body].v[P_position].x<5);
    printf("ROAD %d %d %.8f %.8f %.8f\n",contacts,airborne,low,highDelta,sum/contacts);
    tap(find(nodes[root].next,"%Back"));
    stepHost(17);
    assert(!worldActive && !error && high==baseline && linkCount==connections);
}
