var game=module.exports(data,{}), queue=[], buttons=0, lx=0;
var bus={
    poll:function () { return queue.shift() || null; },
    padState:function () { return {seq:1,buttons:buttons,lx:lx}; }
};
game.current_scene.manual();
["key","joy","mouse"].forEach(function (type) {
    [true,false].forEach(function (down) {
        if (type==="key") queue.push({key:44,mods:0,down:down});
        if (type==="joy") buttons=down?1:0;
        var p=type==="mouse" && down?[100,100]:null;
        game.step(1/60,p,null,bus);
        game.step(1/60,p,null,bus);
    });
});
[96,50,-127,0].forEach(function (value) {
    lx=value;
    game.step(1/60,null,null,bus);
    game.current_scene.axes();
});
JSON.stringify(game.current_scene.trace);
