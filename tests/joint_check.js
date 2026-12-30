// Shared by the host differential and the S31 diagnostic. Sample completed
// physics callbacks, even when several run before the next presentation.
module.exports=function(scene,reference) {
    var callback=scene._physics_process;
    var report={count:0,passed:0,peak:{},lines:[],failure:""};
    var limits={rotor:0.001,bar:0.02,y2:0.01,y3:0.0001,vy2:0.05,vy3:0.001};
    var drop=scene.get_node("Drop"),load=scene.get_node("Load");
    var rotor=scene.get_node("Rotor"),bar=scene.get_node("Bar");
    function fmt(x){return Math.round(x*1000)/1000;}
    scene._physics_process=function(dt) {
        callback.call(this,dt);
        var ref=reference[report.count];
        if(!ref || scene.tick<ref.tick) return;
        var actual={rotor:rotor.angular_velocity,bar:bar.angular_velocity[2],
            y2:drop.position[1],y3:load.position[1],vy2:drop.linear_velocity[1],vy3:load.linear_velocity[1]};
        var error="",tick=scene.tick;
        for(var key in limits) {
            var diff=Math.abs(actual[key]-ref[key]);
            report.peak[key]=Math.max(report.peak[key]||0,diff);
            if(!(diff<=limits[key])) error=key+" "+actual[key]+" vs "+ref[key];
        }
        if(tick!==ref.tick || !scene.configured || !scene.spaces || scene.cleared!==ref.cleared)
            error="estado da junta ou passo";
        report.count++;
        if(!error) report.passed++;
        else if(!report.failure) report.failure="Step "+tick+" "+error;
        if(tick===1 || tick===27 || tick===74 || tick===105)
            report.lines.push("Step "+tick+"   Y2 "+fmt(actual.y2)+"   Y3 "+fmt(actual.y3)+
                "   motor 2D "+fmt(actual.rotor)+"   hinge "+fmt(actual.bar));
        if(report.count===reference.length) scene._physics_process=callback;
    };
    return report;
};
