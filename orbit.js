// Controle opcional para a camera livre. O app faz a unica leitura de getTouches.
module.exports = function (scene, options) {
    var o = options || {}, target = o.target || [0, 0, 0], eye = [0, 0, 0];
    var rad = Math.PI / 180, near = o.minDistance || 0.5, far = o.maxDistance || 32;
    var count = 0, first, second, x, y, span, startX, startY, age, tap, held;
    if (!(near > 0 && far >= near)) throw new Error("Distâncias de órbita inválidas");
    var minPitch = o.minPitch === undefined ? -85 : o.minPitch;
    if (!(minPitch >= -85 && minPitch <= 85)) throw new Error("Inclinação mínima inválida");
    function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
    var camera = {
        yaw: o.yaw || 0, pitch: o.pitch || 0, distance: o.distance || 5,
        // Retorna true uma unica vez ao soltar um toque curto sem arraste.
        update: function (points, ms) {
            var a = points[0], b = points[1], n = b ? 2 : a ? 1 : 0;
            var same = n && n === count && first === a.id && (!b || second === b.id);
            var clicked = false, dx, dy, d;
            if (count) age += ms;
            if (!n) {
                clicked = !!(count && tap && age <= 300);
                if (!count) camera.yaw += (o.autoRotate || 0) * ms / 1000;
            } else {
                if (!count) { startX = a.x; startY = a.y; tap = true; age = 0; held = false; }
                if (b || (count && !same)) tap = false;
                if (b) {
                    dx = a.x - b.x; dy = a.y - b.y;
                    d = Math.sqrt(dx*dx + dy*dy);
                    if (same && span >= 8 && d >= 8) camera.distance *= span / d;
                    span = d; second = b.id;
                } else if (same) {
                    dx = a.x - startX; dy = a.y - startY;
                    if (dx*dx + dy*dy > 64) tap = false;
                    if (tap && !held && age >= 350 && o.onHold) {
                        held = true;
                        o.onHold(a.x, a.y);
                    }
                    if (!tap) {
                        camera.yaw -= (a.x - x) * 180 / scene.w;
                        camera.pitch += (a.y - y) * 120 / scene.h;
                    }
                }
                first = a.id; x = a.x; y = a.y;
            }
            count = n;
            camera.yaw %= 360;
            camera.pitch = clamp(camera.pitch, minPitch, 85);
            camera.distance = clamp(camera.distance, near, far);
            var radius = camera.distance * Math.cos(camera.pitch * rad);
            eye[0] = target[0] + Math.cos(camera.yaw * rad) * radius;
            eye[1] = target[1] + Math.sin(camera.yaw * rad) * radius;
            eye[2] = target[2] + Math.sin(camera.pitch * rad) * camera.distance;
            scene.camera(eye, target, o.focal);
            return clicked;
        }
    };
    return camera;
};
