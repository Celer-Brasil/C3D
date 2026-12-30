// Server-created objects share the native world and allocator with scene nodes.
// Keep their RID stable when clearing geometry or detaching from the space.
function installResources(api,dim,w,space,body,field) {
    var owned={},shapes={},serial=-1000-dim,flat=dim===2;
    function zero(){return flat?[0,0]:[0,0,0];}
    function identity(){return {origin:zero(),rotation:flat?0:zero()};}
    function pose(t){return {origin:t.origin.slice(),rotation:flat?t.rotation:t.rotation.slice()};}
    function create(area) {
        var v=zero(),r=flat?0:v,gravity=flat?data.physics2d.gravity:data.gravity3;
        var n=make({type:(area?"Area":"RigidBody")+dim+"D",name:"",spatial:!flat,position:v,
            rotation:r,collision_layer:1,collision_mask:1,monitorable:true,monitoring:true});
        if(area) {
            n.area_defaults={point:false,unit:0,center:zero(),direction:flat?[0,-1]:[0,-1,0],
                priority:0,gravity:9.80665,linear:0.1,angular:flat?1:0.1,modes:[0,0,0]};
            if(!flat) {
                n.wind_source=zero();n.wind_direction=zero();
                n.wind_force_magnitude=0;n.wind_attenuation_factor=0;
            }
        } else {
            n.$detached=true;n.mass=1;n.gravity_scale=1;n.can_sleep=true;n.sleeping=false;n.freeze=false;
            n.linear_damp_mode=0;n.angular_damp_mode=0;
            n.linear_velocity=zero();n.angular_velocity=flat?0:zero();
            n.constant_force=zero();n.constant_torque=flat?0:zero();
            n.center_of_mass=zero();n.inertia=flat?0:zero();n.max_contacts_reported=0;
            n.damping=[0,0];n.default_damping=flat?data.damping2:data.damping3;
            n.linear_damp=n.default_damping[0];n.angular_damp=n.default_damping[1];
            n.friction=1;n.bounce=0;
        }
        if(!flat) n.body3={dim:3,layer:1,mask:1,kind:area?3:0,mass:1,gravity:gravity,
            gravity_scale:1,shapes:[],meshes:[],friction:1,bounce:0};
        n.$serverShapes=[];n.$inside=true;n.$space=0;
        world.register(n);
        owned[n.$rid]=n;api.$bind(n);
        return n.$rid;
    }
    function object(id,area) {
        var n=owned[id];
        if(!n || (area!==undefined && (n.type.indexOf("Area")===0)!==area))
            throw Error("A operação requer RID criado pelo servidor");
        return n;
    }
    function resource(id) {
        if(!shapes[id] && resourceShapes[id]) {
            var s=resourceShapes[id];
            for(var i=0;i<types.length;i++) if(s.type===types[i][1]+"Shape"+dim+"D")
                return {shape:s,type:types[i][2]};
        }
        if(!shapes[id]) throw Error("RID de forma inválido");
        return shapes[id];
    }
    function record(n,i) {
        if(!n.$serverShapes[i]) throw Error("Índice de forma inválido");
        return n.$serverShapes[i];
    }
    function rebuild(n) {
        var list=[];
        if(n.$space) n.$serverShapes.forEach(function(s,i) {
            if(s.disabled) return;
            shapePieces(resource(s.id).shape,dim,s.pose,i,s.one_way,list);
        });
        w.reshape(n,list);
    }
    function changed(id,drop) {
        Object.keys(owned).forEach(function(key) {
            var n=owned[key];
            if(!n.$serverShapes.some(function(s){return s.id===id;})) return;
            if(drop) n.$serverShapes=n.$serverShapes.filter(function(s){return s.id!==id;});
            rebuild(n);
        });
    }
    var types=flat?[["circle","Circle",3],["rectangle","Rectangle",4],["capsule","Capsule",5]]:
        [["sphere","Sphere",2],["box","Box",3],["capsule","Capsule",4],["cylinder","Cylinder",5]];
    types.push(["world_boundary","WorldBoundary",0],["separation_ray","SeparationRay",1],
        ["convex_polygon","ConvexPolygon",6],["concave_polygon","ConcavePolygon",7],
        flat?["segment","Segment",2]:["heightmap","HeightMap",8]);
    types.forEach(function(t){
        api[t[0]+"_shape_create"]=function(){
            var id=serial;serial-=4;
            shapes[id]={type:t[2],shape:shapeResource(queryShape(t[1]+"Shape"+dim+"D"))};
            return id;
        };
    });
    api.shape_get_margin=function(id){return resource(id).shape.margin;};
    api.shape_set_margin=function(id,v){
        if(!(v>=0)) throw Error("Margem de forma inválida");
        resource(id).shape.margin=v;changed(id,false);
    };
    // GodotPhysics3D 4.8 also reports an error and returns an empty RID.
    api.custom_shape_create=function(){diagnostic("GodotPhysics3D não implementa formas personalizadas");return 0;};
    api.shape_get_type=function(id){return resource(id).type;};
    api.shape_get_data=function(id){
        var s=resource(id).shape;
        if(s.plane) return valueCopy(s.plane);
        if(s.normal) return [s.normal.slice(),s.distance];
        if(s.a) return rect2(s.a,s.b);
        if(s.length!==undefined) return {length:s.length,slide_on_slope:s.slide_on_slope};
        if(s.segments || s.points) return valueCopy(s.segments||s.points);
        if(s.faces) return {faces:valueCopy(s.faces),backface_collision:s.backface_collision};
        if(s.map_data) return {width:s.map_width,depth:s.map_depth,heights:s.map_data.slice(),
            min_height:s.get_min_height(),max_height:s.get_max_height()};
        if(s.size) return gdMul(s.size,0.5);
        if(!s.height) return s.radius;
        return flat?[s.height,s.radius]:{radius:s.radius,height:s.height};
    };
    api.shape_set_data=function(id,value) {
        var s=resource(id).shape;
        if(s.plane) s.plane=value;
        else if(s.normal) {s.normal=value[0].slice();s.distance=value[1];}
        else if(s.a) {s.a=value.position;s.b=value.size;}
        else if(s.length!==undefined) {s.length=value.length;s.slide_on_slope=!!value.slide_on_slope;}
        else if(s.segments) s.segments=value;
        else if(s.points) s.points=value;
        else if(s.faces) {s.faces=value.faces;s.backface_collision=!!value.backface_collision;}
        else if(s.map_data) {
            if(value.width*value.depth!==value.heights.length || (value.width-1)*(value.depth-1)>682)
                throw Error("Mapa de altura inválido");
            s.map_width=1;s.map_depth=value.depth;s.map_width=value.width;s.map_data=value.heights;
        } else if(s.size) {
            if(!Array.isArray(value) || value.length!==dim || value.some(function(x){return !(x>0);}))
                throw Error("Semieixos inválidos");
            s.size=gdMul(value,2);
        } else if(s.height) {
            var radius=flat?value[1]:value.radius,height=flat?value[0]:value.height;
            if(!(radius>0 && height>0)) throw Error("Raio ou altura inválida");
            s.radius=radius;s.height=height;
        } else {
            if(!(value>0)) throw Error("Raio inválido");
            s.radius=value;
        }
        changed(id,false);
    };
    api.$shape=function(id){return resource(id).shape;};
    api.free_rid=function(id){
        if(api.$freeSpace(id) || (api.$freeSoft && api.$freeSoft(id))) return;
        if(shapes[id]) {changed(id,true);delete shapes[id];return;}
        var n=object(id);
        n.$inside=false;
        world.unregister(n);
        delete owned[id];
    };
    ["body","area"].forEach(function(prefix){
        var area=prefix==="area";
        function get(id){return object(id,area);}
        api[prefix+"_create"]=function(){return create(area);};
        var move=api[prefix+"_set_space"];
        api[prefix+"_set_space"]=function(id,target){
            move(id,target);
            var n=owned[id];
            if(n) {rebuild(n);if(!area) w.configure(n);}
        };
        api[prefix+"_add_shape"]=function(id,rid,t,disabled){
            var n=get(id);resource(rid);
            n.$serverShapes.push({id:rid,pose:t?pose(t):identity(),disabled:!!disabled});rebuild(n);
        };
        api[prefix+"_get_shape_count"]=function(id){
            if(owned[id]) return get(id).$serverShapes.length;
            var n=area?field(id):body(id);
            if(n.$owners) return n.$owners.reduce(function(count,o){return count+o.shapes.length;},0);
            return n.children.filter(function(c){return /^Collision(Shape|Polygon)/.test(c.type);}).length;
        };
        api[prefix+"_get_shape"]=function(id,i){
            if(owned[id]) return record(get(id),i).id;
            var n=area?field(id):body(id);
            if(n.$owners) {
                var owner=n.shape_find_owner(i);
                if(owner<0) throw Error("Índice de forma inválido");
                return n.shape_owner_get_shape(owner,i-n.shape_owner_get_shape_index(owner,0)).get_rid();
            }
            var c=n.children.filter(function(child){return /^Collision(Shape|Polygon)/.test(child.type);})[i];
            return c && c.shape?shapeResource(c.shape).get_rid():0;
        };
        api[prefix+"_set_shape"]=function(id,i,rid){
            var n=get(id);resource(rid);record(n,i).id=rid;rebuild(n);
        };
        api[prefix+"_get_shape_transform"]=function(id,i){
            if(owned[id]) return pose(record(get(id),i).pose);
            var n=area?field(id):body(id);
            if(n.$owners) return n.shape_owner_get_transform(n.shape_find_owner(i));
            var c=n.children.filter(function(child){return /^Collision(Shape|Polygon)/.test(child.type);})[i];
            if(!c) throw Error("Índice de forma inválido");
            return {origin:c.position.slice(),rotation:valueCopy(c.rotation||0)};
        };
        api[prefix+"_set_shape_transform"]=function(id,i,t){
            var n=get(id);record(n,i).pose=pose(t);rebuild(n);
        };
        api[prefix+"_set_shape_disabled"]=function(id,i,v){
            var n=get(id);record(n,i).disabled=v;rebuild(n);
        };
        api[prefix+"_remove_shape"]=function(id,i){
            var n=get(id);record(n,i);n.$serverShapes.splice(i,1);rebuild(n);
        };
        api[prefix+"_clear_shapes"]=function(id){var n=get(id);n.$serverShapes=[];rebuild(n);};
    });
    api.body_set_shape_as_one_way_collision=function(id,i,v){
        var n=object(id,false);record(n,i).one_way=v;rebuild(n);
    };
    api.area_set_transform=function(id,t){field(id).global_transform=t;};
    api.area_get_transform=function(id){return field(id).global_transform;};
    api.area_set_monitorable=function(id,v){field(id).monitorable=v;};
    api.body_get_mode=function(id){
        var n=body(id);
        if(n.mass===undefined) return w.lookup(id).kind===2?1:0;
        return n.freeze?(n.freeze_mode?1:0):(n.lock_rotation?3:2);
    };
    api.body_set_mode=function(id,mode){
        var n=body(id);
        if(n.mass===undefined || mode<0 || mode>3) throw Error("Modo de corpo inválido");
        if(api.body_get_mode(id)!==mode) n.sleeping=mode<2;
        n.freeze=mode<2;n.freeze_mode=mode===1?1:0;n.lock_rotation=mode===3;
        w.configure(n);
    };
}
