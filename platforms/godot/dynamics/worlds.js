// A local SceneTree owns its canvas, scenario and navigation maps. These
// handles have no meaning in another instance or in the desktop engine.
function worldResources(flat,solid) {
    var registry={},serial=0;
    function bind(owner,key,resource) {
        var rid=-5000001-4*serial++;
        registry[rid]=resource;
        owner[key]=rid;
        owner["get_"+key]=function(){return rid;};
    }
    bind(flat,"canvas",{size:data.size,atlas:data.atlas});
    bind(solid,"scenario",{scene:data.main,visibility:data.mesh_visibility});
    [flat,solid].forEach(function(owner,i){
        bind(owner,"navigation_map",{dimension:i+2,space:owner.space,regions:[]});
    });
    ["environment","fallback_environment","camera_attributes"].forEach(function(k){
        solid[k]=data.world_settings && data.world_settings[k] || null;
        solid["get_"+k]=function(){return solid[k];};
        solid["set_"+k]=function(value){solid[k]=value;};
    });
    // Keep references with the world so handles remain valid across steps.
    flat.$resources=solid.$resources=registry;
}
