// Owners have stable IDs. Shape indices, on the other hand, compact after
// removal and are shared by every native fixture of the same Godot shape.
function installOwners(proto,w) {
    function records(n) {
        if(n.$owners) return n.$owners;
        var r=n.$owners=[],index=0;
        n.children.forEach(function(c){
            if(!/^Collision(Shape|Polygon)/.test(c.type)) return;
            var a=c.shape?[shapeResource(c.shape)]:[];
            if(c.polygon) a=polygonShapes(c,!!n.spatial);
            r.push({id:index++,node:c,owner:c,shapes:a,child:true});
        });
        n.$nextOwner=index;
        return r;
    }
    function owner(n,id) {
        var list=records(n);
        for(var i=0;i<list.length;i++) if(list[i].id===id) return list[i];
        throw Error("Proprietário de forma inválido");
    }
    function refresh(n) {
        if(n.$base===undefined) return;
        var list=[],index=0,colliders=[];
        records(n).forEach(function(o){
            var c=o.node;
            if(o.child && !o.override) {
                if(c.polygon) o.shapes=polygonShapes(c,!!n.spatial);
                else o.shapes=c.shape?[shapeResource(c.shape)]:[];
            }
            o.shapes.forEach(function(s){
                if(!c.disabled) {
                    var start=list.length;
                    shapePieces(s,n.spatial?3:2,{origin:c.position,rotation:c.rotation||0},index,c.one_way_collision,list);
                    if(!n.spatial) {
                        for(var i=start;i<list.length;i++) list[i].direction=c.one_way_collision_direction;
                        colliders.push({type:"CollisionShape2D",position:c.position,rotation:c.rotation||0,
                            one_way_collision:c.one_way_collision,one_way_collision_direction:c.one_way_collision_direction,
                            boundary:!!s.normal,shape:s,box:s.size?gdMul(s.size,0.5):null,radius:s.radius,$index:index});
                    } else if(c.shape_scale && s.size && list[start]) list[start].half=mul(list[start].half,c.shape_scale);
                }
                index++;
            });
        });
        w.reshape(n,list);
        if(!n.spatial) {n.$single=null;n.$shapes=[];n.$ownerColliders=colliders;}
    }
    proto.$refreshOwners=function(){refresh(this);};
    proto.get_shape_owners=function(){return records(this).map(function(o){return o.id;});};
    proto.create_shape_owner=function(obj){
        var list=records(this),id=this.$nextOwner++;
        list.push({node:{position:this.spatial?[0,0,0]:[0,0],rotation:this.spatial?[0,0,0]:0,
            one_way_collision_direction:[0,1],one_way_collision_margin:1},id:id,owner:obj,shapes:[]});
        return id;
    };
    proto.remove_shape_owner=function(id){
        var o=owner(this,id);
        this.$owners.splice(this.$owners.indexOf(o),1);refresh(this);
    };
    proto.shape_owner_add_shape=function(id,s){
        if(!s || s.type.slice(-2)!==(this.spatial?"3D":"2D")) throw Error("Dimensão de forma inválida");
        var o=owner(this,id);o.override=true;o.shapes.push(shapeResource(s));refresh(this);
    };
    proto.shape_owner_remove_shape=function(id,i){
        var o=owner(this,id);
        if(!o.shapes[i]) throw Error("Índice de forma inválido");
        o.override=true;o.shapes.splice(i,1);refresh(this);
    };
    proto.shape_owner_clear_shapes=function(id){var o=owner(this,id);o.override=true;o.shapes=[];refresh(this);};
    proto.shape_find_owner=function(index) {
        var list=records(this);
        for(var i=0;index>=0 && i<list.length;i++) {
            if(index<list[i].shapes.length) return list[i].id;
            index-=list[i].shapes.length;
        }
        return -1;
    };
    proto.shape_owner_get_owner=function(id){return owner(this,id).owner;};
    proto.shape_owner_get_shape=function(id,i){return owner(this,id).shapes[i]||null;};
    proto.shape_owner_get_shape_count=function(id){return owner(this,id).shapes.length;};
    proto.shape_owner_get_shape_index=function(id,i){
        var o=owner(this,id);
        if(!o.shapes[i]) return -1;
        for(var j=0;this.$owners[j]!==o;j++) i+=this.$owners[j].shapes.length;
        return i;
    };
    proto.shape_owner_get_transform=function(id){
        var c=owner(this,id).node;return {origin:c.position.slice(),rotation:valueCopy(c.rotation||0)};
    };
    proto.shape_owner_set_transform=function(id,t){
        var c=owner(this,id).node;c.position=t.origin.slice();c.rotation=valueCopy(t.rotation);refresh(this);
    };
    ["disabled","one_way_collision","one_way_collision_margin","one_way_collision_direction"].forEach(function(k){
        var getter=k==="disabled"?"is_shape_owner_disabled":k==="one_way_collision"?"is_shape_owner_one_way_collision_enabled":"get_shape_owner_"+k;
        proto[getter]=function(id){var v=owner(this,id).node[k];return k==="disabled"||k==="one_way_collision"?!!v:valueCopy(v);};
        proto["shape_owner_set_"+k]=function(id,v){owner(this,id).node[k]=valueCopy(v);refresh(this);};
    });
}
function polygonShapes(c,spatial) {
    var p=c.polygon,idx=[],out=[],area=0,i,j;
    if(!spatial && c.build_mode===1) {
        var lines=[];
        for(i=0;i<p.length;i++) lines.push(p[i],p[(i+1)%p.length]);
        return [shapeResource({type:"ConcavePolygonShape2D",segments:lines})];
    }
    function cross(a,b,d){return (b[0]-a[0])*(d[1]-a[1])-(b[1]-a[1])*(d[0]-a[0]);}
    for(i=0;i<p.length;i++) {
        idx.push(i);
        area+=cross([0,0],p[i],p[(i+1)%p.length]);
    }
    if(area<0) idx.reverse();
    while(idx.length>=3) {
        var len=idx.length;
        for(i=0;i<len;i++) {
            var a=p[idx[(i+len-1)%len]],b=p[idx[i]],d=p[idx[(i+1)%len]];
            if(cross(a,b,d)<=0) continue;
            for(j=0;j<len;j++) {
                var q=p[idx[j]];
                if(q!==a && q!==b && q!==d && cross(a,b,q)>=0 && cross(b,d,q)>=0 && cross(d,a,q)>=0) break;
            }
            if(j!==len) continue;
            var points=[a,b,d];
            if(spatial) {
                points=[];
                [a,b,d].forEach(function(v){points.push(v.concat(-c.depth/2),v.concat(c.depth/2));});
            }
            out.push(shapeResource({type:spatial?"ConvexPolygonShape3D":"ConvexPolygonShape2D",points:points,margin:0.001}));
            idx.splice(i,1);break;
        }
        if(idx.length===len) throw Error("Polígono de colisão inválido");
    }
    return out;
}
