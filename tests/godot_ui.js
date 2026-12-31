// Reproduzir os recortes no framebuffer persistente. Cada pixel escrito pelo
// desenho integral recebe o mesmo padrão de transparência e de texto.
const assert=require("node:assert/strict");
const [name,app]=process.argv.slice(2);
const renderer=require(app+"/draw"),create=require(app+"/tree"),data=require(app+"/scenes");
function screen(useCopy) {
    const pixels=new Uint32Array(1024*600);
    let left=0,top=0,right=1024,bottom=600,scale=1,datum=0,color=0;
    const out={
        pixels:Buffer.from(pixels.buffer),area:0,copies:0,
        setClip(x,y,w,h) { left=x; top=y; right=x+w; bottom=y+h; },
        clearClip() { this.setClip(0,0,1024,600); },
        useSprite(i) { this.sprite=i; },
        fillRect(x,y,w,h,c) {
            x=Math.trunc(x); y=Math.trunc(y);
            const end=Math.min(right,x+Math.trunc(w)),limit=Math.min(bottom,y+Math.trunc(h));
            x=Math.max(left,x);
            if(end<=x) return;
            for(let row=Math.max(top,y);row<limit;row++) {
                pixels.fill(c,row*1024+x,row*1024+end);
                this.area+=end-x;
            }
        },
        pushSprite(x,y) { copy.call(this,this.sprite,left-x,top-y,right-left,bottom-top,left,top); },
        setTextSize(s) { scale=s; },setTextDatum(d) { datum=d; },setTextColor(c) { color=c; },
        textWidth(s,face) { return scale*s.length*(face===1?6:9); },
        drawString(s,x,y,face) {
            const w=this.textWidth(s,face),h=scale*(face===1?8:16);
            x-=w*(datum%4)/2; y-=h*Math.floor(datum/4)/2;
            for(let i=0;i<s.length;i++) this.fillRect(x+i*w/s.length,y,w/s.length-1,h,color+s.charCodeAt(i));
        }
    };
    function copy(id,sx,sy,w,h,x,y) {
        // Uma faixa pré-composta contém cópias exatas do bloco físico.
        // O padrão sintético depende das coordenadas do bloco original.
        let period=0, offset=0;
        for(const [index,strip] of Object.entries(data.strips||{})) {
            const [tx,ty,tw,th]=strip.map(v=>Math.round(v*data.scale));
            if(sy>=ty && sy<ty+th && sx>=tx && sx<tx+tw*strip[4]) {
                period=tw; offset=sx-tx;
                sx=Math.round(data.images[index][0]*data.scale);
                sy=sy-ty+Math.round(data.images[index][1]*data.scale);
                break;
            }
        }
        for(let j=Math.max(0,top-y);j<h && y+j<bottom;j++) {
            const src=(sy+j)*1024+sx,dst=(y+j)*1024+x;
            for(let i=Math.max(0,left-x);i<w && i+x<right;i++) {
                const pixel=src+(period?(offset+i)%period:i);
                if(pixel%11) pixels[dst+i]=pixel+65536;
            }
        }
        this.area+=w*h; this.copies++;
    }
    if(useCopy) out.copySprite=copy;
    return out;
}
function simulation(retained,useCopy) {
    const options={...data,retained},surface=screen(useCopy),view=renderer(surface,options,1);
    let seed=59;
    function run(fn) {
        const old=Math.random;
        Math.random=()=> (seed=seed*16807%2147483647)/2147483647;
        try { return fn(); } finally { Math.random=old; }
    }
    const tree=run(()=>create(options,{get:(k,v)=>v,set:()=>true}));
    return {tree,surface,step(dt,p) {
        surface.area=surface.copies=0;
        view.clear(); run(()=>tree.step(dt,p,view.draw)); view.finish();
    }};
}
assert.equal(data.retained,true);
const full=simulation(false,true),views=[simulation(true,true),simulation(true,false)];
let frames=0;
function step(p=null,dt=0.02) {
    frames++;
    full.step(dt,p);
    for(const v of views) {
        v.step(dt,p);
        assert.ok(v.surface.pixels.equals(full.surface.pixels),"Imagem divergente em "+name+" quadro "+frames);
    }
}
function click(p) { step(p); step(); }
step();
if(name==="mines") {
    click([120,728]);
    // 288 casas e os grabbers dos três HSlider do tema padrão, como imagens do atlas.
    assert.equal(full.surface.copies,291);
    for(const v of views) assert.equal(v.surface.copies,21);
    const old=views.map(v=>v.tree.current_scene.grid[0]);
    click([120,728]);
    for(const [i,v] of views.entries()) {
        assert.notEqual(v.tree.current_scene.grid[0],old[i]);
        // O tabuleiro novo é igual ao anterior: só o botão solto, com o estilo do
        // tema, volta ao normal. Nada da tela inteira, nenhuma imagem de novo.
        assert.ok(v.surface.area>0 && v.surface.area<full.surface.area/10,v.surface.area);
        assert.equal(v.surface.copies,0);
    }
    step();
    for(const v of views) {
        assert.equal(v.tree.current_scene.grid.length,288);
        assert.equal(v.surface.area,0);
    }
    // Ao recriar a grade, o toque em andamento não pode migrar para a
    // casa que ocupar seu lugar. Conferir também deslocamento e sobreposição.
    const runs=[full,...views];
    step([400,128]);
    for(const v of runs) v.tree.current_scene.generate_tiles(18,16,40);
    step([400,128]); step();
    for(const v of runs) assert.ok(v.tree.current_scene.is_first_click);
    for(const v of runs) v.tree.current_scene.grid[0].position=[410,112];
    step();
    for(const v of runs) v.tree.current_scene.grid[0].position=[384,112];
    step();
    for(const v of runs) v.tree.current_scene.grid[0].position=[270,32];
    step();
    click([400,128]);
    for(const v of runs) assert.ok(v.tree.current_scene.is_first_click);
    click([286,48]);
    const board=full.tree.current_scene;
    assert.equal(board.grid.filter(n=>!n.is_hidden).length,109);
    const bomb=board.grid.find(n=>n.state===board.states.MINE);
    const point=bomb.position.map(v=>v+16);
    for(let i=0;i<3;i++) step(point,0.16);
    step();
    for(const v of views) {
        assert.equal(v.tree.current_scene.grid[bomb.virtual_pos].is_flagged,true);
        assert.ok(v.surface.area<full.surface.area/3);
    }
    for(let i=0;i<12;i++) step(null,0.15);
    for(let i=0;i<3;i++) step(point,0.16);
    step(); click(point);
    assert.equal(board.message.text,"You Lost!");
    click([120,568]); click([120,648]);
    step([1150,488]);step([1200,488]);step();
    click([1160,736]);
    for(const v of views) assert.equal(v.tree.current_scene.grid.length,board.grid.length);
} else {
    click([191,236]);
    for(let i=0;i<22;i++) step(null,0.1);
    click([18,270]);step();click([18,270]);
    for(let i=0;i<8;i++) step(null,0.1);
}
console.log(name,frames,"quadros de interface idênticos pelos dois caminhos");
