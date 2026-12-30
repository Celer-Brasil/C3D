var game=module.exports(data,{}), scene=game.current_scene, key=scene.get_node("Key");
var last=-1,view=render({
    fillRect:function () {last=-1;},
    setClip:function () {},clearClip:function () {},
    copySprite:function (sheet,x,y) {last=x;}
},data,1);
function step(point) {
    view.clear();
    game.step(1/60,point,view.draw);
    view.finish();
    scene.sample();
    var state=key.get_draw_mode();
    var texture=state===3?key.texture_disabled:state===1||state===4?key.texture_pressed:key.texture_normal;
    if (last!==data.images[texture][0]) throw Error("Textura incorreta no estado "+state);
}
for(var mode=0;mode<8;mode++) {
    if(mode===1) key.action_mode=0;
    if(mode===2) { key.action_mode=1; key.toggle_mode=true; }
    if(mode===4) key.disabled=true;
    if(mode===5) { key.disabled=false; key.set_pressed_no_signal(true); }
    scene.trace.push(String(mode));
    step([12,12]);
    if(mode===6) { key.disabled=true; scene.sample(); }
    if(mode===7) step([56,56]);
    step(null);
    if(mode===6) key.disabled=false;
}
JSON.stringify(scene.trace);
