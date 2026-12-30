// Exercise the APP1 rejection test with real Bullet transforms and shapes.
#include <cassert>
#include <cstdint>
#include <random>
#include "BulletCollision/CollisionShapes/btConvexHullShape.h"
#include "BulletCollision/CollisionDispatch/btCollisionObjectWrapper.h"
#include "../platforms/godot/dynamics/hull_triangle.h"

int main() {
    btConvexHullShape cube;
    for (int i = 0; i < 8; ++i)
        cube.addPoint({i & 1 ? 1.f : -1.f, i & 2 ? 1.f : -1.f, i & 4 ? 1.f : -1.f});
    cube.setMargin(.02f);
    btTransform a = btTransform::getIdentity(), b = a;
    btCollisionObjectWrapper body(nullptr, &cube, nullptr, a, -1, -1);
    btCollisionObjectWrapper mesh(nullptr, nullptr, nullptr, b, -1, -1);
    btVector3 t[3];
    auto skip = [&] { return c3dSeparatedTriangle(body, mesh, t, .03f); };
    auto plane = [&](float h) {
        t[0] = {-4, -4, h}; t[1] = {4, -4, h}; t[2] = {0, 4, h};
    };
    plane(3);
    assert(!skip());
    // Host Bullet does an exhaustive support scan. Only the coordinate
    // bound in the header is needed here. hull_support.cpp tests the index.
    uint16_t header[99] = {8, 99};
    header[98] = 1;
    cube.setUserPointer(header);
    assert(skip());
    for (float s : {1.f, -1.f}) {
        plane(s * 1.05f);
        assert(!skip());
        plane(s * 1.06f);
        assert(skip());
        std::swap(t[0], t[1]);
        assert(skip());
        t[0] = {s * 1.06f, -2, 0}; t[1] = {s * 1.06f, 2, 0}; t[2] = {s * 4, 1, 0};
        assert(skip());
        t[0][0] = t[1][0] = s * 1.05f;
        assert(!skip());
        t[0] = t[1] = t[2];
        assert(!skip());
    }

    std::mt19937 gen(543);
    std::uniform_real_distribution<float> u(-1, 1);
    auto v = [&] { return btVector3(u(gen), u(gen), u(gen)); };
    for (int i = 0; i < 20000; ++i) {
        const float radius = i % 2 ? 5000.f : .5f;
        a.setOrigin(v() * radius);
        b.setOrigin(a.getOrigin() + v());
        a.setRotation(btQuaternion(u(gen), u(gen), u(gen)));
        b.setRotation(btQuaternion(u(gen), u(gen), u(gen)));
        // A point in or within the combined margins of the transformed
        // cube is a vertex or the centroid. Neither may be rejected.
        btVector3 p = v();
        if (i % 3) p[i % 3] = 1.04999f;
        p = b.invXform(a(p));
        t[0] = p + v(); t[1] = p + v();
        t[2] = i % 4 ? p * 3 - t[0] - t[1] : p;
        assert(!skip());
    }
}
