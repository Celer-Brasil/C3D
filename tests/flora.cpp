#include <cassert>
#include <chrono>
#include "flora_config.h"
#include "../platforms/desktop/host.h"

int main(int argc, char** argv) {
    using namespace c3d;
    Host host(512,300);
    assert(argc == 2 && host.file(argv[1], kFileAt));
    auto *base = host.at(kFileAt);
    auto *pack = reinterpret_cast<Pack*>(base);
    auto start = std::chrono::steady_clock::now();
    assert(host.set(SetPack,kFileAt) == 45);
    auto elapsed = std::chrono::steady_clock::now() - start;
    printf("45 trees: %lld us on host\n", (long long)std::chrono::duration_cast<std::chrono::microseconds>(elapsed).count());
    for (unsigned i=0; i<pack->meshes; ++i) {
        auto& m = pack->mesh[i];
        assert(m.radius > 0 && m.verts && m.faces);
        unsigned n = i%2 ? 64 : 128;
        assert(m.verts <= n && m.faces <= n*3/2);
        assert(m.splitFace <= n*3/4 && m.faces-m.splitFace <= n*3/4);
        assert(m.vertAt >= C3D_FLORA_END && m.faceAt+m.faces*sizeof(Face) <= C3D_FLORA_END+C3D_FLORA_RAM);
        auto *f = reinterpret_cast<Face*>(base + m.faceAt);
        for (unsigned j=0; j<m.faces; ++j) {
            for (unsigned k : {f[j].a,f[j].b,f[j].c})
                assert(k < m.verts && ((k < m.splitVert) == (j < m.splitFace)));
        }
    }
    assert(memcmp(base+pack->mesh[0].vertAt,base+pack->mesh[44].vertAt,11*sizeof(Vertex)));
    std::vector<uint8_t> snapshot(base,base+C3D_FLORA_END+C3D_FLORA_RAM);
    assert(host.set(SetPack,kFileAt) == 45);
    assert(!memcmp(snapshot.data(),base,snapshot.size()));
    assert(host.file(argv[1],kFileAt));
    assert(host.set(SetPack,kFileAt) == 45);
    assert(!memcmp(snapshot.data(),base,snapshot.size()));
    assert(host.file(argv[1],kFileAt));
    auto end = pack->mesh[44].clipAt;
    pack->mesh[44].clipAt = C3D_FLORA_END;
    assert(!host.set(SetPack,kFileAt));
    assert(!pack->mesh[0].verts);
    pack->mesh[44].clipAt = end;
    assert(host.set(SetPack,kFileAt) == 45);
    assert(!memcmp(snapshot.data(),base,snapshot.size()));
    assert(host.file(argv[1],kFileAt));
    pack->mesh[0].clipAt = C3D_FLORA_END;
    assert(!host.set(SetPack,kFileAt));
}
