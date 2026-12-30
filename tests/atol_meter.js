// Somente nos apps de bancada. Medir de inicio a inicio, incluindo troca e delay.
module.exports = function (S, plan) {
    "use strict";
    var phase = 0, frame = -30, start, last, records = [], durations = [];
    var transitions = [], target = -1;
    var move = 0, held = 0;
    var lo = 1e9, hi = 0, sum = 0, dropped = 0, flags = 255, cycles = [0, 0, 0];

    function flush(now) {
        var count = durations.length, elapsed = now - start;
        durations.sort(function (a, b) { return a - b; });
        records.push({name: plan[phase].name, frames: count, us: elapsed,
            p50: durations[Math.ceil(count * 0.50)-1],
            p95: durations[Math.ceil(count * 0.95)-1], p99: durations[Math.ceil(count * 0.99)-1],
            worst: durations[count-1], minTris: lo, maxTris: hi, sumTris: sum,
            dropped: dropped, flags: flags, cycles: cycles});
        durations = []; cycles = [0, 0, 0]; flags = 255;
        lo = 1e9; hi = sum = dropped = frame = 0;
        move = held = 0;
        phase++;
    }
    return {
        transition: function (next) { target = next; },
        begin: function () {
            var now = S.micros();
            if (target >= 0) {
                transitions.push([target, now - last]);
                target = -1;
            }
            if (frame > 0) durations.push(now - last);
            if (frame === plan[phase].frames || (plan[phase].live && move === plan[phase].moves.length) ||
                    (frame > 0 && plan[phase].us && now - start >= plan[phase].us)) {
                flush(now);
                if (phase === plan.length) {
                    return false;
                }
            }
            last = frame === 0 ? (start = S.micros()) : now;
            return true;
        },
        report: function (warmUs) {
            if (warmUs !== undefined)
                S.print("ATOL_LOAD " + JSON.stringify([warmUs, transitions]));
            // Duas linhas curtas por fase para o limite do log do firmware.
            records.forEach(function (r) {
                S.print("ATOL_TIME " + JSON.stringify([r.name, r.frames, r.us, r.p50, r.p95, r.p99, r.worst]));
                S.print("ATOL_DRAW " + JSON.stringify([r.name, r.minTris, r.maxTris, r.sumTris, r.dropped, r.flags, r.cycles]));
            });
        },
        points: function (dt) {
            var route = plan[phase].route, moves = plan[phase].moves, t = frame, i;
            if (plan[phase].live && frame >= 0) {
                // Mesmo atrasado, emitir a origem do arraste e a soltura ao menos uma vez.
                var point = moves[move];
                held += dt;
                if (held >= point[0] * 20 - 10) {
                    held = 0;
                    move++;
                }
                return point.length === 1 ? [] : [{id: 1, x: point[1], y: point[2]}];
            }
            if (plan[phase].us && frame >= 0) t = (last - start) / 20000;
            if (moves && t >= 0) {
                for (i = 0; i < moves.length; ++i) {
                    if (t < moves[i][0])
                        return moves[i].length === 1 ? [] : [{id: 1, x: moves[i][1], y: moves[i][2]}];
                    t -= moves[i][0];
                }
            }
            if (route && t >= 0) {
                for (i = 0; i < route.length; ++i) {
                    if (t < route[i][0]) return [{id: 1, x: 200 + route[i][1], y: 300 + route[i][2]}];
                    t -= route[i][0];
                }
            }
            return [];
        },
        sample: function (g) {
            var n, i;
            if (frame++ < 0) return;
            n = S.nativeCall(g.handle, 1, 0, 0);
            lo = Math.min(lo, n); hi = Math.max(hi, n); sum += n;
            dropped += S.nativeCall(g.handle, 1, 2, 0);
            flags &= g.flags;
            for (i = 0; i < 3; ++i) cycles[i] += S.nativeCall(g.handle, 1, i+3, 0);
        }
    };
};
