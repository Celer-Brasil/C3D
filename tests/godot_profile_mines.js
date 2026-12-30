        // Isolar os custos de cada operação. A semente só se aplica a este ensaio.
        var perf=data.$perf={},i,lines=[],seed=59;
        data.$random=function () { seed=seed*16807%2147483647; return seed/2147483647; };
        var started=S.millis();
        tree=require("tree")(data,{get:function (k,v) { return v; },set:function () { return true; }});
        lines.push("Mines / init "+(S.millis()-started)+" ms");
        lines.push("teste    total / desenho / espera (ms)");
        function trialPoint(name,count,p,dt) {
            var start=S.millis(),delay=0,t;
            perf.draw=0;
            for (var j=0;j<count;j++) {
                if (S.getTouches().length>1) throw Error("Ensaio interrompido");
                t=S.millis();
                view.clear();
                perf.draw+=S.millis()-t;
                tree.step(dt,p,view.draw);
                t=S.millis();
                var pause=view.finish();
                perf.draw+=S.millis()-t;
                t=S.millis();
                S.delay(pause||1);
                delay+=S.millis()-t;
            }
            var total=S.millis()-start;
            if (name) lines.push(name+"  "+(total/count).toFixed(1)+" / "+
                (perf.draw/count).toFixed(1)+" / "+(delay/count).toFixed(1));
        }
        trialPoint("easy",1,null,0);
        trialPoint("",1,[120,728],0.02);
        var config=/*CONFIG*/{};
        if (config.canvas) {
            lines.pop();
            lines.push("arvore / toque / copia / qtd");
            for (var k=0;k<4;k++) {
                if (k) trialPoint("",1,[120,728],0.02);
                perf.visit=perf.index=perf.record=perf.copy=perf.copies=0;
                trialPoint("hard",1,null,0.02);
                if (tree.current_scene.grid.length!==288) throw Error("Grade incorreta");
                lines.push((perf.visit-perf.record)+" / "+perf.index+" / "+perf.copy+" / "+perf.copies);
            }
        } else if (config.lifecycle) {
            lines.pop();
            lines.push("make (script+wire) / add / free");
            for (var pass=0;pass<4;pass++) {
                if (pass) trialPoint("",1,[120,728],0.02);
                perf.make=perf.script=perf.wire=perf.add=perf.free=perf.nodes=0;
                trialPoint("hard",1,null,0.02);
                if (perf.nodes!==288 || tree.current_scene.grid.length!==288) throw Error("Grade incorreta");
                lines.push(perf.make+" ("+perf.script+"+"+perf.wire+") / "+perf.add+" / "+perf.free);
            }
        } else {
            trialPoint("hard",1,null,0.02);
            var game=tree.current_scene;
            if (game.grid.length!==288) throw Error("Grade incorreta");
            trialPoint("idle",24,null,0.015);
            trialPoint("press",1,[400,128],0.02);
            trialPoint("open",1,null,0.02);
            if (game.grid[0].is_hidden) throw Error("Casa fechada");
            var bomb,opened=0;
            for (i=0;i<game.grid.length;i++) {
                if (!bomb && game.grid[i].state===game.states.MINE) bomb=game.grid[i];
                if (!game.grid[i].is_hidden) opened++;
            }
            trialPoint("hold",3,[bomb.position[0]+16,bomb.position[1]+16],0.16);
            trialPoint("flag",1,null,0.02);
            if (!bomb.is_flagged) throw Error("Bandeira ausente");
            trialPoint("clock",1,null,0.12);
            trialPoint("idle2",24,null,0.02);
            lines.push("open "+opened+" / "+game.time_elapsed.text);
        }
        S.print(lines.join(" / "));
        S.fillScreen(0);
        S.setTextSize(2);
        S.setTextDatum(0);
        S.setTextColor(0xffff);
        for (i=0;i<lines.length;i++) S.drawString(lines[i],32,12+i*48,2);
        while (S.getTouches().length<2) S.delay(100);
