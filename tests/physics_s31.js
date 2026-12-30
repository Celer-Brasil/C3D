// S31 CLRN benchmark. This isolates solver + pose transfer + 2D drawing.
// 3D positions are drawn as markers, not a substitute for a rasterized scene.
(function (S) {
    "use strict";
    var handle,lines=[],w,config=require("bench"),stop=false;
    function paint(s) {
        lines.push(s);
        S.print(s);
        S.fillScreen(0);
        S.setTextDatum(0); S.setTextColor(65535); S.setTextSize(1);
        for(var i=0;i<lines.length;i++) S.drawString(lines[i],12,8+38*i,2);
    }
    function body(dim,kind,x,y,z) {
        return w.add({dim:dim,kind:kind,layer:1,mask:1,can_sleep:false,p:[x,y,z],
            shapes:[{kind:1,p:[0,0,0],half:kind?[0.46,0.46,0.46]:[32,0.5,32]}]});
    }
    // Compare Q16.16 states through the actual CLRN bridge, including the
    // two harts and guarded XespV loads on the device. Use identical ticks.
    function verifyContacts() {
        var reference=[],checks=0;
        function call(op,v) { return S.nativeCall(handle,0,op,v); }
        for(var fast=0;fast<2;fast++) {
            w.close(); call(251,fast); call(252,-1);
            body(2,0,0,0.5,0);
            body(2,1,0,-1,0);
            body(3,0,0,-0.5,0);
            var ids=[],i,k,t;
            for(i=0;i<24;i++) {
                ids.push(w.add({dim:3,kind:1,layer:1,mask:1,can_sleep:false,
                    p:[i-12,0.25+i*0.01,0],velocity:[0,-0.3,0.4],spin:[0,0.1,0],
                    shapes:[{kind:1,p:[0,0,0],half:[0.25,0.25,0.25]}]}));
            }
            for(t=1;t<=120;t++) {
                w.step(60);
                if(t%10) continue;
                for(i=0;i<ids.length;i++) {
                    call(ids[i]+102,0);
                    for(k=0;k<13;k++) {
                        var value=call(ids[i]+112+k,0);
                        if(!fast) reference.push(value);
                        else if(value!==reference[checks++])
                            throw Error("Divergencia no passo "+t+", corpo "+i+", campo "+k);
                    }
                }
                S.delay(1);
            }
            if(fast && (!call(251,-1) || !call(252,7) || !call(252,9)))
                throw Error("Verificacao requer JOB1, dois nucleos e XespV");
        }
        w.close();
        paint("Bullet OK  "+checks+" valores  worker "+call(252,7)+" contatos  SIMD "+call(252,9)+" linhas");
    }
    function run(dim,n) {
        var ids=[],signs=[],k,i,j,b,d,start,last,t,frames=0,steps=0,lag=0,cost=0,dt,missed=0;
        var loads=[],hits=0,origin=0,sign;
        w.close();
        var forks=S.nativeCall(handle,0,254,0);
        S.nativeCall(handle,0,253,config.serial?1:0);
        for(d=2;d<=3;d++) if(!dim || dim===d) {
            sign=d===2?1:-1;
            body(d,0,0,sign*0.5,0);
            for(i=0;i<n;i++) {
                b=body(d,1,(i%16)-8,-sign*(0.5+Math.floor(i/16)*1.02),0);
                ids.push(b); signs.push(sign);
            }
        }
        for(k=0;k<30;k++) { w.step(60); if(k%3===0) S.delay(1); }
        var old=[];
        S.fillScreen(0);
        start=last=S.millis();
        while(true) {
            t=S.millis(); dt=t-last; last=t; lag+=dt*60;
            if(!origin && t-start>=config.warmup) {
                origin=t;frames=0;steps=0;cost=0;lag=0;missed=0;
            }
            if(origin && t-origin>=config.duration) { while(lag>=1000) { w.step(60); steps++; lag-=1000; } break; }
            if(S.getTouches().length>=2) { stop=true; return false; }
            if(lag>8000) { missed++; lag=8000; }
            var at=S.millis();
            while(lag>=1000) { w.step(60); lag-=1000; steps++; }
            cost+=S.millis()-at;

            for(j=0;j<ids.length;j++) {
                b=ids[j];
                var x=w.read(b+16), y=w.read(b+17)*signs[j];
                if(y>1 || y< -100) throw Error("Lost body "+j+" y="+y);
                var xx=500+Math.round(x*23), yy=520+Math.round(y*23);
                if(old[j]!==xx+yy*1024) {
                    if(old[j]!==undefined) S.fillRect(old[j]&1023,old[j]>>10,18,18,0);
                    S.fillRect(xx,yy,18,18,signs[j]>0?2047:63968);
                    old[j]=xx+yy*1024;
                }
            }
            frames++;
            System.delay(1);
            if(origin) loads.push(S.millis()-t);
        }
        var elapsed=(t-origin)/1000, fps=frames/elapsed, hz=steps/elapsed;
        for(i=0;i<ids.length;i++) if(w.contacts(ids[i]).length) hits++;
        loads.sort(function(a,b){return a-b;});
        var p95=loads[Math.floor(loads.length*0.95)];
        paint((dim?dim+"D":"Mix")+" "+n+"   "+hz.toFixed(1)+" Hz   "+fps.toFixed(1)+" loops/s   "+
            (cost/steps).toFixed(2)+" ms   "+p95+"   "+hits+"/"+ids.length+"   "+Math.ceil(w.peak()/1024)+"K  jobs "+(S.nativeCall(handle,0,254,0)-forks));
        return !missed && hz>=59.5 && fps>=30 && hits===ids.length;
    }
    S.keepAwake(true); S.setNativeCanvas(true);
    try {
        handle=S.nativeLoad(S.appDir()+"/world.bin",4);
        if(handle<1) throw Error("nativeLoad "+handle);
        w=require("bridge")(function(op,v){return S.nativeCall(handle,0,op,v);});
        if(config.verifyContacts) verifyContacts();
        else paint("C3D    passos/s    loops/s    ms/passo    p95    contatos    pico");
        for(var m=0;m<config.modes.length && !stop;m++) {
            for(var n=config.min;n<=config.max && !stop;n*=2) {
                if(!run(config.modes[m],n)) break;
            }
        }
        w.close();
        paint("Fim. Dois toques para sair.");
    } catch(err) { paint(String(err.stack||err)); }
    if(handle>0) S.nativeFree(handle);
    while(!stop && S.getTouches().length<2) S.delay(100);
    S.keepAwake(false); S.exitApp();
})(System);
