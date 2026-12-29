    // NavigationMesh plana. A malha ja reserva a largura do corpo.
    // Eixos de separacao do segmento e da caixa. Tangenciar a borda e permitido.
    function navLine(map,x,y,u,v) {
        var dx=u-x, dy=v-y, ax=Math.abs(dx), ay=Math.abs(dy);
        for (var i=0;i<map.walls.length;i++) {
            var q=map.walls[i], l=q[0]+.001, t=q[1]+.001, r=q[2]-.001, b=q[3]-.001;
            if ((x<l && u<l) || (x>r && u>r) || (y<t && v<t) || (y>b && v>b)) continue;
            if (Math.abs((l+r-2*x)*dy-(t+b-2*y)*dx) <= (r-l)*ay+(b-t)*ax) return false;
        }
        return true;
    }

    // Um ator pode encostar na parede durante o combate e sair da margem da malha.
    function navProject(map,x,y,p) {
        var bounds=map.bounds;
        x=Math.max(bounds[0],Math.min(bounds[1],x));
        y=Math.max(bounds[0],Math.min(bounds[2],y));
        if (!navLine(map,x,y,x,y)) {
            var best=1e9, bx=x, by=y;
            for (var i=0;i<map.walls.length;i++) {
                var q=map.walls[i];
                for (var j=0;j<4;j++) {
                    var a=j%2 ? Math.max(q[0],Math.min(x,q[2])) : q[j];
                    var b=j%2 ? q[j] : Math.max(q[1],Math.min(y,q[3]));
                    var d=(x-a)*(x-a)+(y-b)*(y-b);
                    if (d<best && a>=bounds[0] && a<=bounds[1] && b>=bounds[0] && b<=bounds[2] && navLine(map,a,b,a,b)) {
                        bx=a; by=b; best=d;
                    }
                }
            }
            x=bx; y=by;
        }
        p[0]=x; p[1]=y;
    }

    // O blob opcional resolve ate 32 segmentos de uma vez. O editor e o
    // replay podem usar a mesma malha com o teste de visada ES5.
    function navPoint(x,y) {
        return (Math.round(x*1000)&65535) | (Math.round(y*1000)<<16);
    }

    function navPrepare(map,h) {
        if (!map || !map.corners.length || System.nativeCall(h,1,21,0)!==32) return;
        var i, q;
        if (map.bounds[1]>32 || map.bounds[2]>32 ||
            !System.nativeCall(h,0,70|(map.walls.length<<8),map.corners.length)) return;
        for (i=0;i<map.walls.length;i++) {
            q=map.walls[i];
            System.nativeCall(h,0,71|(i<<8),navPoint(q[0],q[1]));
            System.nativeCall(h,0,72|(i<<8),navPoint(q[2],q[3]));
        }
        for (i=0;i<map.corners.length;i++) {
            q=map.corners[i];
            System.nativeCall(h,0,73|(i<<8),navPoint(q[0],q[1]));
        }
        map.handle=h;
    }

    function navMask(map,x,y) {
        if (map.handle) return System.nativeCall(map.handle,1,22,navPoint(x,y));
        var bits=0;
        for (var i=0;i<map.corners.length;i++) {
            var p=map.corners[i];
            if (navLine(map,x,y,p[0],p[1])) bits|=1<<i;
        }
        return bits;
    }

    function navNext(map,agent,x,y,tx,ty) {
        var dx=tx-agent.tx, dy=ty-agent.ty;
        if (dx*dx+dy*dy<=.09) {
            if (!agent.turn) return;
            dx=x-agent.x; dy=y-agent.y;
            if (dx*dx+dy*dy>map.reach*map.reach) return;
            // Continuar a partir da esquina exata, sem voltar a escolhe-la.
            x=agent.x; y=agent.y;
        }
        agent.tx=tx; agent.ty=ty; agent.turn=false; agent.blocked=false;
        var tmp=agent.cost;
        if (navLine(map,x,y,tx,ty)) return;
        navProject(map,x,y,tmp); x=tmp[0]; y=tmp[1];
        navProject(map,tx,ty,tmp); tx=tmp[0]; ty=tmp[1];
        if (navLine(map,x,y,tx,ty)) return;
        var points=map.corners, n=points.length, best=1e9, i, j, point;
        var from=navMask(map,x,y), to=navMask(map,tx,ty);
        for (j=0;j<n;j++) {
            if (!(to & (1<<j))) { tmp[j]=-1; continue; }
            point=points[j]; dx=tx-point[0]; dy=ty-point[1];
            tmp[j]=Math.sqrt(dx*dx+dy*dy)*1000;
        }
        for (i=0;i<n;i++) {
            if (!(from & (1<<i))) continue;
            point=points[i]; dx=x-point[0]; dy=y-point[1];
            var distance=Math.sqrt(dx*dx+dy*dy)*1000;
            if (distance<1 || distance>=best) continue;
            for (j=0;j<n;j++) {
                var path=map.cost[i*n+j];
                if (path<0 || tmp[j]<0) continue;
                var total=distance+path+tmp[j];
                if (total<best) {
                    best=total; agent.x=point[0]; agent.y=point[1]; agent.turn=true;
                }
            }
        }
        agent.blocked=!agent.turn;
    }
