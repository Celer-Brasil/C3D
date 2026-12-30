// Snapshot after presentation so the measurements also exercise the rasterizer.
            var scene=tree.current_scene, car=scene.get_node("Car");
            var wheel=scene.get_node("Car/Wheel0"), arm=scene.get_node("Arm");
            var fmt=function(v) { return Math.round(v*1000)/1000; };
            if(scene.tick>=125 && !scene.$driving) {
                scene.$driving="Step "+scene.tick+"    speed "+fmt(car.linear_velocity[2])+
                    "    RPM "+fmt(wheel.get_rpm())+"    arm "+fmt(arm.get_hit_length());
            }
            if(scene.tick>=180) {
                var cloth=scene.get_node("Cloth");
                var lines=["C3D  |  Godot Physics  |  S31",scene.$driving,
                    "Step "+scene.tick+"    speed "+fmt(car.linear_velocity[2])+
                    "    RPM "+fmt(wheel.get_rpm())+"    arm "+fmt(arm.get_hit_length()),
                    "Contact "+wheel.is_in_contact()+"    vehicle Z "+fmt(car.position[2]),
                    "Boundary 2D    ball Y "+fmt(scene.get_node("Ball").position[1]),
                    "Separation Y    2D "+fmt(scene.get_node("Feet2").position[1])+
                    "    3D "+fmt(scene.get_node("Feet3").position[1]),
                    "Bone Y    2D "+fmt(scene.get_node("Rig2/Bone2").position[1])+
                    "    3D "+fmt(scene.get_node("Rig/Simulation/Bone3").position[1]),
                    "Soft body    server "+scene.verify_cloth()+"    pinned Y "+fmt(cloth.get_point_transform(0)[1])+
                    "    free "+fmt(cloth.get_point_transform(8)[1])];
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
