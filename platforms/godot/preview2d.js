// Gravar as mesmas chamadas gráficas do app para o compositor da prévia.
var data=require("./scenes"), values={}, commands=[];
var storage={
    get:function (key,def) { return values[key] || def; },
    set:function (key,value) { values[key]=value; return true; }
};
if (data.engines) data.$native=require("./world.node");
var tree=require("./tree")(data,storage);
var alpha=255;
var view=require("./draw")({
    copySprite:function (_,sx,sy,w,h,x,y) { commands.push(["image",sx,sy,w,h,x,y]); },
    fillRect:function (x,y,w,h,c) { commands.push(alpha<255?["rect",x,y,w,h,c,alpha]:["rect",x,y,w,h,c]); },
    fillRoundRect:function (x,y,w,h,r,c) { commands.push(alpha<255?["round",x,y,w,h,r,c,alpha]:["round",x,y,w,h,r,c]); },
    setAlpha:function (a) { alpha=a; },
    setTextDatum:function (d) { this.datum=d; },
    textWidth:function (s) { return s.length*14*this.size; },
    setTextColor:function (c) { this.color=c; },
    setTextSize:function (s) { this.size=s; },
    drawString:function (s,x,y,face) {
        commands.push(["text",s,x,y,this.color,this.size*(face===1?14:20),this.datum]);
    }
},data,1);
var ms=Number(process.argv[2]);
while (ms>20) { tree.step(0.02,null); ms-=20; }
view.clear();
tree.step(ms/1000,null,view.draw);
view.finish();
if (tree.render3D) {
    var poses=[];
    tree.render3D(function (key,value) { poses.push([key,value]); });
    commands.push({poses:poses});
}
console.log(JSON.stringify(commands));
