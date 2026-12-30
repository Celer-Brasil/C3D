// Test a transform without moving the registered body or waking its island.
function motionOptions(dim) {
    var q={from:{origin:dim===2?[0,0]:[0,0,0],rotation:dim===2?0:[0,0,0]},
        motion:dim===2?[0,0]:[0,0,0],margin:dim===2?0.08:0.001,max_collisions:1,
        exclude_bodies:[],exclude_objects:[],recovery_as_collision:false,collide_separation_ray:false};
    ["from","motion","margin","max_collisions","exclude_objects","exclude_bodies"].forEach(function(k){valueAccess(q,k);});
    ["recovery_as_collision","collide_separation_ray"].forEach(function(k){
        q["is_"+k+"_enabled"]=function(){return q[k];};
        q["set_"+k+"_enabled"]=function(v){q[k]=v;};
    });
    return q;
}
function motionResult(kinematic) {
    var r={$hits:[]};
    function hit(i){return r.$hits[i||0];}
    function shape(n,index) {
        if(!n) return null;
        for(var j=0;j<n.children.length;j++) {
            var child=n.children[j];
            if(/^Collision(Shape|Polygon)/.test(child.type) && index--===0) return child;
        }
        return null;
    }
    r.get_angle=function(up,i) {
        var n=hit(i).normal;
        up=up||(n.length===3?[0,1,0]:[0,-1]);
        return Math.acos(Math.max(-1,Math.min(1,n[0]*up[0]+n[1]*up[1]+(n[2]||0)*(up[2]||0))));
    };
    r.get_collision_count=function(){return r.$hits.length;};
    r.get_collision_point=r.get_position=function(i){return hit(i).point.slice();};
    r.get_collision_normal=r.get_normal=function(i){return hit(i).normal.slice();};
    r.get_collision_depth=r.get_depth=function(i){return Math.max(0,-hit(i).separation);};
    r.get_collision_local_shape=function(i){return hit(i).local;};
    r.get_local_shape=function(i){return shape(r.$body,hit(i).local);};
    r.get_collider=function(i){return hit(i).collider;};
    r.get_collider_id=function(i){return hit(i).collider_id;};
    r.get_collider_rid=function(i){return hit(i).rid;};
    r.get_collider_shape_index=function(i){return hit(i).shape;};
    r.get_collider_shape=function(i){return kinematic?shape(hit(i).collider,hit(i).shape):hit(i).shape;};
    r.get_collider_velocity=function(i){
        var n=hit(i).collider;
        if(!n) return hit(i).velocity.slice();
        return (n.linear_velocity||n.velocity||n.constant_linear_velocity||gdMul(r.$travel,0)).slice();
    };
    r.get_collision_safe_fraction=r.get_collision_unsafe_fraction=function(){return r.$fraction;};
    r.get_travel=function(){return r.$travel.slice();};
    r.get_remainder=function(){return r.$remainder.slice();};
    return r;
}
function installMotion(proto,w,space) {
    proto.$testMotion=function(q,out) {
        var dim=this.spatial?3:2,d=w.lookup(this.$rid);
        var skip=(q.exclude_bodies||[]).concat(q.exclude_objects||[],[this.$rid]),i,j;
        for(i=0;this.$ignore && i<this.$ignore.length;i++) skip.push(this.$ignore[i].$rid);
        var options={collision_mask:this.collision_mask,exclude:skip,margin:q.margin,$body:this};
        var rotation=q.from.rotation, hits=[],fraction=1;
        for(i=0;i<d.shapes.length;i++) {
            var s=d.shapes[i],angle,p;
            if(s.kind>4) throw Error("Teste de movimento requer primitivas convexas");
            if(dim===2) {
                var c=Math.cos(rotation),sn=Math.sin(rotation);
                angle=rotation+(s.r||0);
                p=[100*(s.p[0]*c-s.p[1]*sn),100*(s.p[0]*sn+s.p[1]*c)];
            } else {
                angle=gdAdd(rotation,s.r||[0,0,0]);
                p=space.rotate(s.p,rotation);
            }
            p=gdAdd(q.from.origin,p);
            var list=w.query(dim,p,gdAdd(p,q.motion),angle,s,options,q.max_collisions||1,!q.recovery_as_collision);
            for(j=0;j<list.length;j++) {
                var h=list[j];
                if(h.fraction<fraction) {hits=[];fraction=h.fraction;}
                if(h.fraction===fraction && hits.length<(q.max_collisions||1)) {
                    if(!h.collider) {
                        var other=w.lookup(h.rid);
                        h.velocity=(other && other.node.linear_velocity)||gdMul(q.motion,0);
                    }
                    h.local=s.index===undefined?i:s.index;
                    hits.push(h);
                }
            }
        }
        if(out) {
            out.$body=this;out.$hits=hits;out.$fraction=fraction;
            out.$travel=gdMul(q.motion,fraction);out.$remainder=sub(q.motion,out.$travel);
        }
        return hits.length>0;
    };
    proto.test_move=function(from,motion,out,margin,recovery,max) {
        var q=motionOptions(this.spatial?3:2);
        q.from=from;q.motion=motion;q.recovery_as_collision=!!recovery;
        if(margin!==undefined) q.margin=margin;
        if(max) q.max_collisions=max;
        return this.$testMotion(q,out);
    };
}
