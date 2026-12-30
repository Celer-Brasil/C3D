// Cast nodes and script queries share one native broadphase per dimension.
function queryEmpty(v) {return v.length===undefined?Object.keys(v).length===0:!v.length;}
function queryShape(type) {
    var flat=type.slice(-2)==="2D";
    if(type==="WorldBoundaryShape3D") return {type:type,plane:{normal:[0,1,0],d:0}};
    if(type==="HeightMapShape3D") return {type:type,map_width:2,map_depth:2,map_data:[0,0,0,0]};
    if(type==="SegmentShape2D") return {type:type,a:[0,0],b:[0,10]};
    if(type==="ConcavePolygonShape2D") return {type:type,segments:[]};
    if(type==="ConcavePolygonShape3D") return {type:type,faces:[],backface_collision:false};
    if(type.indexOf("ConvexPolygon")===0) return {type:type,points:[]};
    if(type==="WorldBoundaryShape2D") return {type:type,normal:[0,-1],distance:0};
    if(type.indexOf("SeparationRay")===0) return {type:type,length:flat?20:1,slide_on_slope:false};
    if(type==="RectangleShape2D" || type==="BoxShape3D") return {type:type,size:flat?[20,20]:[1,1,1]};
    if(type==="CircleShape2D" || type==="SphereShape3D") return {type:type,radius:flat?10:0.5};
    return {type:type,radius:flat?10:0.5,height:flat?30:2};
}
function shapeData(s,dim) {
    if(s && s.kind) return s;
    if(!s || !s.type || s.type.slice(-2)!==dim+"D") throw Error("Forma de consulta ausente ou incompatível");
    var k=dim===2?0.01:1,r=s.radius*k;
    if(s.points || s.a || s.segments) {
        var vertices=s.points||s.segments||[s.a,s.b],radius=0;
        for(var i=0;i<vertices.length;i++)
            radius=Math.max(radius,Math.abs(vertices[i][0])+Math.abs(vertices[i][1]));
        return {kind:s.segments?6:5,vertices:vertices,half:[dim===2?radius*k:1,0]};
    }
    if(s.size) return {kind:1,half:gdMul(s.size,k*0.5)};
    if(s.type==="CylinderShape3D") return {kind:4,half:[r,s.height*0.5,r]};
    if(s.type.indexOf("Capsule")===0) return {kind:3,half:[r,Math.max(0,s.height*k-2*r)]};
    return {kind:2,half:[r,0]};
}
function queryResult(type) {
    var out={max_intersections:32,max_collisions:32,$hits:[]};
    var multiple=/Intersect(Point|Shape)/.test(type);
    out.get_intersection_count=function(){return out.$hits.length;};
    out.get_collision_count=function(){return out.$hits.length/2;};
    out.get_point_on_queried_shape=function(i){return out.$hits[i*2].slice();};
    out.get_point_on_colliding_shape=function(i){return out.$hits[i*2+1].slice();};
    out.set_max_intersections=function(n){out.max_intersections=n;};
    out.set_max_collisions=function(n){out.max_collisions=n;};
    var fields={collider_rid:"rid",collider_shape:"shape",collider_face_index:"face_index",collider_velocity:"linear_velocity"};
    ("collider collider_rid collider_shape collider_id collider_face_index position point normal collider_velocity "+
     "safe_fraction unsafe_fraction max_intersections max_collisions").split(" ").forEach(function(key){
        out["get_"+key]=function(i) {
            var v=multiple && i!==undefined?out.$hits[i][fields[key]||key]:out[key];
            return Array.isArray(v)?v.slice():v;
        };
    });
    return out;
}
function queryOptions(from,to,mask,exclude) {
    return {from:from,to:to,collision_mask:mask===undefined?4294967295:mask,
        exclude:exclude||[],collide_with_areas:false,collide_with_bodies:true,hit_back_faces:true};
}
function installQueries(proto,w,space,transform) {
    // GodotPhysics returns the last clear interval endpoint and the first
    // blocked endpoint. Reconstruct its adaptive search from the native TOI,
    // avoiding another eight sweeps across the JS/native boundary.
    function fractions(dim,h,motion) {
        if(!h || h.fraction>=1) return [1,1];
        if(h.fraction<=0) return [0,0];
        var low=0,high=1,weight=0.5;
        var jolt=dim===3 && data.physics2d.jolt;
        var steps=8;
        if(jolt && motion) {
            // Jolt chooses 4..16 bisections from the sweep length in mm.
            var length2=(motion[0]*motion[0]+motion[1]*motion[1]+motion[2]*motion[2])*1000000;
            steps=4;
            for(var threshold=1024;steps<16 && length2>=threshold;threshold*=4) steps++;
        }
        for(var i=0;i<steps;i++) {
            var mid=low+(high-low)*weight;
            // Jolt counts tangency as clear until there is penetration.
            if(jolt?mid>h.fraction:mid>=h.fraction) {
                high=mid;
                weight=!jolt && i && !low?0.25:0.5;
            } else {
                low=mid;
                weight=!jolt && i && high===1?0.75:0.5;
            }
        }
        return [low,high];
    }
    function runQuery(d,p,end,r,s,q,count,cast,index) {
        var jolt=d===3 && data.physics2d.jolt;
        var hits=w.query(d,p,end,r,s,q,count,cast,index||0,jolt);
        if(jolt && !jolt.faces && s.kind===-1 && hits.length) hits[0].face_index=-1;
        return hits;
    }
    function direct(dim,index) {
        function query(d,p,end,r,s,q,count,cast) {
            return runQuery(d,p,end,r,s,q,count,cast,index);
        }
        var zero=dim===2?[0,0]:[0,0,0];
        function shapes(q,max,moving,motionOnly) {
            var pose=q.transform||{},p=pose.origin||q.position||zero;
            return query(dim,p,moving && q.motion?gdAdd(p,q.motion):p,pose.rotation||0,
                shapeData(q.shape || (world.resolveQueryShape && world.resolveQueryShape(q,dim)),dim),q,max===undefined?32:max,motionOnly);
        }
        var state={
            intersect_ray:function(q) {return query(dim,q.from,q.to,0,{kind:-1},q,1)[0]||{};},
            intersect_point:function(q,max) {
                var p=q.position||zero;
                return query(dim,p,p,0,{kind:0},q,max===undefined?32:max);
            },
            intersect_shape:function(q,max) {return shapes(q,max,dim===2);},
            collide_shape:function(q,max) {
                var list=shapes(q,max,dim===2),pairs=[];
                for(var i=0;i<list.length;i++) {
                    var h=list[i];
                    pairs.push(gdAdd(h.point,gdMul(h.normal,h.separation)),h.point.slice());
                }
                return pairs;
            },
            cast_motion:function(q) {
                var h=shapes(q,1,true,true)[0];
                return fractions(dim,h,q.motion);
            },
            get_rest_info:function(q) {
                var h=shapes(q,1,false)[0];
                if(!h) return {};
                var body=w.lookup(h.rid).node;
                h.linear_velocity=body.linear_velocity || body.constant_linear_velocity?
                    body.get_velocity_at_position(h.point):zero.slice();
                return h;
            }
        };
        ["intersect_ray","intersect_point","intersect_shape","cast_motion","collide_shape","get_rest_info"].forEach(function(method){
            state[method+"_into"]=function(q,out) {
                var h=state[method](q,method==="collide_shape"?out.max_collisions:out.max_intersections);
                if(method==="cast_motion") {
                    out.safe_fraction=h[0]; out.unsafe_fraction=h[1];
                    return h[0]<1;
                }
                if(Array.isArray(h)) {
                    out.$hits=h;
                    return h.length>0;
                }
                out.collider=h.collider||null;
                out.collider_id=h.collider_id||0; out.collider_rid=h.rid||0;
                out.collider_shape=h.shape===undefined?-1:h.shape;
                out.collider_face_index=h.face_index===undefined?-1:h.face_index;
                out.position=out.point=h.point||zero.slice();
                out.normal=h.normal||zero.slice();
                out.collider_velocity=h.linear_velocity||zero.slice();
                return !!h.rid;
            };
        });
        return {$direct:function(i){return direct(dim,i).direct_space_state;},direct_space_state:state,space:-dim,
            get_space:function(){return -dim;},get_direct_space_state:function(){return state;}};
    }
    var world2=direct(2),world3=direct(3);
    Object.defineProperty(proto,"global_transform",{get:function(){
        return {origin:this.global_position.slice(),rotation:this.spatial?this.rotation.slice():transform(this)[1]};
    },set:function(pose){
        this.global_position=pose.origin.slice();
        this.rotation=this.spatial?pose.rotation.slice():pose.rotation-transform(this.$parent)[1];
    }});
    /* WORLD RESOURCES */
    proto.get_world_2d=function(){return world2;};
    proto.get_world_3d=function(){return world3;};
    proto.get_rid=function(){return this.$rid||0;};
    proto.add_exception_rid=function(id) {
        var list=this.$exceptions||(this.$exceptions=[]);
        if(list.indexOf(id)<0) list.push(id);
    };
    proto.remove_exception_rid=function(id) {
        var list=this.$exceptions||[],i=list.indexOf(id);
        if(i>=0) list.splice(i,1);
    };
    proto.add_exception=function(n){this.add_exception_rid(n.get_rid());};
    proto.remove_exception=function(n){this.remove_exception_rid(n.get_rid());};
    proto.clear_exceptions=function(){this.$exceptions=[];};
    proto.force_raycast_update=proto.force_shapecast_update=function() {
        if(this.cast && !this.shape) {this.collision_result=[];return;}
        var p,r,v=this.target_position;
        if(this.spatial) {
            p=this.position; r=this.rotation;
            v=space.rotate(v,r);
            if(this.ray3.parent) {
                var parent=this.get_node(this.ray3.parent);
                p=gdAdd(parent.position,space.rotate(p,parent.rotation));
                v=space.rotate(v,parent.rotation);
                r=gdAdd(parent.rotation,r);
            }
        } else {
            var t=transform(this),c=Math.cos(t[1]),s=Math.sin(t[1]);
            p=t[0]; r=t[1]; v=[v[0]*c-v[1]*s,v[0]*s+v[1]*c];
        }
        var dim=this.spatial?3:2;
        var hits=runQuery(dim,p,gdAdd(p,v),r,this.shape?shapeData(this.shape,dim):this.cast||{kind:-1},
            this,this.cast?this.max_results:1);
        // ShapeCast reports contacts at the first blocked pose only.
        while(hits.length>1 && hits[hits.length-1].fraction>hits[0].fraction+1/65536) hits.pop();
        this.collision_result=hits;
    };
    function hit(n,i){return (n.collision_result||[])[i||0];}
    proto.is_colliding=function(){return !!hit(this);};
    proto.get_collision_count=function(){return (this.collision_result||[]).length;};
    proto.get_collider=function(i){var h=hit(this,i); return h?h.collider:null;};
    proto.get_collider_rid=function(i){var h=hit(this,i); return h?h.rid:0;};
    proto.get_collider_shape=function(i){var h=hit(this,i); return h?h.shape:-1;};
    proto.get_collision_face_index=function(){var h=hit(this); return h?h.face_index:-1;};
    proto.get_collision_point=function(i){var h=hit(this,i);return h?h.point.slice():this.spatial?[0,0,0]:[0,0];};
    proto.get_collision_normal=function(i){var h=hit(this,i);return h?h.normal.slice():this.spatial?[0,0,0]:[0,0];};
    function castFractions(node) {
        var h=hit(node);
        // Initial overlaps generate a contact but are skipped by cast_motion.
        return !h || h.fraction===0?[1,1]:fractions(node.spatial?3:2,h,node.target_position);
    }
    proto.get_closest_collision_safe_fraction=function(){return castFractions(this)[0];};
    proto.get_closest_collision_unsafe_fraction=function(){return castFractions(this)[1];};
}
