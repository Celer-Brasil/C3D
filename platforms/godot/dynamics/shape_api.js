// Keep shape identity local to the exported SceneTree. Server RIDs and
// resource RIDs occupy disjoint negative ranges modulo four.
var resourceShapes={}, nextShape=-2000;
function valueCopy(v) {
    if(Array.isArray(v)) return Array.isArray(v[0])?v.map(function(p){return p.slice();}):v.slice();
    if(v && v.normal && v.d!==undefined) return {normal:v.normal.slice(),d:v.d};
    if(v && v.origin && v.rotation!==undefined)
        return {origin:v.origin.slice(),rotation:valueCopy(v.rotation)};
    return v;
}
function valueAccess(o,key,boolean) {
    o[boolean?"is_"+key+"_enabled":"get_"+key]=function(){return valueCopy(this[key]);};
    o["set_"+key]=function(v){this[key]=valueCopy(v);};
}
function shapeResource(s) {
    if(!s || !s.type || s.get_rid) return s;
    s.get_rid=function(){
        if(!this.$rid) {
            this.$rid=nextShape;nextShape-=4;
            resourceShapes[this.$rid]=this;
        }
        return this.$rid;
    };
    geometryFields(s);
    /* PAIR METHODS */
    /* SHAPE VISUALS */
    if(s.type.indexOf("Capsule")===0) {
        var radius=s.radius,height=s.height;
        Object.defineProperties(s,{
            radius:{enumerable:true,configurable:true,get:function(){return radius;},
                set:function(v){if(v>=0) {radius=v;height=Math.max(height,2*v);}}},
            height:{enumerable:true,configurable:true,get:function(){return height;},
                set:function(v){if(v>=0) {height=v;radius=Math.min(radius,v/2);}}},
            mid_height:{enumerable:true,get:function(){return height-2*radius;},
                set:function(v){if(v>=0) height=v+2*radius;}}
        });
    }
    if(s.type.slice(-2)==="3D" && s.margin===undefined) s.margin=0.04;
    if(s.custom_solver_bias===undefined) s.custom_solver_bias=0;
    "radius height mid_height size normal distance length slide_on_slope custom_solver_bias margin".split(" ").forEach(function(key){
        if(s[key]!==undefined) valueAccess(s,key);
    });
    return s;
}
function queryParameters(type,from,to,mask,exclude) {
    var dim=type.slice(-2)==="2D"?2:3,zero=dim===2?[0,0]:[0,0,0];
    var q=queryOptions(from?from.slice():zero.slice(),to?to.slice():zero.slice(),mask,exclude?exclude.slice():[]);
    q.hit_from_inside=false;
    var keys="collision_mask exclude";
    if(type.indexOf("Ray")>=0) keys+=" from to";
    else if(type.indexOf("Point")>=0) {
        q.position=zero.slice();keys+=" position";
        if(dim===2) {q.canvas_instance_id=0;keys+=" canvas_instance_id";}
    } else {
        q.margin=0;q.motion=zero.slice();q.transform={origin:zero.slice(),rotation:dim===2?0:zero.slice()};
        var shape=null,rid=0;
        Object.defineProperties(q,{
            shape:{get:function(){return shape;},set:function(v){shape=shapeResource(v);rid=0;}},
            shape_rid:{get:function(){return shape?shape.get_rid():rid;},set:function(v){shape=null;rid=v;}}
        });
        keys+=" shape shape_rid transform margin motion";
    }
    keys.split(" ").forEach(function(k){valueAccess(q,k);});
    ["collide_with_bodies","collide_with_areas","hit_from_inside","hit_back_faces"].forEach(function(k){valueAccess(q,k,true);});
    return q;
}
function resolveQueryShape(q,dim) {
    if(q.shape) return q.shape;
    if(resourceShapes[q.shape_rid]) return resourceShapes[q.shape_rid];
    if(q.shape_rid && world.server) return world.server(dim).$shape(q.shape_rid);
    throw Error("Forma de consulta ausente ou RID inválido");
}

// Reuse the same hull partition and grid winding as the editor exporter.
function hull2(points) {
    function half(a) {
        var out=[];
        for(var i=0;i<a.length;i++) {
            var p=a[i];
            while(out.length>=2) {
                var x=out[out.length-2],y=out[out.length-1];
                if((y[0]-x[0])*(p[1]-x[1])>(y[1]-x[1])*(p[0]-x[0])) break;
                out.pop();
            }
            out.push(p);
        }
        out.pop();return out;
    }
    var a=points.slice().sort(function(x,y){return x[0]-y[0]||x[1]-y[1];});
    return half(a).concat(half(a.reverse()));
}
function gridFaces(s) {
    var w=s.map_width,h=s.map_depth,out=[];
    if(w<2 || h<2 || (w-1)*(h-1)>682 || w*h!==s.map_data.length)
        throw Error("Mapa de altura inválido ou acima de 682 células");
    function point(i){return [i%w-(w-1)/2,s.map_data[i],Math.floor(i/w)-(h-1)/2];}
    function tri(a,b,c){
        if(isFinite(s.map_data[a]) && isFinite(s.map_data[b]) && isFinite(s.map_data[c]))
            out.push(point(a),point(b),point(c));
    }
    for(var z=0;z<h-1;z++) for(var x=0;x<w-1;x++) {
        var i=z*w+x;
        tri(i,i+w,i+1);tri(i+1,i+w,i+w+1);
    }
    return out;
}
function shapePieces(s,dim,t,index,oneWay,list) {
    if(!s || s.type.slice(-2)!==dim+"D") throw Error("Dimensão de forma inválida");
    var p=dim===2?gdMul(t.origin,0.01):t.origin,r=t.rotation,i;
    function add(h) {
        h.p=h.p||p;if(h.r===undefined) h.r=r;
        h.index=index;h.one_way=oneWay;list.push(h);
    }
    if(s.type.indexOf("SeparationRay")===0) return;
    if(dim===3) {
        if(s.plane) add({kind:7,half:[1,1,1],plane:s.plane.normal.concat(s.plane.d)});
        else if(s.points || s.faces || s.map_data) {
            var v=s.points||s.faces||gridFaces(s);
            if(!v.length) return;
            if(v.length>4096 || (s.points?v.length<4:v.length%3)) throw Error("Vértices 3D inválidos");
            add({kind:s.points?5:6,half:[1,1,1],vertices:v,margin:s.margin,backface_collision:s.backface_collision,heightmap:!!s.map_data});
        } else add(shapeData(s,3));
        return;
    }
    if(s.normal) {
        var angle=r+Math.atan2(s.normal[0],-s.normal[1]),depth=16380,offset=s.distance/100-depth;
        add({kind:1,p:[p[0]+Math.sin(angle)*offset,p[1]-Math.cos(angle)*offset],r:angle,half:[32767,depth]});
    } else if(s.points || s.segments || s.a) {
        var cs=Math.cos(r),sn=Math.sin(r);
        var points=(s.points?hull2(s.points):s.segments||[s.a,s.b]).map(function(v){
            return [p[0]+(cs*v[0]-sn*v[1])/100,p[1]+(sn*v[0]+cs*v[1])/100];
        });
        if(s.points) {
            for(i=1;i<points.length-1;i+=6)
                add({kind:5,half:[1,1],points:[points[0]].concat(points.slice(i,i+7))});
        } else {
            if(points.length%2) throw Error("Segmentos exigem pares de pontos");
            for(i=0;i<points.length;i+=2)
                add({kind:6,half:[1,1],points:points.slice(i,i+2)});
        }
    } else if(s.height) {
        var a=s.radius/100,b=s.height/200-a;
        if(b>0) add({kind:1,half:[a,b]});
        for(i=-1;i<=1;i+=2) {
            add({kind:2,p:[p[0]-i*b*Math.sin(r),p[1]+i*b*Math.cos(r)],half:[a,0]});
            if(!b) break;
        }
    } else add(shapeData(s,2));
}
function shapeSamples(s) {
    var low=Infinity,high=-Infinity;
    for(var i=0;i<s.map_data.length;i++) {
        var v=s.map_data[i];
        if(isFinite(v)) {low=Math.min(low,v);high=Math.max(high,v);}
    }
    return [low,high];
}
function geometryFields(s) {
    var keys="a b segments points plane faces map_data map_width map_depth backface_collision";
    keys.split(" ").forEach(function(key) {
        if(s[key]===undefined) return;
        var value=s[key];
        Object.defineProperty(s,key,{enumerable:true,configurable:true,
            get:function(){return value;},
            set:function(v){
                if(key==="map_width" || key==="map_depth") {
                    if(v<1 || Math.floor(v)!==v || v>4096) throw Error("Dimensão de mapa inválida");
                    var count=v*(key==="map_width"?s.map_depth:s.map_width);
                    if(count>4096) throw Error("Mapa de altura grande demais");
                    var heights=s.map_data.slice(0,count);
                    while(heights.length<count) heights.push(0);
                    value=v;s.map_data=heights;
                } else {
                    if(key==="map_data" && v.length!==s.map_width*s.map_depth) throw Error("Tamanho do mapa inválido");
                    value=valueCopy(v);
                }
                s.$revision=(s.$revision||0)+1;
            }});
        valueAccess(s,key);
    });
    if(s.type==="ConvexPolygonShape2D") s.set_point_cloud=function(v){s.points=hull2(v);};
    if(s.faces) {
        s.is_backface_collision_enabled=function(){return s.backface_collision;};
        s.set_backface_collision_enabled=s.set_backface_collision;
    }
    if(s.map_data) {
        s.update_map_data_from_image=function(image,low,high) {
            var w=image.get_width(),h=image.get_height(),values=[];
            if(w<2 || h<2 || (w-1)*(h-1)>682) throw Error("Imagem de altura inválida");
            for(var y=0;y<h;y++) for(var x=0;x<w;x++) {
                var pixel=image.get_pixel(x,y);
                values.push(low+(high-low)*(pixel.r===undefined?pixel[0]:pixel.r));
            }
            s.map_width=1;s.map_depth=h;s.map_width=w;s.map_data=values;
        };
        s.get_min_height=function(){return shapeSamples(s)[0];};
        s.get_max_height=function(){return shapeSamples(s)[1];};
    }
}

function installConvex(proto) {
    proto.make_convex_from_siblings=function(){
        if(!this.convex_siblings || this.convex_siblings.length<4) return;
        this.shape=shapeResource({type:"ConvexPolygonShape3D",points:valueCopy(this.convex_siblings)});
        this.resource_changed();
    };
}
