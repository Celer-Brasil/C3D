// Interagir com a árvore gerada pelo exportador, sem injetar código no jogo.
const assert = require("node:assert/strict");
const [, , name, app] = process.argv;
const data = require(app + "/scenes");
const create = require(app + "/tree");
const save = new Map();
const storage = {get: (key, def) => save.get(key) || def, set: (key, s) => save.set(key, s)};
const tree = create(data, storage);
const wait = frames => { for (let i = 0; i < frames; i++) tree.step(0.02, null); };
function click(x, y, duration = 1) {
    for (let i = 0; i < duration; i++) tree.step(0.02, [x, y]);
    tree.step(0.02, null);
}

if (name === "snake") {
    assert.equal(Object.keys(data.scenes).length, 4);
    assert.equal(tree.current_scene.get_node("%HighScore").count, 20);
    click(191, 236);
    assert.equal(tree.current_scene.name, "Game");
    const grid = tree.current_scene.get_node("%Grid");
    const body = grid.get_node("Snake");
    const food = grid.get_node("Food");
    const timer = grid.get_node("Timer");
    assert.equal(body.get_child_count(), 5);
    assert.equal(grid.visible, false);
    wait(101);
    assert.equal(grid.visible, true);
    click(18, 270);
    const occupied = body.get_occupied_cells();
    wait(30);
    assert.deepEqual(body.get_occupied_cells(), occupied);
    assert.equal(grid.visible, false);
    click(18, 270);
    assert.equal(grid.visible, true);
    // Forçar a posição da comida. O próprio GDScript calcula e executa a jogada.
    for (let n = 1; n <= 5; n++) {
        food.cell = body.get_next_step(15, 14);
        grid.step();
        assert.equal(body.get_child_count(), 5+n);
        assert.equal(tree.current_scene.get_node("%Points").count, n*5);
    }
    assert.ok(Math.abs(timer.wait_time-0.18) < 0.0001);
    // Comer durante uma curva impede a próxima virada até que walk() rode.
    // Reserve uma célula fora do quadrado que a cabeça vai percorrer.
    const [x, y] = body.get_child(0).cell;
    food.cell = [(x+3)%grid.grid_width, (y+3)%grid.grid_height];
    for (let i = 0; i < 3; i++) {
        grid.snake_turn_left();
        grid.step();
    }
    assert.ok(timer.is_stopped());
    wait(102);
    assert.equal(tree.current_scene.name, "GameOver");
    wait(201);
    assert.equal(tree.current_scene.name, "Title");
    assert.equal(create(data,storage).globals.Global.high_score,25);
    click(65,236);
    assert.equal(tree.step(0,null),false);
} else {
    const game = tree.current_scene;
    for (const [y,count,mines] of [[568,100,12],[648,192,25],[728,288,40]]) {
        click(120,y);
        assert.equal(game.grid.length,count);
        assert.equal(game.get_child_count(),count+3);
        const first = game.grid[0];
        const [x0,y0] = first.position;
        click(x0+16,y0+16);
        assert.equal(first.state,game.states.SAFE);
        const bombs = game.grid.filter(tile => tile.state===game.states.MINE);
        assert.equal(bombs.length,mines);
        assert.ok(game.grid.filter(tile => !tile.is_hidden).length>=4);
        const [x,y1] = bombs[0].position;
        click(x+16,y1+16,30);
        assert.ok(bombs[0].is_flagged);
        assert.equal(game.mine_guesses,mines-1);
        click(x+16,y1+16,30);
        click(x+16,y1+16);
        assert.equal(game.message.text,"You Lost!");
        assert.equal(game.can_click,false);
    }
    click(1160,488);
    click(1160,568);
    click(1160,648);
    click(1160,736);
    assert.equal(game.grid.length,14*14);
    click(640,400);
    for (const tile of game.grid) {
        if (tile.state!==game.states.MINE && tile.is_hidden) {
            click(tile.position[0]+16,tile.position[1]+16);
        }
    }
    assert.equal(game.message.text,"You Won!");
}
console.log(name+": OK");
