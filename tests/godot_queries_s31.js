// Inserted in the generated game's main loop after presentation. Keep all
// tests on the same SceneTree and only use the normal exported APIs.
            var scene=tree.current_scene, custom=scene.get_node("Custom");
            if(custom.calls>=76 && !scene.$probeIds) {
                scene.$probeIds=scene.spawn_pair();
                scene.$probeStart=custom.calls;
            }
            if(custom.calls>=90 && custom.calls-scene.$probeStart>=10) {
                var scan=scene.get_node("Scan2"), post=scene.get_node("Scan3");
                var floorShape=scene.get_node("Floor/Shape"), postShape=scene.get_node("Post/Collider");
                var lines=["C3D  |  Godot Physics  |  S31",
                    "Lifetime "+scene.check_pair(scene.$probeIds)+"    Ray "+scene.query()+"    shape 2D "+scene.test_shape()+"    shape 3D "+scene.test_direct3(),
                    "Resources "+scene.test_resources()+"    Motion "+scene.test_motion()+"    RID "+scene.test_rid()+"    reuse "+scene.test_reuse()+"    pairs "+scene.test_pairs(),
                    "Enter "+scene.entered+"    exit "+scene.exited+"    casts "+scan.get_collider(0).name+" / "+post.get_collider(0).name,
                    "Steps "+custom.calls+"    custom "+custom.position.join(" ")+"    locked "+scene.get_node("Mass3").position.join(" ")];
                floorShape.disabled=postShape.disabled=true;
                tree.step(1/60,null);
                var off=!scan.is_colliding() && (!post.is_colliding() || post.get_collider(0).name!=="Post");
                floorShape.disabled=postShape.disabled=false;
                tree.step(1/60,null);
                var on=scan.get_collider(0).name==="Floor" && post.get_collider(0).name==="Post";
                floorShape.shape.size[0]=12;
                tree.step(1/60,null);
                lines.push("Disabled "+off+"    restored "+on+"    resized "+!scan.is_colliding());
                raster.close();
                raster=null;
                S.useSprite(0);
                S.setTextDatum(0);
                S.setTextSize(1);
                S.fillScreen(0);
                for(var i=0;i<lines.length;i++) {
                    S.setTextColor(i===0?2047:lines[i].indexOf("false")<0?65535:63488);
                    S.drawString(lines[i],34,72+65*i,2);
                }
                for(var k=0;k<300 && S.getTouches().length<2;k++) S.delay(100);
                break;
            }
