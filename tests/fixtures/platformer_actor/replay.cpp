#include <cassert>
extern "C" void readJoint(int,int,float*);
using namespace app;
int main() {
    frame.abi = CELER_APP_V1;
    frame.bytes = sizeof(frame);
    frame.width = frame.stride = 1024;
    frame.height = 600;
    frame.pixels = pixels;
    frame.log = logLine;
    frame.micros = micros;
    stepHost(0);
    int id=find(root,"Player");
    int hud=find(root,"TouchScreenUI");
    int jump=find(hud,"HBoxContainer/jump/jumpbtn"), shoot=find(hud,"HBoxContainer/shoot/shoot2");
    int stick=find(hud,"Virtual Joystick"), tip=find(stick,"Base/Tip");
    assert(stick && tip && truth(nodes[stick].v[P_visible]));
    assert(hud && jump && shoot && truth(nodes[hud].v[P_visible]));
    assert(id && camera && worldActive && TICKS==120 && MAX_STEPS>=10);
    int caption=find(id,"Wallet/Caption");
    const auto &face=faces[widgets[widgetIndex[nodes[caption].def]].face];
    assert(face.glyphGap>0 && face.spaceGap==face.glyphGap);
    int width=textWidth("MOEDAS",face,false);
    assert(width>=66 && width<=71);
    assert(textWidth("M",face,false)==(glyphs[face.first+('M'-32)].advance-face.glyphGap+8)/16);
    for (int tick=0;tick<=600;tick+=10) {
        V p=nodes[id].v[P_position], c=transformAt(camera,true);
        int b=0;
        for(int i=0;i<BODY_COUNT;++i) if(states[i].id && defs[nodes[states[i].id].def].kind==K_RigidBody3D) b=states[i].id;
        if (b && (tick == 400 || tick == 500)) {
            int sphere=find(b,"Sphere");
            assert(sphere && truth(nodes[sphere].v[P_visible]) == (tick == 400));
        }
        V q=b ? nodes[b].v[P_position] : vec3();
        printf("TRACE [%d,%.6f,%.6f,%.6f,%d,%.6f,%.6f,%.6f,%d,%.6f,%.6f,%.6f",tick,p.x,p.y,p.z,truth(slides[bodyFor[id]].floor),c.x,c.y,c.z,int(b!=0),q.x,q.y,q.z);
        for (int j : {6,11,14}) {
            float v[3];
            readJoint(0,j,v);
            printf(",%.6f,%.6f,%.6f",v[0],v[1],v[2]);
        }
        int label=find(id,"%CoinCount");
        assert(label);
        printf(",%s]\n",str(nodes[label].v[P_text]));
        if (tick==120) capture("start.raw");
        if (tick==180) capture("run.raw");
        if (tick==240) capture("jump.raw");
        if (tick==310) capture("shot.raw");
        int ms=(tick+10)*1000/TICKS+1-frame.nowMs;
        if (tick>=120 && tick<180) stepHost(ms,133,359);
        else if (tick>=180 && tick<260) {
            if (tick==180) stepHost(0); // lift before pressing the single-contact shortcut
            stepHost(ms,952,504);
        }
        else if (tick==300) {
            stepHost(ms,965,285);
            assert(nodes[shoot].touchHeld && strength("shoot") && !nodes[jump].touchHeld);
        }
        else stepHost(ms);
    }
    auto sample=[&](int x=-1,int y=-1) {
        stepHost(0,x,y);
        auto out=nodes[stick].v[FIELD_output], pos=nodes[tip].v[P_position];
        auto v=builtin({}, M_get_vector, {text("move_left"),text("move_right"),
            text("move_forward"),text("move_back")});
        printf("STICK [%.6f,%.6f,%.6f,%.6f,%d,%.6f,%.6f,%d]\n",
            out.x,out.y,pos.x,pos.y,nodes[tip].v[P_modulate].i & 255,
            v.x,v.y,nodes[stick].v[FIELD__touch_index].i);
    };
    sample(14,355); sample();
    sample(133,448); sample(133,414);
    assert(strength("move_forward") > .37f && strength("move_forward") < .38f);
    sample(42,448); sample(482,430);
    assert(!strength("move_left") && strength("move_right") > .99f);
    sample(151,495);
    capture("analog.raw");
    sample();
    assert(!strength("move_right") && !strength("move_back"));
    // A consumed drag should not also press the generated jump shortcut,
    // including on a stationary frame without another ScreenDrag event.
    stepHost(0,133,448);
    for (int i=0;i<2;i++) {
        stepHost(0,952,504);
        assert(strength("move_right") > .99f && !strength("jump"));
    }
    stepHost(0);
    // Four fast shots in a three-body pool, then allow all clips to
    // reach queue_free. Exercise the recycled nodes and string slots.
    for (int shot=0;shot<4;shot++) {
        stepHost(84,965,285);
        stepHost(84);
    }
    auto projectiles=[]() {
        int count=0;
        for (int i=0;i<BODY_COUNT;i++)
            if (states[i].id && defs[nodes[states[i].id].def].kind==K_RigidBody3D) ++count;
        return count;
    };
    assert(projectiles()==3);
    for (int k=0;k<27;k++) stepHost(84);
    assert(!projectiles());
    // Reload with a button held. The new instance must not inherit its
    // pressed state, and each registered button must have one live owner.
    stepHost(20,965,285);
    assert(strength("shoot"));
    change(sceneId("res://game.tscn"));
    assert(touchCount == 2 && !strength("shoot"));
    for (int k=0;k<14;k++) stepHost(84);
    id=find(root,"Player");
    jump=find(root,"TouchScreenUI/HBoxContainer/jump/jumpbtn");
    assert(id && jump && truth(slides[bodyFor[id]].floor));
    float base=nodes[id].v[P_position].y;
    stepHost(84,850,285);
    assert(nodes[jump].touchHeld && strength("jump") && !strength("move_forward"));
    assert(nodes[id].v[P_position].y > base && !truth(slides[bodyFor[id]].floor));
    capture("jump-button.raw");
    stepHost(34);
    assert(!nodes[jump].touchHeld && !strength("jump"));
    assert(!error);
    world(0);
}
