// Same oracle and tolerances on Node and the S31. Capture each physics
// callback, including intermediate steps in a frame with multiple ticks.
module.exports=function(scene,reference) {
    "use strict";
    var callback=scene._physics_process;
    var report={steps:0,queries:0,peak:{},error:""};
    function fail(label) {
        if(!report.error) report.error=label;
    }
    function near(label,value,expected,tolerance) {
        if(typeof value!=="number" || !(Math.abs(value-expected)<=tolerance))
            fail(label+" "+value+" vs "+expected);
    }
    var coupled=reference.suite==="coupled",jolt=reference.engine==="Jolt Physics";
    var middle=reference.suite==="middle",branch=middle||reference.suite==="branch",previous={};
    var columns=reference.suite==="columns",support=reference.suite==="support"||columns||branch;
    // Position (px, m), speed (px/s, m/s), rotation (rad) and spin (rad/s).
    // Transient rocking can change the normal velocity without a comparable
    // change in downhill speed. Check the latter independently below.
    function supportLimits(name,flat) {
        if(branch) {
            if(/^(Hit|Overlap|Drop)/.test(name))
                return flat?[0.003,0.003,0.00003,0.00003]:[0.00005,0.0002,0.00005,0.0003];
            if(middle && /^(Root|Layer|Fresh)/.test(name)) {
                if(flat) return [0.09,0.4,0.0016,0.008];
                return jolt?[0.00003,0.0001,0.00004,0.0001]:[0.00007,0.003,0.00016,0.009];
            }
            if(!flat) return !jolt && /^(Beam|Upper|High)/.test(name)?
                [0.0001,0.0012,0.0001,0.0012]:[0.00005,0.00006,0.00005,0.0001];
            if(/^(Beam|Upper|High)/.test(name)) return [0.08,1.7,0.0004,0.009];
            if(/^(Root|Layer|Fresh)/.test(name)) return [0.07,0.4,0.0011,0.008];
            return [0.015,0.4,0.0001,0.003];
        }
        if(columns) return [0.00007,0.0005,0.00005,0.00025];
        if(name==="Ramp2" || name==="Tilt2") return [0.01,0.005,0.00005,0.0001];
        if(name==="Ramp3" || name==="Tilt3")
            return jolt?[0.0002,0.0002,0.0002,0.0002]:[0.001,0.005,0.0025,0.008];
        if(name==="Hold2") return [0.005,0.002,0.00005,0.00005];
        if(name==="Hold3") return [0.0002,0.0005,0.0003,0.0005];
        if(name==="Edge2" || name==="Lip2") return [0.02,0.15,0.0002,0.002];
        if(name==="Edge3" || name==="Lip3") {
            if(jolt) return [0.002,0.004,0.003,0.011];
            return name==="Lip3"?[0.0003,0.002,0.0003,0.008]:[0.0001,0.0002,0.0007,0.002];
        }
        if(/^(Base|Middle|Top|Lower|Cap)/.test(name)) {
            if(name==="Lower2" || name==="Cap2") return [0.005,0.005,0.0001,0.00005];
            if(flat) return [0.03,0.7,0.0003,0.005];
            // All components through impact, rebound and settling. A frozen
            // or phase-shifted column must fail even if the final pose matches.
            return [0.00005,0.00005,0.00005,0.0001];
        }
        if(/^(Foot|Core|Neck|Crown)/.test(name)) {
            if(flat) return [0.08,0.7,0.002,0.007];
            return [0.00005,0.00005,0.00005,0.0001];
        }
        if(/^(Plinth|Block|Tier|Peak)/.test(name))
            return flat?[0.05,0.8,0.001,0.007]:[0.00005,0.00005,0.00005,0.0001];
        if(flat) return [0.005,0.005,0.00005,0.00005];
        if(jolt && (name==="Near3" || name==="Far3")) return [0.0004,0.0006,0.0006,0.001];
        if(/^(Near|Far|Left|Right)3$/.test(name)) return [0.0001,0.0001,0.0001,0.0001];
        return jolt?[0.00025,0.0025,0.0002,0.006]:[0.0001,0.0001,0.0001,0.0001];
    }
    var sliders=["Drift","Reverse","Gentle","Ice","Side","Spin","Crate","Wide","Roll"];
    function tolerance(name,i,flat) {
        if(!coupled) return name==="Bob"?0.004:0.00025;
        if(name==="Spin2") return i<4?0.01:0.0003;
        if(flat) return i<4?0.005:0.0001;
        if(name==="Corner") return 0.0005;
        if(name==="Axes" || name==="TwistLocked" || name==="BendLocked") return i<9?0.001:0.003;
        if(name==="Twist" && !jolt) return i<9?0.005:0.015;
        if(!jolt && sliders.indexOf(name)>=0) {
            if(i<3) return 0.0005;
            if(i<6) return name==="Spin"?0.003:0.0015;
            if(i<9) return 0.0015;
            return name==="Spin"?0.025:0.008;
        }
        return 0.0005;
    }
    function stopped(v) {
        return Math.abs(v[0])+Math.abs(v[2])<0.005;
    }
    scene._physics_process=function(dt) {
        callback.call(this,dt);
        var state=reference.steps[report.steps++];
        if(scene.tick!==report.steps) fail("Skipped tick "+report.steps);
        // queue_free is flushed after this callback. On the next tick
        // there must be no old node, even within the same rendered frame.
        if(branch) for(var dim=2;dim<=3;dim++) {
            var key=(middle?"Layer":"Fresh")+dim,node=scene.get_node_or_null(key),tick=scene.tick;
            if(tick===12 || tick===32) {
                if(!node || node!==previous[key] || !node.is_queued_for_deletion()) fail(key+" queue_free");
            } else if(!state[key]) {
                if(node) fail(key+" stale node");
            } else {
                var replaced=middle?(tick===13 || tick===33):(tick===14 || tick===34);
                if(!node || (replaced && node===previous[key])) {
                    fail(key+" missing replacement");
                    return;
                }
                previous[key]=node;
            }
        }
        for(var name in state) {
            var b=scene.get_node(name),p=b.position,v=b.linear_velocity,r=b.rotation,w=b.angular_velocity;
            var flat=state[name].length===6;
            var actual=coupled||support?p.concat(v,r,w):name==="Bob"?[p[1],v[1]]:[p[0],p[1],v[0],v[1],r[0],r[2],w[0],w[2]];
            var label=name+" tick "+scene.tick;
            if(actual.length!==state[name].length) fail(label+" state size");
            if(support) {
                var limits=supportLimits(name,flat);
                if(branch && ((name==="Fresh3" && (!middle || jolt)) || name==="High2") && Math.abs(state[name][v.length])>0.0001 &&
                   state[name][v.length]*v[0]<0)fail(label+" reversal");
                if(/^(Ramp|Tilt)/.test(name)) {
                    var angle=(flat?1:-1)*(name.indexOf("Tilt")===0?0.265:0.37);
                    var downhill=v[0]*Math.cos(angle)+v[1]*Math.sin(angle);
                    var target=state[name][v.length]*Math.cos(angle)+state[name][v.length+1]*Math.sin(angle);
                    near(label+" downhill",downhill,target,flat?0.005:0.004);
                    var spin=actual[actual.length-1],expectedSpin=state[name][actual.length-1];
                    if(Math.abs(expectedSpin)>0.1 && spin*expectedSpin<=0) fail(label+" rocking direction");
                    if(downhill<=0) fail(label+" stalled");
                }
                // The phase of the first return matters even for tiny angles.
                if(jolt && (/^Crown3(_|$)/.test(name) || name==="Peak3")) {
                    var axis3=name==="Peak3"?2:0,expected=state[name][axis3+3];
                    // A sub-Q16 velocity may round to zero, never to the opposite sign.
                    if(v[axis3]*expected<0 || (Math.abs(expected)>1/65536 && v[axis3]===0))
                        fail(label+" reversal");
                }
                // Check that the stack actually settles, independent of
                // the larger component differences during the first impacts.
                if(/^(Base|Middle|Top|Lower|Cap|Hold)/.test(name) &&
                   (flat?report.steps===reference.steps.length:report.steps>reference.steps.length-10)) {
                    for(var axisIndex=0;axisIndex<v.length;axisIndex++)
                        near(label+" settled",v[axisIndex],0,flat?0.01:jolt?0.001:0.004);
                    for(var a=flat?5:9;a<actual.length;a++)
                        near(label+" residual spin",actual[a],0,flat?0.0002:name==="Hold3"?0.0005:jolt?0.0002:0.002);
                }
                if(/^(Left|Push)/.test(name)) {
                    var scale=flat?100:1,dim=v.length;
                    var left=name.indexOf("Left")===0,other=(left?"Right":"Load")+dim,mass=left?2:1;
                    var peer=scene.get_node(other).linear_velocity;
                    if((v[0]<1.5*scale)!==(state[name][dim]<1.5*scale)) fail(label+" impact");
                    for(var k=0;k<dim;k++)
                        near(label+" momentum",v[k]+mass*peer[k],state[name][dim+k]+mass*state[other][dim+k],0.0001*scale);
                }
            }
            if(coupled && sliders.indexOf(name)>=0) {
                if(stopped(v)!==stopped(state[name].slice(3,6))) fail(label+" stop");
                if(stopped(state[name].slice(3,6)))
                    for(var j=3;j<12;j++) if(j<6 || j>=9) near(label+" residual velocity",actual[j],state[name][j],0.002);
            }
            if(coupled && (name==="Corner" || (flat && name.indexOf("Link")!==0))) {
                var axis=flat?0:2;
                var expected=state[name][v.length+axis];
                if(Math.abs(expected)>0.005 && v[axis]*expected<=0) fail(label+" direction");
                if((Math.abs(expected)<0.005)!==(Math.abs(v[axis])<0.005)) fail(label+" stop");
            }
            for(var i=0;i<actual.length;i++) {
                near(label+" field "+i,actual[i],state[name][i],support?
                    limits[flat?(i<4?i>>1:i-2):Math.floor(i/3)]:tolerance(name,i,flat));
                // SupportLab displays only position errors, in scene units.
                if(support && i>=v.length) continue;
                report.peak[name]=Math.max(report.peak[name]||0,Math.abs(actual[i]-state[name][i]));
            }
        }
        if(report.steps===reference.steps.length) scene._physics_process=callback;
    };
    report.checkQueries=function() {
        reference.cases.forEach(function(test) {
            var method=test[0],args=test[1],expected=test[2],label=method+JSON.stringify(args);
            var actual=scene[method].apply(scene,args);
            if(actual.length!==expected.length) fail(label+" length "+actual.length);
            // Jolt rounds convex edges. Allow up to 6 mm along a 6 m sweep.
            var eps=method==="cast3" && args[3]!==0 && reference.engine==="Jolt Physics"?0.001:0.0003;
            for(var i=0;i<expected.length;i++) {
                var tolerance=i<2?0:method==="ray3"?0.0001:expected[2]===1?0:eps;
                near(label+" field "+i,actual[i],expected[i],tolerance);
            }
            if(method!=="ray3" && expected[2]!==1 &&
                    !(0<=actual[2] && actual[2]<actual[3] && actual[3]<=1)) fail(label+" interval");
            report.queries++;
        });
    };
    return report;
};
