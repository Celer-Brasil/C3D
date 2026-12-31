// Exercise the generated APP1 through the same touch frame used by the S31.
#include <cassert>

int main() {
    using namespace app;
    frame.abi = CELER_APP_V1;
    frame.bytes = sizeof(frame);
    frame.width = frame.stride = 1024;
    frame.height = 600;
    frame.pixels = pixels;
    frame.log = logLine;
    frame.micros = micros;
    int tick = 0;
    auto run = [&](int count, int x=-1, int y=-1) {
        while (count-- > 0) stepHost(++tick % 3 ? 17 : 16, x, y);
    };
    auto tap = [&](int x, int y) { run(1,x,y); run(2); };
    auto get = [](const char *path) {
        int id = find(root,path,false);
        assert(id);
        return id;
    };
    stepHost(0);
    run(2);
    capture("menu.raw");
    for (int level : {1, 2}) {
        tap(510,200);
        capture("select.raw");
        tap(510,level == 1 ? 217 : 308);
        int scene = currentScene;
        assert(scene == sceneId(level == 1 ? "res://Levels/level_1.tscn" : "res://Levels/level_2.tscn"));
        run(90);
        capture(level == 1 ? "level1.raw" : "level2.raw");
        int arm = get("Environment/Player/CameraContainer/HRotation/VRotation/SpringArm3D");
        float hit = builtin(node(arm), M_get_hit_length, {}).real();
        assert(hit > 0 && hit <= 1.5f);
        assert(__builtin_fabsf(nodes[camera].v[P_position].z - hit) < .001f);
        int ball = get("Environment/Player/Marble");
        auto pos = [&]() { return read(node(ball),P_global_position); };
        V start = pos();
        assert(truth(nodes[ball].v[FIELD_grounded]));
        int coins = nodes[get("LevelManager")].v[FIELD_max_coins].num();
        tap(968,105);
        run(11);
        float rise = pos().y - start.y;
        run(27,56,365);
        float travel = start.z - pos().z;
        printf("MARBLE %d %f %f %f %d\n",level,start.y,rise,travel,coins);
        assert(rise > 0.5f && travel > 0.15f && coins == level*2);
        run(1);
        // The mesh transform read by the camera script must follow the body.
        V mesh = read(node(get("Environment/Player/Marble/MeshInstance3D")),P_global_position);
        assert(__builtin_fabsf(mesh.z-pos().z) < .001f);
        V eye = transformAt(camera,true);
        assert(eye.z-start.z < 1.35f);
        run(1,510,300);
        run(1,580,300);
        run(14);
        assert(__builtin_fabsf(transformAt(camera,true).ry-eye.ry) > .04f);
        int gen = nodes[root].gen;
        tap(968,365);
        assert(gen != nodes[root].gen && currentScene == scene);
        run(20);
        if (level == 1) {
            int platform = get("Environment/MovingPlatforms/MovingPlatform");
            float x0 = read(node(platform),P_global_position).x;
            int coin = get("Environment/Coins/Coin");
            // Place the marble in the trigger and let Bullet generate the event.
            write(node(get("Environment/Player/Marble")),P_global_position,read(node(coin),P_global_position));
            run(15);
            assert(nodes[get("LevelManager")].v[FIELD_coins_collected].num() == 1);
            assert(!find(root,"Environment/Coins/Coin",false));
            run(210);
            assert(read(node(platform),P_global_position).x < x0-1);
            run(160);
            assert(!truth(builtin(node(get("Environment/MovingPlatforms/MovingPlatform/PauseTimer")),M_is_stopped,{})));
            tap(968,495);
            assert(treePaused);
            capture("pause.raw");
            float x = read(node(platform),P_global_position).x;
            run(16);
            assert(read(node(platform),P_global_position).x == x);
            tap(510,260);
            assert(!treePaused && currentScene == scene);
            tap(968,495);
            tap(510,415);
            assert(!treePaused && currentScene == sceneId("res://Levels/main_menu_level.tscn"));
        }
    }
    assert(!error && !quit);
}
