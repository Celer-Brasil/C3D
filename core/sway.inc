// Ordenacao estavel por faixa sem alocar outro vetor de geometria.
// order[i] indica a posicao final do elemento que esta em i.
template<class T>
static void sortSway(T* data, uint16_t* order, int count) {
    for (int i=0; i<count; ++i) while (order[i] != i) {
        const int j = order[i];
        const auto tmp = data[j];
        data[j] = data[i];
        data[i] = tmp;
        order[i] = order[j];
        order[j] = j;
    }
}

// O vento desloca o grupo por pixels inteiros. Reusar amostras de cor e
// profundidade quando couberem, depois intervalos e por fim arestas.
enum class SwayCache { Samples, Runs, Edges };
static bool projectSway(State& s, SwayCache cache = SwayCache::Samples) {
    auto& field = s.sway;
    const int strips = (s.h+kStrip-1)/kStrip;
    field.count = 0;
    const Vec anchor = field.follow < 0 ? Vec{} : s.object[field.follow].pos;
    int refs = 0, remaining = 0;
    for (int i = 0; i < kObjects; ++i) if (field.mask & (ObjectMask(1)<<i)) {
        if (remaining < 32) field.slotMap[remaining] = uint8_t(i);
        ++remaining;
    }
    field.slots = remaining;
    field.linear = cache != SwayCache::Edges && field.follow < 0 && s.w <= 512 && kStrip == 4 && kBlades >= 10000 && kBlades <= 32768;
    field.sampled = field.linear && cache == SwayCache::Samples && kBlades <= 16384 && remaining <= 32;
    for (int i = 0; i < strips; ++i) {
        field.first[i] = field.painted[i] = 0;
        field.dirty[i] = 0;
    }
    int compact = 0;
    for (int slot = 0; slot < kObjects; ++slot) {
        if (!(field.mask & (ObjectMask(1) << slot))) continue;
        const int slotId = compact++;
        field.begin[slot] = field.count;
        const int stop = field.follow < 0 ? kBlades : field.count + (kTris-field.count)/remaining;
        --remaining;
        for (int i = 0; i < strips; ++i) field.group[slot][i] = 0;
        field.offset[slot] = s.joint[slot][0].o - anchor;
        for (int half = 0; half < 2 && field.count < stop; ++half) {
            Batch& batch = s.batch[half];
            batch.count = batch.visible = batch.dropped = batch.refs = 0;
            for (auto& v : batch.first) v = 0;
            for (auto& v : batch.dirty) v = 0;
            mesh<false>(s,batch,slot,half,s.object[slot].mesh);
            if (batch.dropped) return false;
            for (int j = 0; j < batch.count && field.count < stop; ++j) {
                const auto& t = batch.tri[j];
                // Nao reservar orcamento para faces menores que um pixel sem
                // cobertura. A translacao inteira preserva esta propriedade.
                const int top = max(0,int(t.y0)), bottom = min(s.h,int(t.y2));
                // Preservar as faces completas, inclusive no limite dos intervalos.
                if (field.follow >= 0 && refs + bottom-top > kTris*4) continue;
                int first = s.h, last = -1, left = 64, right = 0;
                const int startRun = refs;
                for (int y = top; y < bottom; ++y) {
                    const int part = y < t.y1 ? 1 : 2;
                    const auto edge = [&](int k,int base) {
                        return int(uint32_t(t.edge[k])+uint32_t(t.slope[k])*uint32_t(y-base)+65535u)>>16;
                    };
                    const int a = edge(0,t.y0), b = edge(part,part==1 ? t.y0 : t.y1);
                    const int l = min(a,b), r = max(a,b);
                    if (l == r || r <= -4 || l >= s.w+4) continue;
                    const int tile = tileWidth(s);
                    const int lo = max(0,l-4)/tile, hi = min(s.w-1,r+3)/tile;
                    field.group[slot][y/kStrip] |= (~0ull << lo) & (~0ull >> (63-hi));
                    if (field.linear) {
                        const int x = max(-4,l), end = min(s.w+4,r);
                        uint32_t z = t.at[0]+t.dy[0]*uint32_t(y-t.y0)+t.dx[0]*uint32_t(x-t.x);
                        const uint16_t color = pack565(t.at[1]>>16,t.at[2]>>16,t.at[3]>>16);
                        if (field.sampled) {
                            if (refs + end-x > Sway::Samples::limit) return projectSway(s,SwayCache::Runs);
                            for (int u=x; u<end; ++u,z+=t.dx[0]) {
                                field.samples.data[refs] = {uint16_t((slotId<<10) | (u+4)),
                                    uint16_t(((y&3)<<14) | field.count), ((z<<2)&0xffff0000u) | color};
                                field.samples.order[refs++] = y/kStrip;
                            }
                        } else {
                            if (refs >= min(Sway::capacity,min(kRefs,65535))) return projectSway(s,SwayCache::Edges);
                            field.runs[refs++] = {uint16_t(x+4+(slot<<10)),uint16_t(end+4),
                                uint16_t(field.count),color,z,uint32_t(t.dx[0])};
                            field.refs[refs-1] = uint16_t(y);
                        }
                    }
                    if (r <= 4 || l >= s.w-4) continue;
                    left = min(left,lo);
                    right = max(right,hi);
                    if (field.follow >= 0) {
                        const uint32_t z = uint32_t(t.at[0]) + uint32_t(t.dy[0])*uint32_t(y-t.y0)
                            + uint32_t(t.dx[0])*uint32_t((l+r)/2 - t.x);
                        const uint16_t color = pack565(t.at[1]>>16,t.at[2]>>16,t.at[3]>>16);
                        field.spans[refs++] = {uint16_t(max(0,l+4)),uint16_t(min(s.w+8,r+4)),
                            uint16_t(field.count | (first == s.h ? 32768 : 0)),
                            uint8_t(slot | ((y%kStrip)<<5)),uint8_t(y/kStrip),(z>>14)<<16 | color};
                        ++field.first[y/kStrip];
                    }
                    first = min(first,y);
                    last = y;
                }
                if (field.linear) {
                    if (last < first) { refs = startRun; continue; }
                    if (field.sampled) {
                        field.samples.data[startRun].slotX |= 32768;
                        for (int r=startRun;r<refs;++r) ++field.first[field.samples.order[r]];
                    } else {
                        field.runs[startRun].id |= 32768;
                        for (int r=startRun;r<refs;++r) ++field.first[field.refs[r]/4];
                    }
                }
                if (last < first) continue;
                field.bounds[field.count] = {uint8_t(first/kStrip), uint8_t(last/kStrip),
                                             uint8_t(left),uint8_t(right)};
                if (field.follow >= 0 || field.linear) {
                    ++field.count;
                    continue;
                }
                const int spans = last/kStrip - first/kStrip + 1;
                if (refs + spans > kRefs) continue;
                refs += spans;
                auto& blade = field.faces[field.count++];
                blade.start = first;
                blade.end = last+1;
                blade.middle = t.y1;
                blade.slot = slot;
                for (int k = 0; k < 3; ++k) {
                    blade.slope[k] = t.slope[k];
                    blade.edge[k] = uint32_t(t.edge[k]) + 65535u
                        + uint32_t(t.slope[k])*uint32_t(first-(k==2 ? t.y1 : t.y0));
                }
                blade.z = uint32_t(t.at[0]) + uint32_t(t.dy[0])*uint32_t(first-t.y0)
                          - uint32_t(t.dx[0])*uint32_t(t.x);
                blade.dx = t.dx[0];
                blade.dy = t.dy[0];
                blade.color = pack565(t.at[1]>>16,t.at[2]>>16,t.at[3]>>16);
                for (int i = first/kStrip; i <= last/kStrip; ++i) ++field.first[i];
            }
        }
        for (int i = 0; i < strips; ++i) field.dirty[i] |= field.group[slot][i];
    }
    int sum = 0;
    for (int i = 0; i < strips; ++i) field.first[i] = sum += field.first[i];
    field.first[strips] = sum;
    if (field.sampled) {
        auto& samples = field.samples;
        for (int i=refs-1;i>=0;--i) samples.order[i] = --field.first[samples.order[i]];
        sortSway(samples.data,samples.order,refs);
    } else if (field.linear) {
        // Ordem estavel preserva desempates de profundidade entre folhas.
        for (int i=refs-1;i>=0;--i) {
            const int y = field.refs[i];
            field.runs[i].end |= (y&3)<<10;
            field.refs[i] = --field.first[y/4];
        }
        sortSway(field.runs,field.refs,refs);
    } else if (field.follow >= 0) {
        // Ordenar in situ por faixa, usando a lista temporaria de indices
        // para manter a ordem das faces dentro de cada uma.
        for (int i = refs-1; i >= 0; --i) {
            auto& span = field.spans[i];
            field.refs[i] = --field.first[span.row];
            span.row = span.slot >> 5;
            span.slot &= 31;
        }
        sortSway(field.spans,field.refs,refs);
    } else for (int j = field.count-1; j >= 0; --j) {
        const auto& f = field.faces[j];
        for (int i = f.start/kStrip; i <= (f.end-1)/kStrip; ++i) field.refs[--field.first[i]] = j;
    }
    field.ready = true;
    return true;
}

static bool prepareSway(State& s) {
    auto& field = s.sway;
    const bool previous = field.ready && field.stationary;
    field.stationary = field.ready && field.regions < kObjects &&
        field.eye.x == s.eye.x && field.eye.y == s.eye.y && field.eye.z == s.eye.z;
    // Os dois alvos de apresentacao precisam conter esta mesma vista.
    field.retained = field.stationary && previous;
    field.eye = s.eye;
    if (!field.ready && !projectSway(s)) return false;
    int keep = 0;
    for (int i=0; i<s.shownCount; ++i) {
        const int slot = s.order[i];
        if (!(field.mask & (ObjectMask(1) << slot))) s.order[keep++] = slot;
    }
    s.shownCount = keep;
    const Vec anchor = field.follow < 0 ? Vec{} : s.object[field.follow].pos;
    for (int slot = 0; slot < kObjects; ++slot) if (field.mask & (ObjectMask(1) << slot)) {
        const auto& o = s.object[slot];
        const Vec center = anchor + field.offset[slot];
        const Vec d = o.pos - center;
        const float depth = toView(s,center).z;
        if (depth <= kNear || o.yaw || size(d.x) > 0.001f || size(d.z) > 0.001f || !s.slotVisible(slot)) return false;
        field.shift[slot] = clamp(floorInt(0.5f+dot(d,s.right)*s.zoom/depth),-4,4);
    }
    return true;
}

// Sempre rasterizar a geometria em Work. So copiar ao painel o que mudou
// desde o ultimo uso deste buffer, inclusive quando o limite de detalhe varia.
static void presentSway(State& s, int strips, bool full) {
    auto& field = s.sway;
    const int old = full ? 0 : field.previous[s.slot];
    // A mudanca de LOD invalida somente as faces que entraram ou sairam.
    if (!full) {
        for (int j = min(old,field.limit); j < max(old,field.limit); ++j) {
            const auto& box = field.bounds[j];
            const uint64_t mask = (~0ull << box.lo) & (~0ull >> (63-box.hi));
            for (int i = box.top; i <= box.bottom; ++i) s.dirty[i] |= mask;
        }
    }
    field.previous[s.slot] = field.limit;
    for (int slot = 0; slot < kObjects; ++slot) {
        if (!(field.mask & (ObjectMask(1) << slot))) continue;
        int& seen = field.shown[s.slot][slot];
        const int first = field.begin[slot];
        const bool same = !full && seen == field.shift[slot];
        seen = field.shift[slot];
        if (full || same || first >= max(old, field.limit)) continue;
        for (int i = 0; i < strips; ++i) s.dirty[i] |= field.group[slot][i];
    }
}
