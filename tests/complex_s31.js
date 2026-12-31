            if(report.steps===reference.steps.length) {
                report.checkQueries();
                var repeat=reference.suite==="repeat",middle=repeat||reference.suite==="middle",branch=middle||reference.suite==="branch";
                var lines=["C3D   |   Godot 4.8   |   S31   |   "+reference.engine+(repeat?"   |   Gap "+reference.gap+"   |   Phase "+reference.phase:middle?"   |   Middle":""),
                    report.steps+" steps    "+Object.keys(report.peak).length+" bodies    "+
                        (repeat?"Peak error (2D px/s, 3D rad/s)":branch||reference.suite==="support"?"Peak position error (2D px, 3D m)":reference.suite==="coupled"?"Chains, friction and angular stops":report.queries+" queries"),
                    report.error||"PASS    All samples within tolerance"];
                var groups=branch?
                    [["Beam2","Upper2","High2"],["Beam3","Upper3","High3"],
                     ["PillarL2","PillarR2","Span2","Cargo2"],["PillarL3","PillarR3","Span3","Cargo3"],
                     ["Root2","Layer2","Fresh2"],["Root3","Layer3","Fresh3"],
                     ["Hit2","Drop2","Overlap2"],["Hit3","Drop3","Overlap3"]]:
                    reference.suite==="support"?
                    [["Ramp2","Tilt2","Hold2","Edge2"],["Ramp3","Tilt3","Hold3","Edge3"],
                     ["Base2","Middle2","Top2","Lip2"],["Base3","Middle3","Top3","Lip3"],
                     ["Lower2","Cap2","Lower3","Cap3"],["Left2","Right2","Left3","Right3"],["Push2","Load2","Push3","Load3"],
                     ["Near2","Far2","Near3","Far3"],["Foot2","Core2","Neck2","Crown2"],
                     ["Foot3","Core3","Neck3","Crown3"],["Plinth2","Block2","Tier2","Peak2"],
                     ["Plinth3","Block3","Tier3","Peak3"]]:
                    reference.suite==="coupled"?
                    [["Link2A","Link2B","Link2C","Sled"],["Link3A","Link3B","Link3C","Split"],["Corner","Drift","BendLocked"],
                     ["Axes","Twist","TwistLocked"],["Spin2","Skid","Flat","Roll"],["Reverse","Gentle","Ice","Side"],
                     ["Spin","Crate","Wide"]]:
                    [["Bob","Slide","Limit","Linear"],["Cone","Swing","Angular","Elastic"]];
                for(var group=0;group<groups.length;group++) {
                    var keys=groups[group];
                    var line="";
                    for(var j=0;j<keys.length;j++) {
                        var peak=report.peak[keys[j]];
                        line+=keys[j]+" "+(typeof peak==="number"?peak.toFixed(6):"missing")+"    ";
                    }
                    lines.push(line);
                }
                raster.close();
                raster=null;
                S.useSprite(0);
                S.setTextDatum(0);
                S.setTextSize(1);
                S.fillScreen(0);
                for(var i=0;i<lines.length;i++) {
                    S.setTextColor(i===2?(report.error?63488:2016):i?65535:2047);
                    S.drawString(lines[i],34,branch?80+45*i:reference.suite==="support"?80+34*i:reference.suite==="coupled"?82+52*i:50+71*i,2);
                }
                for(var k=0;k<230 && S.getTouches().length<2;k++) S.delay(100);
                break;
            }
