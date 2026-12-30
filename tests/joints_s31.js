            var scene=tree.current_scene;
            if(scene.tick>=reference[reference.length-1].tick) {
                var lines=["C3D  |  Godot 4.8  |  S31    "+report.passed+"/"+reference.length+" passos OK"].concat(report.lines);
                lines.push(report.failure||("Configured "+scene.configured+"    cleared "+scene.cleared+"    spaces "+scene.spaces));
                lines.push("World RIDs "+scene.world_refs()+"    overlap "+scene.overlap(12,0)+"    miss "+(!scene.overlap(24,0))+"    cast "+scene.overlap(24,12));
                raster.close();
                raster=null;
                S.useSprite(0);
                S.setTextDatum(0);
                S.setTextSize(1);
                S.fillScreen(0);
                for(var i=0;i<lines.length;i++) {
                    S.setTextColor(i?65535:2047);
                    S.drawString(lines[i],34,40+65*i,2);
                }
                for(var k=0;k<350 && S.getTouches().length<2;k++) S.delay(100);
                break;
            }
