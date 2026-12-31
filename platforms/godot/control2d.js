// Controles e retângulos em coordenadas lógicas. As dimensões iniciais,
// o tema e os mínimos intrínsecos vêm do processo de importação do Godot.
function rect2(x,y,w,h) {
    if (Array.isArray(x)) { w=y[0]; h=y[1]; y=x[1]; x=x[0]; }
    var box=Object.create(rectMethods);
    box.position=[x||0,y||0]; box.size=[w||0,h||0];
    return box;
}
var rectMethods={
    get end() { return gdAdd(this.position,this.size); },
    get_center:function () { return gdAdd(this.position,gdMul(this.size,0.5)); },
    get_area:function () { return this.size[0]*this.size[1]; },
    has_area:function () { return this.size[0]>0 && this.size[1]>0; },
    has_point:function (p) { return gdInside(this.position[0],this.position[1],this.size[0],this.size[1],p); },
    intersects:function (b,borders) {
        var a0=this.position,b0=b.position,a1=this.end,b1=b.end;
        return borders?a0[0]<=b1[0] && a0[1]<=b1[1] && b0[0]<=a1[0] && b0[1]<=a1[1]:
            a0[0]<b1[0] && a0[1]<b1[1] && b0[0]<a1[0] && b0[1]<a1[1];
    }
};
function controlMethods(proto) {
    proto.get_position=function () { return this.position.slice(); };
    proto.set_position=function (v) { this.position=v.slice(); };
    proto.get_global_position=function () { return this.global_position; };
    proto.set_global_position=function (v) { this.global_position=v; };
    proto.get_rect=function () { return rect2(this.position,this.size); };
    proto.get_global_rect=function () { return rect2(this.global_position,this.size); };
    proto.get_size=function () { return this.size.slice(); };
    proto.set_size=function (v) {
        var min=this.get_combined_minimum_size();
        this.size=[Math.max(v[0],min[0]),Math.max(v[1],min[1])];
    };
    proto.get_minimum_size=function () { return (this.minimum || [0,0]).slice(); };
    proto.get_custom_minimum_size=function () { return this.custom_minimum_size.slice(); };
    proto.set_custom_minimum_size=function (v) { this.custom_minimum_size=v.slice(); };
    proto.get_combined_minimum_size=function () {
        var a=this.minimum || [0,0],b=this.custom_minimum_size || [0,0];
        return [Math.max(a[0],b[0]),Math.max(a[1],b[1])];
    };
    proto.is_visible=function () { return this.visible!==false; };
    proto.is_visible_in_tree=function () {
        if (!this.$inside) return false;
        for (var n=this;n;n=n.$parent) if (n.visible===false) return false;
        return true;
    };
    proto.set_visible=function (v) { this.visible=!!v; };
    proto.get_text=function () { return this.text; };
    proto.set_text=function (s) { this.text=s; };
    proto.is_disabled=function () { return !!this.disabled; };
    proto.set_disabled=function (v) { this.disabled=!!v; };
    function buttonChanged(n) {
        // Texturas por estado ou estilos do tema: o botão precisa repintar ao mudar.
        if (data.buttonTextures && n.type==="TextureButton") invalidate(n);
        if (n.styles || n.icon_states) invalidate(n);
    }
    // A S31 so envia a posicao com o dedo pousado: sem mouse, nunca ha hover,
    // como um BaseButton sob InputEventScreenTouch no Godot.
    proto.is_hovered=function () { return false; };
    proto.get_draw_mode=function () {
        if (this.disabled) return 3;
        if (this.$pressing && this.action_mode===1 && this.toggle_mode) return this.$pressedState?0:1;
        if (this.button_pressed) return this.toggle_mode && hover===this?4:1;
        return hover===this?2:0;
    };
    proto.is_pressed=function () { return !!this.button_pressed; };
    proto.set_pressed=function (v) { this.button_pressed=v; };
    proto.set_pressed_no_signal=function (v) {
        if (this.toggle_mode && this.$pressedState!==!!v) {
            this.$pressedState=!!v;
            buttonChanged(this);
        }
    };
    Object.defineProperty(proto,"button_pressed",{
        get:function () { return this.toggle_mode?!!this.$pressedState:!!this.$pressing; },
        set:function (v) {
            if (!this.$inside) { this.$pressedState=v; return; }
            if (!this.toggle_mode || !!v===this.$pressedState) return;
            this.$pressedState=!!v;
            buttonChanged(this);
            emit(this,"toggled",[!!v]);
        }
    });
    function rangeValue(n,v,silent) {
        if ((n.type==="HSlider" || n.type==="ProgressBar" || n.type==="TextureProgressBar") && n.$inside) {
            if (n.step>0) v=n.min_value+Math.round((v-n.min_value)/n.step)*n.step;
            v=Math.max(n.min_value,Math.min(n.max_value,v));
            if (v===n.$rangeValue) return;
            n.$rangeValue=v;
            if (data.retained) invalidate(n);
            if (!silent) emit(n,"value_changed",[v]);
        } else n.$rangeValue=v;
    }
    Object.defineProperty(proto,"value",{
        get:function () { return this.$rangeValue; },
        set:function (v) { rangeValue(this,v,false); }
    });
    proto.set_value_no_signal=function (v) { rangeValue(this,v,true); };
    proto.set_value=function (v) { this.value=v; };
    proto.get_value=function () { return this.value; };
    proto.set_columns=function (v) { this.columns=v; };
    proto.get_columns=function () { return this.columns; };
    proto.queue_sort=function () { queueGrid(this); };
}

var pendingGrids=[];
function queueGrid(n) {
    if (n && n.type==="GridContainer" && !n.$sorting && !n.$queued) {
        n.$queued=true;
        pendingGrids.push(n);
    }
}
// Distribuir primeiro as faixas fixas. Uma faixa expansível nunca pode
// ficar menor que o maior mínimo dos controles que a ocupam.
function distribute(sizes,expand,available,gap) {
    var i,count=0,remaining=available-gap*(sizes.length-1),changed=true;
    for (i=0;i<sizes.length;i++) {
        if (expand[i]) count++;
        else remaining-=sizes[i];
    }
    while (changed && count) {
        changed=false;
        for (i=0;i<sizes.length;i++) if (expand[i] && sizes[i]*count>remaining) {
            remaining-=sizes[i]; count--; expand[i]=false; changed=true;
        }
    }
    if (!count) return;
    var share=Math.floor(remaining/count),extra=Math.floor(remaining)-share*count;
    for (i=0;i<sizes.length;i++) if (expand[i]) sizes[i]=share+(extra-- > 0?1:0);
}
function sortGrid(grid) {
    var cells=[],widths=[],heights=[],ex=[],ey=[],i,n,col,row;
    var cols=Math.max(1,Math.floor(grid.columns)),gap=grid.grid_gap;
    for (i=0;i<grid.children.length;i++) {
        n=grid.children[i];
        if (n.visible===false || !n.size) continue;
        col=cells.length%cols; row=Math.floor(cells.length/cols);
        var min=n.get_combined_minimum_size();
        widths[col]=Math.max(widths[col]||0,min[0]);
        heights[row]=Math.max(heights[row]||0,min[1]);
        if (n.size_flags_horizontal&2) ex[col]=true;
        if (n.size_flags_vertical&2) ey[row]=true;
        cells.push([n,min]);
    }
    var mw=0,mh=0;
    for (i=0;i<widths.length;i++) mw+=widths[i]+(i?gap[0]:0);
    for (i=0;i<heights.length;i++) mh+=heights[i]+(i?gap[1]:0);
    grid.minimum=[mw,mh];
    grid.set_size(grid.size);
    distribute(widths,ex,grid.size[0],gap[0]);
    distribute(heights,ey,grid.size[1],gap[1]);
    var x=0,y=0;
    for (i=0;i<cells.length;i++) {
        col=i%cols; row=Math.floor(i/cols);
        if (!col && i) { x=0; y+=heights[row-1]+gap[1]; }
        n=cells[i][0];
        var fx=n.size_flags_horizontal,fy=n.size_flags_vertical;
        var w=fx&1?widths[col]:cells[i][1][0],h=fy&1?heights[row]:cells[i][1][1];
        var dx=widths[col]-w,dy=heights[row]-h;
        n.position=[x+(fx&8?dx:fx&4?Math.floor(dx/2):0),y+(fy&8?dy:fy&4?Math.floor(dy/2):0)];
        n.size=[w,h];
        x+=widths[col]+gap[0];
    }
}
function flushGrids() {
    while (pendingGrids.length) {
        var n=pendingGrids.shift();
        n.$queued=false;
        if (!n.$inside) continue;
        n.$sorting=true;
        sortGrid(n);
        n.$sorting=false;
    }
}
