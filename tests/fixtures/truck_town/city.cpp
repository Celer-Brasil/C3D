#include <cassert>
using namespace app;
static void tap(int id) {
    assert(id && last[id].active);
    Rect r = last[id].box;
    assert(r.r>r.x && r.b>r.y);
    stepHost(17,(r.x+r.r)/2,(r.y+r.b)/2);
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
    int mute=find(root,"%Mute"), volume=find(root,"%Volume");
    assert(mute && volume && !buses[0].muted);
    float master=buses[0].gain;
    assert(master>.47f && master<.5f);
    tap(mute);
    assert(buses[0].muted);
    tap(mute);
    assert(!buses[0].muted);
    tap(volume);
    assert(buses[0].gain>.48f && buses[0].gain<.52f);
    write(node(volume),P_value,number(master));
    int menuHigh=high;
    int menuLinks=linkCount;
    for(int run=0;run<3;++run) {
        assert(!worldActive && !camera && high==menuHigh && linkCount==menuLinks);
        assert(!length(groupMembers(text("car"))));
        assert(focusOwner && focusOwner==find(root,"CarContainer/MiniVan"));
        assert(!truth(nodes[find(root,"%SDFGI")].v[P_visible]));
        tap(find(root,run==0?"%Night":"%Day"));
        tap(find(root,"CarContainer/MiniVan"));
        // The town is mounted by frame_post_draw after painting the loading panel.
        assert(last[find(root,"%LoadingPanel")].active);
        capture("loading.raw");
        assert(worldActive && camera && !truth(nodes[root].v[P_visible]));
        assert(!focusOwner);
        int town=nodes[root].next;
        assert(town && nodes[town].parent==viewportRoot);
        assert(nodes[town].v[FIELD_mood].num()==(run==0?3:1));
        int body=find(town,"InstancePos/car/Body");
        assert(body && bodyFor[body]>=0 && wheels[0].id && wheels[0].live());
        auto &fields=nodes[body].v;
        assert(fields[P_position].x>35 && fields[P_position].y>8);
        for(int i=0;i<60;++i) stepHost(i%3==0?16:17);
        auto pos=fields[P_position];
        printf("%d %.7f %.7f %.7f\n",int(nodes[town].v[FIELD_mood].num()),pos.x,pos.y,pos.z);
        assert(pos.x<34 && pos.x>30 && pos.z>14 && pos.z<15 && pos.y>8.7f);
        capture("game.raw");
        int engine=find(body,"EngineSound"), ambient=find(town,"AmbientSound"), listener=find(body,"AudioListener3D");
        assert(engine && ambient && listener && soundListener()==listener);
        auto duration=[](int id) { return soundClips[nodes[id].v[P_stream].i].count/11025.; };
        assert(soundSamples>11025 && soundNonzero>5000 && soundOpen);
        V cars=groupMembers(text("car"));
        assert(length(cars)==1 && idOf(at(cars,0))==body);
        // The deferred mood setter reassigns the stream, stopping autoplay as in Godot.
        assert(truth(nodes[engine].v[P_playing]) && !truth(nodes[ambient].v[P_playing]));
        builtin(node(ambient), M_play, {});
        assert(truth(nodes[ambient].v[P_playing]));
        printf("AUDIO %d %.7f %.7f %.7f 1\n",int(nodes[town].v[FIELD_mood].num()),
               nodes[engine].v[P_pitch_scale].real(),duration(engine),duration(ambient));
        if (run==0) {
#if APP_PROFILE
            // The selector must use the source budget, independent of the post-clip buffer.
            assert(stats.peakSubmitted > 5600 && stats.peakSubmitted <= 12000);
            assert(stats.dropped == 0);
#endif
            static_assert(WITH_PARTICLES && TRAIL_COUNT == 1 && TRAIL_POINTS == 125);
            int exhaust = find(body, "CPUParticles3D");
            assert(exhaust && trailState[0].id == exhaust);
            assert(trailState[0].live >= 99 && trailState[0].live <= 101);
            const auto &first = trailPoints[0];
            assert(first.age > .98f && first.age <= 1.01f);
            assert(first.velocity.y > 0 && __builtin_fabsf(first.slowdown - .05f) < .0001f);
            static uint16_t smoke[1024 * 600];
            stepHost(0);
            memcpy(smoke, pixels, sizeof pixels);
            int world=find(town,"WorldEnvironment"), sun=find(town,"DirectionalLight3D");
            assert(world && sun);
            const char *names[]={"morning.raw","day.raw","sunset.raw","night.raw"};
            for (int mode=-1; mode<4; ++mode) {
                if (mode>=0) {
                    write(node(town), FIELD_mood, integer(mode));
                    stepHost(0);
                    capture(names[mode]);
                    assert((mode==3) == !memcmp(smoke,pixels,sizeof pixels));
                }
                V env=read(node(world),P_environment);
                printf("CLIP %d %.7f\n",int(nodes[town].v[FIELD_mood].num()),duration(ambient));
                V mat=read(read(env,P_sky),P_sky_material);
                assert(mat.t==SKY_MATERIAL && mat.i>=1 && mat.i<=4);
                const auto &colors=skyColors[mat.i-1];
                auto &light=nodes[sun].v;
                V axis=rotate(vec3(0,0,-1),light[P_rotation]);
                printf("ENV %d %u %u %u %u %u %.7f %.7f %.7f %.7f\n",
                       int(nodes[town].v[FIELD_mood].num()),colors[64],colors[0],colors[129],
                       unsigned(read(env,P_fog_light_color).i),unsigned(light[P_light_color].i),
                       light[P_light_energy].real(),axis.x,axis.y,axis.z);
            }
#if defined(APP_WIDE_TERRAIN) || defined(APP_TERRAIN_WORDS)
            int trees = find(town, "TownModel/Trees");
            assert(trees && find(trees, "Tree5/StaticBody3D/CollisionShape3D"));
            nodes[trees].v[P_visible] = boolean(false);
            stepHost(0);
            capture("no-trees.raw");
            assert(memcmp(smoke, pixels, sizeof pixels));
            nodes[trees].v[P_visible] = boolean(true);
            stepHost(0);
            assert(!memcmp(smoke, pixels, sizeof pixels));
#endif
            capture("with-decal.raw");
            int blob = find(body, "BlobShadow");
            assert(blob && decalIndex[nodes[blob].def]);
            auto pose = transformAt(blob, true);
            assert(__builtin_fabsf(pose.x - pos.x) < .051f);
            nodes[blob].v[P_visible] = boolean(false);
            stepHost(0);
            capture("no-decal.raw");
            assert(memcmp(smoke, pixels, sizeof pixels));
            nodes[blob].v[P_visible] = boolean(true);
            stepHost(0);
            assert(!memcmp(smoke, pixels, sizeof pixels));
            nodes[exhaust].v[P_visible] = boolean(false);
            stepHost(0);
            capture("no-exhaust.raw");
            assert(memcmp(smoke, pixels, sizeof pixels));
            nodes[exhaust].v[P_visible] = boolean(true);
            stepHost(0);
            assert(!memcmp(smoke, pixels, sizeof pixels));
            int bar=find(town,"%Turbometer"), label=find(bar,"Label"), anim=find(town,"%TurboAnimator");
            assert(bar && label && anim);
            for (int i=1; i<=90; ++i) {
                int dt = i*1000/60 - (i-1)*1000/60;
                if (i<=60) stepHost(dt,968,222);
                else stepHost(dt);
                if (i==15) {
                    capture("turbo.raw");
                    stepHost(0);
                    capture("held.raw");
                }
                if (i==60) capture("drain.raw");
                if (i==90) capture("refill.raw");
                if (i!=3 && i!=6 && i!=12 && i!=15 && i!=18 && i!=30 && i!=60 && i!=90) continue;
                const auto &v=nodes[label].v;
                auto pos=fields[P_position];
                printf("BOOST %d %.6f %.6f %.6f %.6f %.6f %.6f %u %u %.6f\n",i,
                    nodes[bar].v[P_value].real(),fields[P_constant_force].x,pos.x,pos.y,
                    fields[P_linear_velocity].x,v[P_rotation].real(),unsigned(v[P_font_ink].i),
                    unsigned(v[P_outline_ink].i),nodes[anim].at);
            }
            for (int ms : {0,25,50,100,125,200,250,290,300,325}) {
                animate(anim,"TURBO",ms/1000.f,0);
                const auto &v=nodes[label].v;
                printf("KEY %d %.7f %u %u\n",ms,v[P_rotation].real(),
                       unsigned(v[P_font_ink].i),unsigned(v[P_outline_ink].i));
            }
            animate(anim,"Idle",0,0);
            auto *emitter=soundPlayer(engine);
            auto origin=nodes[engine].v[P_position];
            assert(soundSpatial(*emitter,engine,listener)>1);
            nodes[engine].v[P_position]=vec3(100,0,0);
            assert(soundSpatial(*emitter,engine,listener)<.11f);
            nodes[engine].v[P_position]=origin;
            int impact=find(body,"ImpactSound"), horn=find(body,"HonkSound");
            assert(impact && horn);
            int previous=0;
            soundStop(impact);
            for (int i=0;i<8;++i) {
                builtin(node(impact),M_play,{});
                int count=0, clip=0;
                for (auto &v : voices) if (v.node==impact) {
                    ++count;
                    if (v.serial==soundSerial) clip=v.clip;
                }
                assert(count==(i<3 ? i+1 : 3) && clip && clip!=previous);
                previous=clip;
            }
            builtin(node(impact),M_stop,{});
            builtin(node(horn),M_play,{});
            assert(truth(nodes[horn].v[P_playing]));
            int16_t block[256];
            builtin({},M_set_bus_mute,{integer(0),boolean(true)});
            soundMix(soundData.data(),block,256);
            for (auto sample : block) assert(!sample);
            builtin({},M_set_bus_mute,{integer(0),boolean(false)});
            for (int i=0;i<12;++i) soundMix(soundData.data(),block,256);
            assert(!truth(nodes[horn].v[P_playing]) && truth(nodes[engine].v[P_playing]));
        }
        int meter=find(town,"%Speedometer");
        assert(meter && last[meter].active);
        if (run==0) {
            for (int j=0;j<4;++j) {
                for (float speed : {0.f, 3.f, 6.f, 12.25f, 24.f, 60.f}) {
                    fields[P_linear_velocity]=vec3(speed,0,0);
                    invoke(node(meter),H_process,{number(0)});
                    printf("HUD %s %08x\n",str(nodes[meter].v[P_text]),unsigned(nodes[meter].v[P_font_ink].i));
                }
                if (j<3) tap(meter);
            }
        }
        if (run==1) {
            int marker=find(town,"%InstancePos"), car=nodes[body].parent;
            builtin(node(marker),M_remove_child,{node(car)});
            assert(bodyFor[body]<0 && !camera && !wheels[0].live());
            builtin(node(marker),M_add_child,{node(car)});
            auto mounted=fields[P_position];
            assert(!error && bodyFor[body]>=0 && camera && wheels[0].live());
            assert(__builtin_fabsf(mounted.x-pos.x)<.001f);
            assert(__builtin_fabsf(mounted.z-pos.z)<.001f);
            stepHost(17);
            // Hold the body still long enough to observe the authored smoke
            // curve before driving away. Stopping emission must drain the ring.
            fields[P_freeze] = boolean(true);
            for (int i=0; i<80; ++i) stepHost(i%3==0?16:17);
            assert(trailState[0].live >= 124);
            capture("exhaust.raw");
            nodes[trailState[0].id].v[P_emitting] = boolean(false);
            for (int i=0; i<80; ++i) stepHost(i%3==0?16:17);
            assert(!trailState[0].live);
            capture("cleared.raw");
        }
        if (run==2) {
            // Drop the roof onto the actual street. Wheel raycasts alone do
            // not exercise Bullet's convex-vs-concave contact dispatcher.
            fields[P_position]=vec3(pos.x,pos.y+2,pos.z);
            fields[P_rotation]=vec3(0,0,3.14159265f);
            fields[P_linear_velocity]=vec3();
            fields[P_angular_velocity]=vec3();
            for (int i=0;i<90;++i) stepHost(i%3==0?16:17);
            auto landed=fields[P_position];
            assert(landed.y>8 && landed.y<pos.y+1);
            assert(__builtin_fabsf(fields[P_linear_velocity].y)<.2f);
        }
        tap(find(town,"%Back"));
        stepHost(17);
        assert(!worldActive && !nodes[root].next && truth(nodes[root].v[P_visible]));
        assert(!camera && high==menuHigh && menuLinks==linkCount);
        assert(!soundOpen && !queuedSamples);
        for (auto &v : voices) assert(!v.node);
        capture("back.raw");
    }
}
