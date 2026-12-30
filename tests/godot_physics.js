// Exercitar o código efetivamente empacotado, inclusive a leitura dos botões laterais.
const assert = require("node:assert/strict");
const [game,path,reference] = process.argv.slice(2);
const data = require(path+"/scenes");
if (process.argv[5]) {
    data.$native=require(process.argv[5]);
    assert.equal(data.native2d,true);
    assert.equal(data.$native(30*256+1,0),0xffffffff);
    console.log("Física C++ via N-API");
}
const create = require(path+"/tree");
const view = require(path+"/draw")({},data,1);
const dt = 1/data.physics2d.ticks;
function step(tree,points=[],seconds=dt) {
    const controls = view.controls(points);
    assert.equal(controls.points.length,0);
    tree.step(seconds,null,null,null,controls.buttons);
}
function near(actual,expected,epsilon=0.2) {
    assert.ok(Math.abs(actual-expected)<=epsilon,actual+" vs "+expected);
}
const up={x:100,y:210},down={x:100,y:380},right={x:940,y:380},jump={x:930,y:280};
assert.ok(!data.bus);
assert.equal(view.controls([{x:400,y:120},{x:500,y:160}]).points.length,2);
if (game==="pong") {
    const tree=create(data,{}),scene=tree.current_scene;
    const ball=scene.get_node("Ball"),left=scene.get_node("Left"),second=scene.get_node("Right");
    const x=ball.position[0],y=left.position[1],y2=second.position[1];
    for (let i=0;i<15;i++) step(tree,[up,right]);
    near(left.position[1],y-25);
    near(second.position[1],y2+25);
    for (let i=0;i<15;i++) step(tree,[down]);
    near(left.position[1],y);
    for (let i=30;i<148;i++) step(tree);
    assert.ok(ball.direction[0]>0);
    near(Math.hypot(...ball.direction),1,1e-5);
    ball.position=[-5,200];
    step(tree);
    near(ball.position[0],x-100*dt);
    assert.deepEqual(ball.direction,[-1,0]);
    for (let i=0;i<150;i++) step(tree,[up]);
    near(left.position[1],16);
    assert.equal(data.images.length>=3,true);
} else {
    const tree=create(data,{}),scene=tree.current_scene,p=scene.get_node("Player");
    const oracle=JSON.parse(reference);
    let peak=0;
    for(let i=1;i<=720;i++) {
        step(tree);
        if(i%60) continue;
        const [x,y,floor]=oracle[i/60];
        const delta=Math.hypot(p.position[0]-x,p.position[1]-y);
        peak=Math.max(peak,delta);
        near(delta,0,i<=360?0.5:i<540?8:2);
        if(i===720) assert.ok(floor && p.is_on_floor());
    }
    console.log("Roda, maior desvio nas amostras de 0,5 s:",peak.toFixed(2),"px");
    step(tree,[jump],dt/2);
    step(tree,[],dt/2);
    near(p.velocity[1],-200);
    for(let i=0;i<30;i++) step(tree,[down]);
    assert.ok(p.position[0]>303 && p.position[1]<432);
    const level=create(data,{}),hero=level.current_scene.get_node("Player");
    hero.position=[450,324];
    hero.velocity=[0,-200];
    for(let i=0;i<45;i++) step(level);
    assert.ok(hero.position[1]<290 && !hero.is_on_floor());
    for(let i=0;i<60;i++) step(level);
    near(hero.position[1],296.83);
    assert.ok(hero.is_on_floor_only());
    const goal=level.current_scene.get_node("Princess"),msg=level.current_scene.get_node("WinText");
    assert.ok(!msg.visible);
    hero.position=goal.position.slice();
    step(level);
    assert.ok(goal.overlaps_body(hero) && msg.visible);
    hero.position=[257,350];
    hero.velocity=[0,0];
    step(level);
    assert.ok(!goal.overlaps_body(hero));
    const hit=hero.move_and_collide([0,90],true);
    assert.equal(hit.get_collider().name,"Platform");
    assert.ok(hit.get_normal()[0]<-0.3 && hit.get_normal()[1]<-0.8);
    near(hero.position[1],350);
    hero.set_collision_mask_value(1,false);
    assert.equal(hero.get_collision_mask_value(1),false);
    for(let i=0;i<70;i++) step(level);
    assert.ok(hero.is_on_floor());
    near(hero.get_floor_angle(),0.428,0.01);
}
console.log(game,"OK");

// Comparar cada pixel do framebuffer persistente com o redesenho integral.
// O padrão depende da coordenada no atlas e contém transparência binária.
function surface() {
    const pixels=new Uint32Array(1024*600);
    return {
        pixels,area:0,
        fillRect(x,y,w,h,c) {
            for(let row=y;row<y+h;row++) pixels.fill(c,row*1024+x,row*1024+x+w);
            this.area+=w*h;
        },
        copySprite(id,sx,sy,w,h,x,y) {
            assert.ok(x>=0 && y>=0 && x+w<=1024 && y+h<=600);
            for(let row=0;row<h;row++) {
                let dest=(y+row)*1024+x,src=(sy+row)*1024+sx;
                for(let col=0;col<w;col++) if((src+col)%7) pixels[dest+col]=src+col;
            }
            this.area+=w*h;
        },
        setTextDatum(){},setTextSize(){},textWidth(){return 40;},setTextColor(){},drawString(){}
    };
}
const clipped=surface(),copy=clipped.copySprite;
delete clipped.copySprite;
clipped.setClip=function(...args) { this.clip=args; };
clipped.clearClip=function() { this.clip=null; };
clipped.useSprite=function(id) { this.id=id; };
clipped.pushSprite=function(x,y) {
    const [left,top,w,h]=this.clip;
    copy.call(this,this.id,left-x,top-y,w,h,left,top);
};
const optimized=surface(),full=surface(),renderer=require(path+"/draw");
const a=renderer(optimized,data,1),b=renderer(full,{...data,physics2d:null},1);
const sim=create(data,{}),c=renderer(clipped,data,1);
for(let frame=0;frame<145;frame++) {
    const buttons=frame>=10 && frame<18?{left_move_up:true,move_left:true}:{};
    if(frame===143 && game!=="pong") sim.current_scene.get_node("WinText").show();
    a.clear(buttons); b.clear(buttons); c.clear(buttons);
    sim.step(dt*(game==="pong"?4:8),null,(...args)=>{a.draw(...args); b.draw(...args); c.draw(...args);},null,buttons);
    a.finish(); b.finish(); c.finish();
    assert.equal(clipped.area,optimized.area);
    assert.equal(Buffer.compare(Buffer.from(clipped.pixels.buffer),Buffer.from(full.pixels.buffer)),0,
        "Recorte divergente em "+game+" quadro "+frame);
    assert.equal(Buffer.compare(Buffer.from(optimized.pixels.buffer),Buffer.from(full.pixels.buffer)),0,
        "Divergência em "+game+" quadro "+frame);
}
assert.ok(optimized.area<full.area*0.75);
console.log("Pixels desenhados em relação ao quadro completo:",(100*optimized.area/full.area).toFixed(1)+"%");

if (data.$native) {
    for (const steps of [1,8]) {
        const js=create({...data,$native:null},{}),cpp=create(data,{});
        const p=js.current_scene.get_node("Player"),n=cpp.current_scene.get_node("Player");
        let worst=0;
        for(let tick=0;tick<1200;tick+=steps) {
            const actions={move_right:tick>=700 && tick<785,
                jump:(tick>=750 && tick<762) || (tick>=920 && tick<935),move_left:tick>=923 && tick<1006};
            for(const scene of [js,cpp]) scene.step(steps*dt,null,null,null,actions);
            const error=Math.hypot(p.position[0]-n.position[0],p.position[1]-n.position[1]);
            worst=Math.max(worst,error);
            assert.ok(error<0.05,"Trajetória no passo "+tick+", erro "+error);
            near(p.velocity[0],n.velocity[0],0.05);
            near(p.velocity[1],n.velocity[1],0.05);
            for (const f of ["is_on_floor","is_on_wall","is_on_ceiling","get_slide_collision_count"])
                assert.equal(n[f](),p[f](),f+" no passo "+tick);
            if(p.get_slide_collision_count()) {
                const a=p.get_last_slide_collision(),b=n.get_last_slide_collision();
                assert.equal(a.get_collider().name,b.get_collider().name);
                for(const f of ["get_normal","get_position","get_remainder","get_travel"])
                    for(let j=0;j<2;j++) near(a[f]()[j],b[f]()[j],0.05);
            }
        }
        console.log("JS × C++ em 1200 passos, "+steps+" por quadro. Maior diferença "+worst.toFixed(4)+" px");
    }
}
