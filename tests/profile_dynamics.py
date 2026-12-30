"""Instrument a disposable copy of the mixed physics sample on the S31."""

from pathlib import Path
import argparse
import shutil

parser = argparse.ArgumentParser()
parser.add_argument("app", type=Path)
parser.add_argument("--active", action="store_true", help="Impulse every extra body once per second")
parser.add_argument("--legacy", action="store_true")
parser.add_argument("--stock-contacts", action="store_true")
parser.add_argument("--serial", action="store_true")
parser.add_argument("--detail", action="store_true")
parser.add_argument("--moving", action="store_true")
parser.add_argument("--seconds", type=int, default=60)
parser.add_argument("--scale", type=int, choices=[1, 2, 4], default=2)
args = parser.parse_args()
dest = args.app.with_name("GDualMeter")
shutil.copytree(args.app, dest, dirs_exist_ok=True)
manifest = dest / "app.json"
manifest.write_text(manifest.read_text().replace("GDualLab", "GDualMeter").replace("gduallab", "gdualmeter"))
main = dest / "main.js"
code = main.read_text().replace("pixelScale:2", "pixelScale:" + str(args.scale))
code = code.replace(
    "return S.nativeCall(handle,0,op,value);", "if(op===1) steps++; return S.nativeCall(handle,0,op,value);"
)
code = code.replace(
    "last=S.millis();",
    """var frames=0,steps=0,dtTotal=0,render=0,start=0,flags=0,peak=0,hist=[];
        var initial=last=S.millis();""",
)
if args.legacy:
    code = code.replace('data=require("scenes");', 'data=require("scenes"); data.pose_packet=false;')
if args.stock_contacts:
    code = code.replace("var initial=last", "S.nativeCall(handle,0,251,0); var initial=last")
if args.serial:
    code = code.replace("var initial=last", "S.nativeCall(handle,0,253,1); var initial=last")
if args.moving or args.active:
    code = code.replace(
        "var initial=last",
        """var ball=tree.current_scene.get_node("Ball"),door=tree.current_scene.get_node("Door"),cycle=0;
        tree.physics_frame.connect(function() {
            if(ball.position[1]>279 && ball.linear_velocity[1]>=0) ball.apply_central_impulse([0,-660]);
            if(++cycle%60===0) door.apply_torque_impulse([0,cycle%120?-8:5,0]);
        });
        var initial=last""",
    )
if args.active:
    code = code.replace("var initial=last", """var pairs=[],schedule=[],drop,block;
        for(var i=0;(drop=tree.current_scene.get_node_or_null("Drop"+i));i++) {
            block=tree.current_scene.get_node("Block"+i); pairs.push([drop,block]);
        }
        for(i=0;i<pairs.length;i++) schedule[Math.floor(60*i/pairs.length)]=pairs[i];
        tree.physics_frame.connect(function() {
            var pair=schedule[cycle%60];
            if(!pair) return;
            pair[0].apply_central_impulse([0,-370]);
            pair[1].apply_central_impulse([0,3.7,0]);
        });
        var initial=last""")
code = code.replace(
    "last=now;",
    """if(start) {
                var diff=(now-last)>>>0;
                frames++;dtTotal+=diff;render+=raster.ms;
                flags=raster.flags; peak=Math.max(peak,diff);
                hist.push(diff);
                if(dtTotal>=DURATION) {
                    hist.sort(function(a,b){return a-b;});
                    var msg="Mix "+(steps*1000/dtTotal).toFixed(2)+" Hz "+(frames*1000/dtTotal).toFixed(2)+
                        "fps r "+(render/frames).toFixed(2)+" ms   p95 "+hist[Math.floor(frames*0.95)]+" peak "+peak+
                        " f "+flags+" h "+tree.current_scene.hits+" j "+S.nativeCall(handle,0,254,0);
                    S.print(msg); S.fillScreen(0); S.setTextDatum(0); S.setTextColor(65535); S.setTextSize(1);
                    S.drawString(msg,10,210,2);
                    while(S.getTouches().length<2) S.delay(100);
                    break;
                }
            } else if(now-initial>=5000) {start=now; steps=0;}
            last=now;""".replace("DURATION", str(args.seconds * 1000)),
)
assert "steps++" in code and "dtTotal+=" in code
if args.detail:
    code = code.replace(
        "var frames=0",
        "var ops=0,solve=0,js=0,geo=0,paint=0,ns=0,miss=0,canvasOps=0,poses=0,packets=0,traffic=0; var frames=0",
    ).replace("if(op===1) steps++;", """ops++; if(op===1) {
          var t=S.millis(); steps++;
          var ok=S.nativeCall(handle,0,op,value);
          solve+=S.millis()-t; return ok;
        }""")
    code = code.replace("if(bytes>", "packets+=1+2*Math.ceil(bytes/256); traffic+=bytes; if(bytes>")
    code = code.replace("function batch(op,v) {", "function batch(op,v) { canvasOps++;")
    code = code.replace("function setPose(key,value) {", "function setPose(key,value) { poses++;")
    code = code.replace("tree.render3D(setPose);", """tree.render3D(setPose);
                if(start) js+=S.millis()-now;""")
    code = code.replace("hist.push(diff);", """hist.push(diff);
                if(diff>33) miss++;
                if(frames%16===0){
                    geo+=S.nativeCall(raster.handle,1,4,0);
                    paint+=S.nativeCall(raster.handle,1,5,0);
                    ns++;
                }""")
    code = code.replace("start=now; steps=0;", "S.nativeCall(handle,0,252,-1); start=now; steps=ops=packets=traffic=solve=canvasOps=poses=0;")
    code = code.replace("S.drawString(msg,10,210,2);", """S.drawString(msg,10,210,2);
                    function div(v,n){return (v/n).toFixed(2);}
                    var extra="world/tick "+div(ops,steps)+" draws/frame "+div(canvasOps+poses,frames)+
                        " step "+div(solve,steps)+" ms tree/frame "+div(js,frames)+" ms";
                    S.drawString(extra,10,250,2);
                    var gpu="geo "+div(geo,ns*320000)+" ms paint "+div(paint,ns*320000)+
                        " ms >33ms "+miss+"/"+frames;
                    S.drawString(gpu,10,290,2);
                    S.drawString("bridge/frame "+div(ops+canvasOps+poses+packets,frames)+
                        " packet B/frame "+div(traffic,frames),10,330,2);
                    function stat(i){return div(S.nativeCall(handle,0,252,i),steps);}
                    S.drawString("us Box "+stat(0)+" Bullet "+stat(1)+" det "+stat(2)+
                        " solve "+stat(3)+" iter "+stat(4),10,370,2);
                    S.drawString("contacts "+stat(5)+" fast "+stat(6)+" worker "+stat(7)+
                        " SIMD rows "+stat(9)+" LP "+S.nativeCall(handle,0,252,10),10,410,2);""")
main.write_text(code)
