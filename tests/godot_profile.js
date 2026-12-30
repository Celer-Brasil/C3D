        var cfg=/*CONFIG*/{},perf=data.$perf={},i,j,start,frame,stamp,dt;
        var fields=["total","clear","physics","areas","motion","sync","idle","draw","delay","steps"];
        var samples=[],lines=[];
        tree=require("tree")(data,{get:function (k,v) { return v; },set:function () { return true; }});
        dt=data.physics2d?Math.min(cfg.steps,data.physics2d.steps)/data.physics2d.ticks:1/60;
        if (cfg.click) {
            tree.step(dt,cfg.click);
            tree.step(dt,null);
        }
        last=S.millis();
        for (i=-6;i<cfg.frames;i++) {
            if (i===-6 || !i) {
                for (j=0;j<fields.length;j++) perf[fields[j]]=0;
                start=S.millis();
            }
            frame=S.millis();
            points=S.getTouches();
            if (points.length>1) break;
            controls=data.touch?view.controls(points):null;
            stamp=S.millis();
            if (cfg.realtime) {
                dt=Math.min(200,(stamp-last)>>>0)/1000;
                last=stamp;
            }
            view.clear(controls && controls.buttons);
            perf.clear+=S.millis()-stamp;
            tree.step(dt,null,view.draw,null,controls && controls.buttons);
            stamp=S.millis();
            var pause=view.finish();
            perf.draw+=S.millis()-stamp;
            stamp=S.millis();
            S.delay(pause||1);
            perf.delay+=S.millis()-stamp;
            if (i>=0) samples.push(S.millis()-frame);
        }
        perf.total=S.millis()-start;
        if (i===cfg.frames) {
            samples.sort(function (a,b) { return a-b; });
            lines.push(data.name+" / "+i+(cfg.realtime?" RT":" frames"));
            lines.push("p50 "+samples[Math.floor(i/2)]+" ms   p95 "+samples[Math.floor(i*0.95)]+" ms");
            for (j=0;j<fields.length;j++)
                lines.push(fields[j]+"  "+(perf[fields[j]]/i).toFixed(2)+(fields[j]==="steps"?"":" ms"));
            S.print(lines.join(" / "));
            S.fillScreen(0);
            S.setTextSize(2);
            S.setTextDatum(0);
            S.setTextColor(0xffff);
            for (i=0;i<lines.length;i++) S.drawString(lines[i],32,12+i*48,2);
            while (S.getTouches().length<2) S.delay(100);
        }
