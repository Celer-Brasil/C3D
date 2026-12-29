// Uma instancia por entrada na sala. A primeira leitura do save posa o modelo
// sem tocar o clipe novamente. As seguintes so reagem a mudancas do marco.
function c3dStateProps(g) {
    var entries = g.data.props || [], models = [], active = [], i;
    for (i=0; i<entries.length; i++) {
        var entry = entries[i], pos = entry.at;
        models.push(g.spawn(entry.model, {
            x:pos[0], y:pos[1], z:pos[2], yaw:entry.yaw, scale:entry.scale, clip:entry.clip
        }));
    }
    return function (flags) {
        for (var j=0; j<entries.length; j++) {
            var prop = entries[j], enabled = Object.prototype.hasOwnProperty.call(flags,prop.flag);
            if (enabled === active[j]) continue;
            if (enabled && active[j] === undefined) models[j].finish();
            else models[j].play(prop.clip,{speed:enabled ? 1 : 0, restart:true, fade:0});
            active[j] = enabled;
        }
    };
}
