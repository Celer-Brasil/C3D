#define C3D_APP_HARNESS
#include "../platforms/godot/addon_host.cpp"

int main() {
    HostApp host;
    const unsigned base=0xffffff00u;
    for (unsigned i=0;i<=90;++i) {
        unsigned now=base+(i*1000+29)/30;
        if (i) {
            assert(!host.step(now-1) && !host.video.videoFlags);
            assert(!host.f.bottom);
        }
        assert(!host.step(now));
        assert(host.video.videoFlags==(CELER_APP_VIDEO_SWAP|CELER_APP_VIDEO_PIPELINE));
    }
    assert(addon::last-base==3000);
    assert(!host.step(base+3400) && host.video.videoFlags);
    assert(!host.step(base+3401) && !host.video.videoFlags);
    assert(!host.step(base+3434) && host.video.videoFlags);

    // Simulate a short press landing completely between two flips.
    addon::Level scene{};
    scene.control=scene.tap=scene.combat=scene.dialogue=scene.pad=scene.icons=true;
    scene.keys[40]=16;
    addon::Controller c{};
    auto& f=host.f;
    f.touchX=150; f.touchY=408;
    assert(!c.sample(f,scene));
    f.touchX=f.touchY=-1; ++f.nowMs;
    assert(!c.sample(f,scene));
    assert(c.actions==(65536u|(1u<<18)));
    c.actions=0;
    host.api.keyCount=2;
    host.api.keys[0]={40,0,1,0};
    host.api.keys[1]={40,0,0,0};
    c.bus(f,scene);
    assert(c.actions==65536);
    c.actions=0;
    host.api.keyCount=0;
    host.api.pad={1,1,1,0,0,0,0,{}};
    c.bus(f,scene);
    assert(c.actions==196608 && int16_t(c.axes>>16)==-32767);
    c.actions=0;
    c.bus(f,scene);
    assert(c.actions==131072);
    // A drag back to the initial angles still has to move the camera.
    addon::Level freeCamera{};
    freeCamera.distance=5;
    c.reset(freeCamera);
    f.touchX=512; f.touchY=300;
    assert(!c.sample(f,freeCamera));
    f.touchX=640;
    assert(!c.sample(f,freeCamera) && c.orbitChanged && c.yaw!=0);
    c.orbit(freeCamera);
    assert(!c.orbitChanged);
    f.touchX=512;
    assert(!c.sample(f,freeCamera) && c.orbitChanged && c.yaw==0);
    c.orbit(freeCamera);
    f.touchX=f.touchY=-1;
    f.bytes=sizeof(f); // older firmware without optional video or input suffixes
    assert(!host.step(base+3467) && !host.video.videoFlags && f.bottom==600);
    addon::scale=2; addon::warmup=0;
    for (int i=0;i<10;++i) addon::adapt(25000);
    assert(addon::scale==6);
    for (int i=0;i<200;++i) addon::adapt(13000);
    assert(addon::scale==6);
    for (int i=0;i<90;++i) addon::adapt(7000);
    assert(addon::scale==4);
}
