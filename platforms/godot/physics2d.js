// Colisões 2D analíticas em coordenadas lógicas. Incluído só em cenas físicas.
function createPhysics(proto) {
    var cfg=data.physics2d, bodies=[], areas=[], delta=1/cfg.ticks;
    var EPS=1e-7;
    function dot3(a,b) { return dot(a,b)+a[2]*b[2]; }
    function dot(a,b) { return a[0]*b[0]+a[1]*b[1]; }
    function rotate(v,c,s) { return [v[0]*c-v[1]*s,v[0]*s+v[1]*c]; }
    function shape(n,x,y,w,h,r,a,layer,mask,way) {
        var c=Math.cos(a),s=Math.sin(a);
        return {owner:n,x:x,y:y,w:w,h:h,r:r,u:[c,s],v:[-s,c],
            ex:Math.abs(c)*w+Math.abs(s)*h+r,ey:Math.abs(s)*w+Math.abs(c)*h+r,
            layer:layer,mask:mask,way:way};
    }
    // Caminho curto para corpos na raiz com uma só forma. Comparar também
    // componentes dos vetores, pois GDScript pode escrever position.x no lugar.
    function unchanged(n) {
        var parent=n.$parent,s=n.$single,ch;
        if (!s || !parent || parent.$parent || parent.rotation || parent.position &&
                (parent.position[0] || parent.position[1])) return false;
        ch=s.source;
        return n.position[0]===n.$world[0] && n.position[1]===n.$world[1] &&
            (n.rotation||0)===n.$angle && n.collision_layer===s.layer && n.collision_mask===s.mask &&
            !ch.disabled && ch.position[0]===s.px && ch.position[1]===s.py && ch.rotation===s.rot &&
            ch.one_way_collision===s.way;
    }
    function sync(n) {
        if (unchanged(n)) return;
        var t=transform(n),p=t[0],angle=t[1],i,ch,v;
        var list=n.$shapes||[],count=0,children=n.$ownerColliders||n.children;
        // Plataformas e mapas geralmente ficam parados. Reaproveitar os eixos
        // sem perder alterações por script, animação ou troca de máscara.
        var moved=!n.$world || n.$world[0]!==p[0] || n.$world[1]!==p[1] || n.$angle!==angle;
        if (n.tile_boxes) {
            if (!moved) return;
            list=[];
            for (i=0;i<n.tile_boxes.length;i++) {
                var b=n.tile_boxes[i];
                list.push(shape(n,p[0]+b[0]+b[2]/2,p[1]+b[1]+b[3]/2,b[2]/2,b[3]/2,0,0,b[4],b[5],b[6]));
            }
            count=list.length;
        } else for (i=0;i<children.length;i++) {
            ch=children[i];
            if (ch.type!=="CollisionShape2D" || ch.disabled || ch.separation) continue;
            var old=list[count];
            if (!moved && old && old.source===ch && old.px===ch.position[0] && old.py===ch.position[1] &&
                old.rot===ch.rotation && old.layer===n.collision_layer && old.mask===n.collision_mask &&
                old.way===ch.one_way_collision) {
                count++;
                continue;
            }
            v=angle?rotate(ch.position,Math.cos(angle),Math.sin(angle)):ch.position;
            var item=shape(n,p[0]+v[0],p[1]+v[1],ch.box?ch.box[0]:0,ch.box?ch.box[1]:0,ch.radius||0,
                angle+(ch.rotation||0),n.collision_layer,n.collision_mask,ch.one_way_collision);
            if(ch.boundary) {
                var normal=ch.shape.normal,theta=angle+(ch.rotation||0)+Math.atan2(normal[0],-normal[1]);
                var depth=1638000,offset=ch.shape.distance-depth;
                item=shape(n,item.x+Math.sin(theta)*offset,item.y-Math.cos(theta)*offset,
                    3276700,depth,0,theta,n.collision_layer,n.collision_mask,false);
            }
            item.source=ch; item.index=ch.$index===undefined?count:ch.$index;
            if(item.way && ch.one_way_collision_direction) {
                var theta2=angle+(ch.rotation||0);
                item.direction=rotate(unit(ch.one_way_collision_direction),Math.cos(theta2),Math.sin(theta2));
            }
            item.px=ch.position[0];
            item.py=ch.position[1];
            item.rot=ch.rotation;
            list[count++]=item;
        }
        list.length=count;
        n.$single=count===1 && !n.tile_boxes && n.$shapeCount===1?list[0]:null;
        var x0=Infinity,x1=-Infinity,y0=Infinity,y1=-Infinity;
        for (i=0;i<count;i++) {
            var q=list[i];
            q.left=q.x-q.ex; q.right=q.x+q.ex;
            q.top=q.y-q.ey; q.bottom=q.y+q.ey;
            if (q.left<x0) x0=q.left;
            if (q.top<y0) y0=q.top;
            if (q.right>x1) x1=q.right;
            if (q.bottom>y1) y1=q.bottom;
        }
        n.$left=x0; n.$top=y0; n.$right=x1; n.$bottom=y1;
        n.$shapes=list;
        n.$world=p;
        n.$angle=angle;
        n.$mask=n.collision_mask; n.$layer=n.collision_layer;
    }
    function register(n) {
        if (n.type==="Area2D") {
            areas.push(n);
            n.$overlap=[];
        } else if (n.type==="CharacterBody2D" || n.type==="StaticBody2D" || n.type==="AnimatableBody2D" || n.type==="RigidBody2D" || n.type==="PhysicalBone2D" || n.tile_boxes) {
            bodies.push(n);
        } else return;
        n.$shapeCount=0;
        for (var i=0;i<n.children.length;i++)
            if (n.children[i].type==="CollisionShape2D") n.$shapeCount++;
        n.$single=null;
        sync(n);
    }
    function unregister(n) {
        var list=n.type==="Area2D"?areas:bodies;
        var i=list.indexOf(n);
        if (i<0) return;
        list.splice(i,1);
        for (i=0;i<areas.length;i++) {
            var a=areas[i],idx=a.$overlap.indexOf(n);
            if (idx>=0) {
                a.$overlap.splice(idx,1);
                emit(a,n.type==="Area2D"?"area_exited":"body_exited",[n]);
            }
        }
    }
    function extent(b,axis) {
        return b.w*Math.abs(dot(b.u,axis))+b.h*Math.abs(dot(b.v,axis));
    }
    // SAT contínuo: intervalo em que as projeções nos quatro eixos se cruzam.
    function boxes(a,b,motion) {
        // Transitório vertical puro sobre células sem rotação. Os eixos
        // horizontais já foram filtrados pelo volume varrido.
        if (!motion[0] && motion[1] && !a.u[1] && !b.u[1]) {
            if (a.right<=b.left || a.left>=b.right) return null;
            if (a.bottom<=b.top && motion[1]>0)
                return a.bottom+motion[1]>=b.top?{t:(b.top-a.bottom)/motion[1],normal:[0,-1],depth:0}:null;
            if (a.top>=b.bottom && motion[1]<0)
                return a.top+motion[1]<=b.bottom?{t:(b.bottom-a.top)/motion[1],normal:[0,1],depth:0}:null;
        }
        var d=[a.x-b.x,a.y-b.y],axes=[a.u,a.v,b.u,b.v];
        var enter=-Infinity,exit=Infinity,normal=null,depth=Infinity,push;
        for (var i=0;i<4;i++) {
            var axis=axes[i],radius=extent(a,axis)+extent(b,axis);
            var x=dot(d,axis),speed=dot(motion,axis),pen=radius-Math.abs(x);
            if (pen<depth) { depth=pen; push=gdMul(axis,x<0?-1:1); }
            if (Math.abs(speed)<EPS) {
                if (pen<=EPS) return null;
                continue;
            }
            var t=-x/speed,dt=radius/Math.abs(speed);
            if (t-dt>enter) {
                enter=t-dt;
                normal=gdMul(axis,speed<0?1:-1);
            }
            exit=Math.min(exit,t+dt);
            if (exit<enter || exit<=0 || enter>1) return null;
        }
        if (depth>EPS) return {t:0,normal:push,depth:depth};
        if (enter < -EPS || !normal) return null;
        return {t:Math.max(0,enter),normal:normal,depth:0};
    }
    // Raio contra um retângulo dilatado por um disco. Testar as quatro
    // quinas circulares evita falsos contatos com a caixa envolvente.
    function rounded(circle,rect,motion) {
        var d=[circle.x-rect.x,circle.y-rect.y],r=circle.r+rect.r;
        var x=dot(d,rect.u),y=dot(d,rect.v),dx=dot(motion,rect.u),dy=dot(motion,rect.v);
        var w=rect.w,h=rect.h,px=x-Math.min(w,Math.max(-w,x)),py=y-Math.min(h,Math.max(-h,y));
        var len=Math.sqrt(px*px+py*py),best=null;
        function result(t,nx,ny,depth) {
            return {t:t,normal:rotate([nx,ny],rect.u[0],rect.u[1]),depth:depth};
        }
        if (len<r-EPS) {
            if (len>EPS) return result(0,px/len,py/len,r-len);
            if (w-Math.abs(x)<h-Math.abs(y)) return result(0,x<0?-1:1,0,r+w-Math.abs(x));
            return result(0,0,y<0?-1:1,r+h-Math.abs(y));
        }
        var vv=dx*dx+dy*dy;
        if (vv<EPS*EPS) return null;
        var i,j,t;
        for (i=-1;i<=1;i+=2) {
            if (dx*i<0) {
                t=(i*(w+r)-x)/dx;
                if (t>=-EPS && t<=1 && Math.abs(y+t*dy)<=h) best=result(Math.max(t,0),i,0,0);
            }
            if (dy*i<0) {
                t=(i*(h+r)-y)/dy;
                if (t>=-EPS && t<=1 && Math.abs(x+t*dx)<=w && (!best || t<best.t)) best=result(Math.max(t,0),0,i,0);
            }
            for (j=-1;j<=1;j+=2) {
                var vx=x-i*w,vy=y-j*h,proj=vx*dx+vy*dy,disc=proj*proj-vv*(vx*vx+vy*vy-r*r);
                if (disc<=0 || proj>=0) continue;
                t=(-proj-Math.sqrt(disc))/vv;
                if (t>=-EPS && t<=1 && (!best || t<best.t) && (vx+dx*t)*i>=-EPS && (vy+dy*t)*j>=-EPS)
                    best=result(Math.max(0,t),(vx+dx*t)/r,(vy+dy*t)/r,0);
            }
        }
        return best;
    }
    function sweep(a,b,m) {
        if (a.r) return rounded(a,b,m);
        if (!b.r) return boxes(a,b,m);
        var hit=rounded(b,a,gdMul(m,-1));
        if (hit) hit.normal=gdMul(hit.normal,-1);
        return hit;
    }
    function touches(a,b) {
        if (a.$right<=b.$left || a.$left>=b.$right || a.$bottom<=b.$top || a.$top>=b.$bottom) return false;
        var x,y;
        for (var i=0;i<a.$shapes.length;i++) {
            x=a.$shapes[i];
            for (var j=0;j<b.$shapes.length;j++) {
                y=b.$shapes[j];
                if (!(x.mask & y.layer) || x.right<=y.left || x.left>=y.right ||
                    x.bottom<=y.top || x.top>=y.bottom) continue;
                if ((!x.r && !y.r && !x.u[1] && !y.u[1]) || sweep(x,y,[0,0])) return true;
            }
        }
        return false;
    }
    function monitor(a) {
        var list=[],prev=a.$overlap,i,b;
        if (a.monitoring) {
            for (i=0;i<areas.length;i++) {
                b=areas[i];
                if (a!==b && b.monitorable && touches(a,b)) list.push(b);
            }
            for (i=0;i<bodies.length;i++) if (touches(a,bodies[i])) list.push(bodies[i]);
        }
        a.$overlap=list;
        var changed=prev.length!==list.length;
        for (i=0;i<prev.length;i++) if (list.indexOf(prev[i])<0)
            emit(a,prev[i].type==="Area2D"?"area_exited":"body_exited",[prev[i]]);
        for (i=0;i<list.length;i++) if (prev.indexOf(list[i])<0) {
            changed=true;
            emit(a,list[i].type==="Area2D"?"area_entered":"body_entered",[list[i]]);
        }
        return changed;
    }
    function cast(n,m,ignore) {
        var best=null,i,j,k,a,b,c,h;
        var left=n.$left+Math.min(0,m[0]),right=n.$right+Math.max(0,m[0]);
        var top=n.$top+Math.min(0,m[1]),bottom=n.$bottom+Math.max(0,m[1]);
        for (i=0;i<bodies.length;i++) {
            b=bodies[i];
            if (b===n || b===ignore || (n.$ignore && n.$ignore.indexOf(b)>=0) ||
                (b.$ignore && b.$ignore.indexOf(n)>=0) || b.$left>right || b.$right<left ||
                b.$top>bottom || b.$bottom<top) continue;
            for (j=0;j<b.$shapes.length;j++) {
                c=b.$shapes[j];
                if (c.left>right || c.right<left || c.top>bottom || c.bottom<top) continue;
                if (!(n.collision_mask & c.layer) && !(c.mask & n.collision_layer)) continue;
                for (k=0;k<n.$shapes.length;k++) {
                    a=n.$shapes[k];
                    h=sweep(a,c,m);
                    if (!h) continue;
                    if (c.way && (dot(h.normal,c.direction||c.v)>-0.999 || dot(m,c.direction||c.v)<=0)) continue;
                    if (!best || h.t<best.t || (h.t===best.t && h.depth>best.depth)) {
                        h.body=b;
                        h.shape=a; h.remote=c.index;
                        best=h;
                    }
                }
            }
        }
        return best;
    }
    function shift(n,amount) {
        // Uma translação preserva os eixos e a orientação de todas as formas.
        var dx=amount[0],dy=amount[1],p=n.$world;
        if (!dx && !dy) return;
        if (!n.$parent || (!n.$parent.$parent && !n.$parent.rotation))
            n.position=[n.position[0]+dx,n.position[1]+dy];
        else n.global_position=[p[0]+dx,p[1]+dy];
        n.$world=[p[0]+dx,p[1]+dy];
        n.$left+=dx; n.$right+=dx; n.$top+=dy; n.$bottom+=dy;
        for (var i=0;i<n.$shapes.length;i++) {
            var s=n.$shapes[i];
            s.x+=dx; s.y+=dy;
            s.left+=dx; s.right+=dx; s.top+=dy; s.bottom+=dy;
        }
    }
    // Conservar os resultados que o script pode guardar, sem criar cinco
    // closures em cada contato. As leituras públicas devolvem cópias.
    function Contact() {}
    function colliderShape(n,index) {
        for(var i=0;i<n.children.length;i++) {
            var c=n.children[i];
            if(/^Collision(Shape|Polygon)/.test(c.type) && index--===0) return c;
        }
        return null;
    }
    Contact.prototype.get_collider=function () { return this.body; };
    Contact.prototype.get_collider_id=Contact.prototype.get_collider_rid=function(){return this.body.$rid||0;};
    Contact.prototype.get_collider_shape_index=function(){return this.remote||0;};
    Contact.prototype.get_collider_shape=function(){return colliderShape(this.body,this.remote||0);};
    Contact.prototype.get_local_shape=function(){return colliderShape(this.owner,this.local||0);};
    Contact.prototype.get_depth=function(){return this.depth||0;};
    Contact.prototype.get_collision_count=function(){return 1;};
    Contact.prototype.get_collider_velocity=function(){
        return (this.body.linear_velocity||this.body.velocity||this.body.constant_linear_velocity||gdMul(this.normal,0)).slice();
    };
    Contact.prototype.get_angle=function(up){
        var d=this.normal.length===3?dot3(this.normal,up||[0,1,0]):dot(this.normal,up||[0,-1]);
        return Math.acos(Math.max(-1,Math.min(1,d)));
    };
    Contact.prototype.get_normal=function () { return this.normal.slice(); };
    Contact.prototype.get_position=function () { return this.point.slice(); };
    Contact.prototype.get_travel=function () { return this.travel.slice(); };
    Contact.prototype.get_remainder=function () { return this.remainder.slice(); };
    function collide(n,m,test,margin,ignore) {
        var h=cast(n,m,ignore);
        if (!h) {
            if (!test) shift(n,m);
            return null;
        }
        var axis=h.normal;
        // Manter a margem nas paredes e rampas. Uma folga menor no piso
        // plano evita alternar entre queda e repouso sob gravidade fraca.
        var flat=n.up_direction && dot(n.up_direction,axis)>1-EPS;
        var gap=flat && !h.depth?Math.min(margin,0.0125):margin;
        var c=new Contact(),push=h.depth+gap;
        c.body=h.body;c.owner=n;c.local=h.shape.index;c.remote=h.remote;c.depth=h.depth;
        c.normal=axis;
        c.travel=[m[0]*h.t+axis[0]*push,m[1]*h.t+axis[1]*push];
        c.remainder=[m[0]*(1-h.t),m[1]*(1-h.t)];
        var r=extent(h.shape,axis)+h.shape.r;
        c.point=[h.shape.x+c.travel[0]-axis[0]*r,h.shape.y+c.travel[1]-axis[1]*r];
        if (!test) shift(n,c.travel);
        return c;
    }
    function project(m,normal) { return sub(m,gdMul(normal,Math.min(0,dot(m,normal)))); }
    function isFloor(n,normal) {
        return n.motion_mode===0 && dot(normal,n.up_direction)>=Math.cos(n.floor_max_angle+0.01);
    }
    function land(n,hit) {
        var other=hit.body;
        n.$floor=hit.normal;
        var falling=dot(n.velocity,n.up_direction);
        if (falling<0) n.velocity=sub(n.velocity,gdMul(n.up_direction,falling));
        n.$platform=(other.collision_layer & n.platform_floor_layers)?other:null;
        n.$anchor=other.$world;
        n.$angle0=other.$angle;
    }
    function refreshBodies() {
        var root=tree.current_scene,stable=cfg.fixed_shapes && root && !root.rotation &&
            (!root.position || !(root.position[0] || root.position[1]));
        for (var i=0;i<bodies.length;i++) {
            var b=bodies[i];
            if (stable && b.$parent===root && b.position && b.position[0]===b.$world[0] &&
                b.position[1]===b.$world[1] && (b.rotation||0)===b.$angle &&
                b.$mask===b.collision_mask && b.$layer===b.collision_layer) continue;
            sync(b);
        }
    }
    proto.get_gravity=function () {
        if(this.area_defaults) return this.gravity;
        return (this.$gravity || (this.spatial?this.body3.gravity:cfg.gravity)).slice();
    };
    proto.get_overlapping_areas=function () { return this.$overlap.filter(function (n) { return n.type==="Area2D" || n.type==="Area3D"; }); };
    proto.get_overlapping_bodies=function () { return this.$overlap.filter(function (n) { return n.type!=="Area2D" && n.type!=="Area3D"; }); };
    proto.overlaps_area=proto.overlaps_body=function (n) { return this.$overlap.indexOf(n)>=0; };
    proto.has_overlapping_areas=function () { return this.get_overlapping_areas().length>0; };
    proto.has_overlapping_bodies=function () { return this.get_overlapping_bodies().length>0; };
    ["collision_layer","collision_mask"].forEach(function (key) {
        proto["set_"+key+"_value"]=function (i,v) {
            var bit=1<<(i-1);
            this[key]=(v?this[key]|bit:this[key]&~bit)>>>0;
            if (data.$native && !data.engines) data.$native(this.$nativeId+(key==="collision_layer"?40:41),this[key]|0);
        };
        proto["get_"+key+"_value"]=function (i) { return !!(this[key] & (1<<(i-1))); };
    });
    proto.get_slide_collision_count=function () { return (this.$slides||[]).length; };
    proto.get_slide_collision=function (i) { return (this.$slides||[])[i] || null; };
    proto.get_last_slide_collision=function () { return this.get_slide_collision(this.get_slide_collision_count()-1); };
    proto.get_position_delta=function () { return this.$motion || (this.spatial?[0,0,0]:[0,0]); };
    proto.get_real_velocity=function () { return gdMul(this.get_position_delta(),1/delta); };
    proto.is_on_floor=function () { return !!this.$floor; };
    proto.is_on_wall=function () { return !!this.$wall; };
    proto.is_on_ceiling=function () { return !!this.$ceiling; };
    proto.is_on_floor_only=function () { return !!this.$floor && !this.$wall && !this.$ceiling; };
    proto.is_on_ceiling_only=function () { return !!this.$ceiling && !this.$wall && !this.$floor; };
    proto.is_on_wall_only=function () { return !!this.$wall && !this.$ceiling && !this.$floor; };
    proto.get_platform_velocity=function () { return this.$platformVelocity || (this.spatial?[0,0,0]:[0,0]); };
    proto.get_floor_angle=function (up) {
        return Math.acos(Math.min(1,Math.max(-1,this.spatial?dot3(up||[0,1,0],this.get_floor_normal()):dot(up||[0,-1],this.get_floor_normal()))));
    };
    proto.get_floor_normal=function () { return this.$floor || (this.spatial?[0,0,0]:[0,0]); };
    proto.get_wall_normal=function () { return this.$wall || (this.spatial?[0,0,0]:[0,0]); };
    proto.move_and_collide=function (motion,test,margin) {
        refreshBodies();
        return collide(this,motion,test,margin===undefined?0.08:margin);
    };
    proto.apply_floor_snap=function () {
        if(this.$floor || this.motion_mode) return;
        refreshBodies();
        var hit=collide(this,gdMul(this.up_direction,-Math.max(this.safe_margin,this.floor_snap_length)),true,this.safe_margin);
        if(hit && isFloor(this,hit.normal)) {
            shift(this,hit.travel); land(this,hit);
        }
    };
    proto.move_and_slide=function () {
        var n=this,base=n.$platform,grounded=n.$floor,up=n.up_direction;
        var motion=gdMul(n.velocity,delta),hit,normal,i;
        refreshBodies();
        var from=n.$world;
        n.$slides=[];
        n.$floor=n.$wall=n.$ceiling=n.$platform=null;
        var inherited=[0,0];
        if (valid(base) && base.$inside && (base.constant_linear_velocity || base.$angle!==n.$angle0 ||
            base.$world[0]!==n.$anchor[0] || base.$world[1]!==n.$anchor[1])) {
            var a=base.$angle-n.$angle0,rel=sub(from,n.$anchor);
            // Velocidade instantânea no ponto do personagem, incluindo a parcela angular.
            a=Math.atan2(Math.sin(a),Math.cos(a));
            var carry=gdAdd(sub(base.$world,n.$anchor),[-a*rel[1],a*rel[0]]);
            if(base.constant_linear_velocity) {
                var spin=base.constant_angular_velocity;
                carry=gdAdd(carry,gdMul(gdAdd(base.constant_linear_velocity,[-spin*rel[1],spin*rel[0]]),delta));
            }
            inherited=gdMul(carry,1/delta);
            if (dot(carry,carry)>EPS*EPS) collide(n,carry,false,n.safe_margin,base);
        }
        for (i=0;i<n.max_slides && dot(motion,motion)>EPS*EPS;i++) {
            hit=collide(n,motion,false,n.safe_margin);
            if (!hit) break;
            n.$slides.push(hit);
            normal=hit.normal;
            motion=project(hit.remainder,normal);
            if (isFloor(n,normal)) {
                land(n,hit);
                if(n.floor_constant_speed && dot(motion,motion)>EPS*EPS) {
                    var horizontal=sub(hit.remainder,gdMul(up,dot(hit.remainder,up)));
                    motion=gdMul(motion,Math.sqrt(dot(horizontal,horizontal)/dot(motion,motion)));
                }
                if (n.floor_stop_on_slope && dot(n.velocity,n.velocity)<EPS) break;
            } else {
                if (isFloor(n,gdMul(normal,-1))) {
                    n.$ceiling=normal;
                    if(n.slide_on_ceiling===false) {
                        n.velocity=sub(n.velocity,gdMul(up,Math.max(0,dot(n.velocity,up))));
                        motion=sub(hit.remainder,gdMul(up,Math.max(0,dot(hit.remainder,up))));
                        continue;
                    }
                } else {
                    n.$wall=normal;
                    if(!n.$floor && (hit.body.collision_layer & n.platform_wall_layers)) {
                        n.$platform=hit.body;n.$anchor=hit.body.$world;n.$angle0=hit.body.$angle;
                    }
                    if(n.motion_mode && -dot(hit.remainder,normal)>Math.cos(n.wall_min_slide_angle)*Math.sqrt(dot(hit.remainder,hit.remainder))) break;
                    if(!n.motion_mode && n.floor_block_on_wall && (grounded || n.$floor) &&
                        dot(motion,up)>0 && dot(n.velocity,up)<=0) break;
                }
                if (n.motion_mode!==0 || Math.abs(dot(normal,up))<EPS || n.$ceiling)
                    n.velocity=project(n.velocity,normal);
            }
        }
        if (grounded && !n.$floor && dot(n.velocity,up)<=0 && n.floor_snap_length>0) {
            hit=collide(n,gdMul(up,-n.floor_snap_length),true,n.safe_margin);
            if (hit && isFloor(n,hit.normal)) {
                shift(n,hit.travel);
                land(n,hit);
            }
        }
        n.$platformVelocity=n.$platform===base?inherited:[0,0];
        if (!n.$platform && !n.$floor && n.platform_on_leave!==2 && base) {
            // Na transição de piso para parede, carregar só a componente
            // tangente à superfície. A normal já foi resolvida pela colisão.
            if (n.$wall) inherited=sub(inherited,gdMul(n.$wall,dot(inherited,n.$wall)));
            if (n.platform_on_leave===1) inherited=project(inherited,up);
            n.velocity=gdAdd(n.velocity,inherited);
        }
        n.$motion=sub(n.$world,from);
        return n.$slides.length>0;
    };
    if (data.$native) return nativeWorld(proto,Contact);
    return {
        register:register,unregister:unregister,
        step:function () {
            if (!areas.length) return;
            refreshBodies();
            areas.forEach(sync);
            var snapshot=areas.slice(),changed=false;
            for (var i=0;i<snapshot.length;i++) if (monitor(snapshot[i])) changed=true;
            return changed;
        }
    };
}
