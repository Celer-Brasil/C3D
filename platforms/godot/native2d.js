// Backend CLRN para cenas de geometria fixa. O script continua no Duktape.
// No passo normal só mudam as poses animadas e a velocidade do personagem.
function nativeWorld(proto,Contact) {
    var call=data.$native,all=[],areas=[],moving=[];
    if (call(0,data.physics2d.ticks)!==1) throw Error("Falha ao iniciar a física CLRN");
    function q(v) {
        if (!(v>=-32768 && v<32768)) throw Error("Valor da física fora do intervalo Q16.16");
        return Math.round(v*65536);
    }
    function vector(base,index) {
        return [(call(base,index)|0)/65536,(call(base+1,index)|0)/65536];
    }
    function rotation(base,angle) {
        call(base+14,Math.round((angle%(Math.PI*2))*1048576));
        call(base+15,Math.round(Math.cos(angle)*1073741824));
        call(base+16,Math.round(Math.sin(angle)*1073741824));
    }
    function position(n) {
        var base=n.$nativeId,p=n.position;
        if (n.$nx!==p[0] || n.$ny!==p[1]) {
            call(base+12,q(p[0]));
            call(base+13,q(p[1]));
            n.$nx=p[0]; n.$ny=p[1];
        }
    }
    function shape(base,x,y,w,h,r,a,layer,mask,way) {
        if (call(base+2,way?1:0)!==1) throw Error("Limite de formas CLRN");
        call(base+3,q(x));call(base+4,q(y));
        call(base+5,q(w));call(base+6,q(h));call(base+7,q(r));
        call(base+8,Math.round(Math.cos(a)*1073741824));
        call(base+9,Math.round(Math.sin(a)*1073741824));
        call(base+10,layer|0);call(base+11,mask|0);
    }
    function register(n) {
        var area=n.type==="Area2D",actor=n.type==="CharacterBody2D";
        if (!area && !actor && n.type!=="StaticBody2D" && !n.tile_boxes) return;
        var base=n.$nativeId=all.length*256,i,c;
        all.push(n);
        var flags=(area?1:0)|(n.monitorable?2:0)|(n.motion_mode===0?4:0)|
            (n.floor_stop_on_slope?8:0)|(n.platform_on_leave<<4)|(n.max_slides<<8);
        if (call(base+1,flags)!==1) throw Error("Limite de corpos CLRN");
        if (area) { areas.push(n); n.$overlap=[]; n.$bits=0; }
        if (actor) {
            call(base+17,q(n.safe_margin));call(base+18,q(n.floor_snap_length));
            call(base+19,Math.round(Math.cos(n.floor_max_angle+0.01)*1073741824));
            call(base+20,q(n.up_direction[0]));call(base+21,q(n.up_direction[1]));
            call(base+22,n.platform_floor_layers|0);
            if (n.script) moving.push(n);
        }
        if (n.tile_boxes) {
            for (i=0;i<n.tile_boxes.length;i++) {
                c=n.tile_boxes[i];
                shape(base,c[0]+c[2]/2,c[1]+c[3]/2,c[2]/2,c[3]/2,0,0,c[4],c[5],c[6]);
            }
        } else for (i=0;i<n.children.length;i++) {
            c=n.children[i];
            if (c.type==="CollisionShape2D" && !c.disabled)
                shape(base,c.position[0],c.position[1],c.box?c.box[0]:0,c.box?c.box[1]:0,
                    c.radius||0,c.rotation||0,n.collision_layer,n.collision_mask,c.one_way_collision);
        }
        rotation(base,n.rotation||0);position(n);
    }
    function contact(n,index) {
        var c=new Contact(),base=n.$nativeId;
        c.body=all[call(base+42,index)];
        c.normal=vector(base+44,index);
        c.travel=vector(base+46,index);
        c.remainder=vector(base+48,index);
        c.point=vector(base+50,index);
        return c;
    }
    function update(n) {
        var p=n.position=vector(n.$nativeId+26,0);
        n.$nx=p[0];n.$ny=p[1];
    }
    proto.move_and_slide=function () {
        var n=this,base=n.$nativeId,from=n.position;
        position(n);
        call(base+24,q(n.velocity[0]));
        var status=call(base+25,q(n.velocity[1]));
        update(n);
        n.velocity=vector(base+28,0);
        n.$motion=sub(n.position,from);
        n.$floor=!!(status&16);n.$wall=!!(status&32);n.$ceiling=!!(status&64);
        n.$slideCount=status&15;
        return !!n.$slideCount;
    };
    proto.get_floor_normal=function () { return vector(this.$nativeId+30,0); };
    proto.get_wall_normal=function () { return vector(this.$nativeId+32,0); };
    proto.get_platform_velocity=function () { return vector(this.$nativeId+34,0); };
    proto.get_slide_collision_count=function () { return this.$slideCount||0; };
    proto.get_slide_collision=function (i) { return i>=0 && i<this.$slideCount?contact(this,i):null; };
    proto.move_and_collide=function (motion,test,margin) {
        var base=this.$nativeId;
        position(this);
        call(base+36,q(motion[0]));call(base+37,q(motion[1]));
        call(base+38,q(margin===undefined?0.08:margin));
        var hit=call(base+39,test?1:0);
        if (!test) update(this);
        return hit?contact(this,-1):null;
    };
    function monitor(a) {
        var bits=a.monitoring?call(a.$nativeId+23,0):0;
        if (bits===a.$bits) return false;
        var old=a.$bits,list=[],i,n;
        a.$bits=bits;
        // A mesma ordem de notificação do backend JS, áreas antes de corpos.
        for (var kind=0;kind<2;kind++) for (i=0;i<all.length;i++) {
            n=all[i];
            if ((bits&(1<<i)) && (n.type==="Area2D")===(kind===0)) list.push(n);
        }
        var prev=a.$overlap;
        a.$overlap=list;
        for (i=0;i<prev.length;i++) if (!(bits&(1<<(prev[i].$nativeId>>8))))
            emit(a,prev[i].type==="Area2D"?"area_exited":"body_exited",[prev[i]]);
        for (i=0;i<list.length;i++) if (!(old&(1<<(list[i].$nativeId>>8))))
            emit(a,list[i].type==="Area2D"?"area_entered":"body_entered",[list[i]]);
        return true;
    }
    return {
        register:register,
        unregister:function () {},
        animated:function (n,key) {
            if (n.$nativeId===undefined) return;
            if (key==="rotation") rotation(n.$nativeId,n.rotation);
            if (key==="position") position(n);
        },
        step:function () {
            if (!areas.length) return false;
            var i,changed=false;
            for (i=0;i<moving.length;i++) position(moving[i]);
            for (i=0;i<areas.length;i++) if (monitor(areas[i])) changed=true;
            return changed;
        }
    };
}
