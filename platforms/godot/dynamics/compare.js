// A compound can yield more than one witness pair, for instance a concave
// polyline against a box. Only build this adapter for Shape2D pair queries.
function compareShapes(a,t,motion,b,u,other,contacts) {
    var left=[],right=[],out=[],call=data.$native;
    shapePieces(a,2,t,0,false,left);
    shapePieces(b,2,u,0,false,right);
    function put(i,v) {
        if(!(v>=-32768 && v<32768)) throw Error("Forma fora de Q16.16");
        call(32+i,Math.min(2147483647,Math.round(v*65536)));
    }
    function write(base,h,v) {
        var pts=h.points||[h.p],p=h.p;
        if(h.kind===1) {
            var x=h.half[0],y=h.half[1],c=Math.cos(h.r),s=Math.sin(h.r);
            pts=[[-x,-y],[x,-y],[x,y],[-x,y]].map(function(q){
                return [p[0]+c*q[0]-s*q[1],p[1]+s*q[0]+c*q[1]];
            });
        }
        call(32+base,pts.length);
        for(var i=0;i<pts.length;i++) {put(base+1+2*i,pts[i][0]);put(base+2+2*i,pts[i][1]);}
        put(base+17,h.kind===2?h.half[0]:0);
        put(base+18,v[0]/100);put(base+19,v[1]/100);
    }
    function get(i){return (call(14,i)|0)*100/65536;}
    for(var i=0;i<left.length;i++) {
        write(0,left[i],motion);
        for(var j=0;j<right.length;j++) {
            write(24,right[j],other);
            if(!call(190,0)) continue;
            if(!contacts) return true;
            out.push([get(0),get(1)],[get(2),get(3)]);
        }
    }
    return contacts?out:false;
}
function pairMethods(s) {
    var zero=[0,0];
    s.collide=function(t,b,u){return compareShapes(s,t,zero,b,u,zero,false);};
    s.collide_with_motion=function(t,v,b,u,w){return compareShapes(s,t,v,b,u,w,false);};
    s.collide_and_get_contacts=function(t,b,u){return compareShapes(s,t,zero,b,u,zero,true);};
    s.collide_with_motion_and_get_contacts=function(t,v,b,u,w){return compareShapes(s,t,v,b,u,w,true);};
}
