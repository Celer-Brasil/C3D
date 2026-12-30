// Exported only for callers of Shape2D.draw or Shape3D.get_debug_mesh.
// Use the same fillRect canvas on the display and in the host preview.
var canvases={},canvasSerial=0;
function installCanvas(proto) {
    proto.get_canvas_item=function(){
        if(!this.$canvasItem) this.$canvasItem=-4000001-4*canvasSerial++;
        canvases[this.$canvasItem]=this;
        return this.$canvasItem;
    };
}
function shapeVisuals(s) {
    if(s.type.slice(-2)==="2D") {
        s.draw=function(rid,color) {
            var n=canvases[rid];
            if(!n) throw Error("CanvasItem inválido");
            var list=[];
            shapePieces(s,2,{origin:[0,0],rotation:0},0,false,list);
            if(s.type==="SeparationRayShape2D") list.push({kind:6,points:[[0,0],[0,s.length/100]]});
            if(!n.$strokes) n.$strokes=[];
            var ink=typeof color==="number"?color:Math.round(color[0]*31)*2048+Math.round(color[1]*63)*32+Math.round(color[2]*31);
            n.$strokes.push({list:list,ink:ink});
            n.$shapeDraw=drawShape;
            n.$drawable=true;
            for(var parent=n;parent;parent=parent.$parent) parent.$paint=true;
            n.queue_redraw();
        };
        return;
    }
    s.get_debug_mesh=function(){
        var points=[];
        function line(a,b){points.push(a,b);}
        function ring(axis,r,y) {
            var prev;
            for(var i=0;i<=24;i++) {
                var a=i*Math.PI/12,v=[0,0,0];
                v[axis]=y;v[(axis+1)%3]=r*Math.cos(a);v[(axis+2)%3]=r*Math.sin(a);
                if(prev) line(prev,v);
                prev=v;
            }
        }
        if(s.size) {
            for(var i=0;i<8;i++) {
                var a=s.size.map(function(x,k){return x*(i&(1<<k)?0.5:-0.5);});
                for(var j=0;j<3;j++) if(!(i&(1<<j))) {var b=a.slice();b[j]*=-1;line(a,b);}
            }
        } else if(s.radius && s.height) {
            var h=s.height/2-(s.type==="CapsuleShape3D"?s.radius:0);
            ring(1,s.radius,h);ring(1,s.radius,-h);
            for(var k=0;k<4;k++){
                var x=s.radius*Math.cos(k*Math.PI/2),z=s.radius*Math.sin(k*Math.PI/2);
                line([x,-h,z],[x,h,z]);
                if(s.type==="CapsuleShape3D") for(var side=-1;side<=1;side+=2) {
                    var last=[x,side*h,z];
                    for(var m=1;m<=6;m++){
                        var angle=m*Math.PI/12;
                        var next=[x*Math.cos(angle),side*(h+s.radius*Math.sin(angle)),z*Math.cos(angle)];
                        line(last,next);last=next;
                    }
                }
            }
        } else if(s.radius) {ring(0,s.radius,0);ring(1,s.radius,0);ring(2,s.radius,0);}
        else if(s.plane) line(gdMul(s.plane.normal,s.plane.d),gdMul(s.plane.normal,s.plane.d+1));
        else if(s.length) line([0,0,0],[0,0,s.length]);
        else {
            var verts=s.map_data?gridFaces(s):s.faces||s.points;
            if(s.points) {
                for(var v=0;v<verts.length;v++) line(verts[v],verts[(v+1)%verts.length]);
            } else for(var f=0;f<verts.length;f+=3) {
                line(verts[f],verts[f+1]);line(verts[f+1],verts[f+2]);line(verts[f+2],verts[f]);
            }
        }
        return {vertices:points,get_surface_count:function(){return points.length?1:0;},
            surface_get_arrays:function(){return [valueCopy(points)];}};
    };
}
function drawShape(S,x,y,angle,scale) {
    var cs=Math.cos(angle)*100*scale,sn=Math.sin(angle)*100*scale;
    function at(p){return [x+cs*p[0]-sn*p[1],y+sn*p[0]+cs*p[1]];}
    this.$strokes.forEach(function(item){
        item.list.forEach(function(h){
            var p=h.points,i;
            if(h.kind===1) {
                var a=h.half[0],b=h.half[1];
                p=[[-a,-b],[a,-b],[a,b],[-a,b]].map(function(q){return gdAdd(q,h.p);});
            } else if(h.kind===2) {
                p=[];
                for(i=0;i<32;i++) p.push(gdAdd(h.p,gdMul([Math.cos(i*Math.PI/16),Math.sin(i*Math.PI/16)],h.half[0])));
            }
            p=p.map(at);
            var low=600,high=0;
            for(i=0;i<p.length;i++) {low=Math.min(low,p[i][1]);high=Math.max(high,p[i][1]);}
            for(var row=Math.max(0,Math.floor(low));row<=Math.min(599,Math.ceil(high));row++) {
                var left=1024,right=-1;
                for(i=0;i<p.length;i++){
                    var u=p[i],v=p[(i+1)%p.length];
                    if(p.length===2 && u[1]===v[1]) {left=Math.min(u[0],v[0]);right=Math.max(u[0],v[0]);break;}
                    if((u[1]>row)===(v[1]>row)) continue;
                    var col=u[0]+(row-u[1])*(v[0]-u[0])/(v[1]-u[1]);
                    left=Math.min(left,col);right=Math.max(right,col);
                }
                left=Math.max(0,Math.round(left));right=Math.min(1023,Math.round(right));
                if(right>=left) S.fillRect(left,row,right-left+1,1,item.ink);
            }
        });
    });
}
