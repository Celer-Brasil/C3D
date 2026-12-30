// C3D adapter for Bullet's single-shape callbacks. Only APP1 static GridMap
// boxes carry this tag. The compound tree, masks and exclusions still select
// candidates. Keep ordinary shapes and rotating sweeps on Bullet's paths.
#include "BulletCollision/CollisionShapes/btBoxShape.h"
#include "BulletCollision/CollisionDispatch/btCollisionWorld.h"
#include "BulletCollision/CollisionDispatch/btCollisionObjectWrapper.h"

static bool c3dGridBox(const btCollisionShape* shape) {
    return shape->getShapeType() == BOX_SHAPE_PROXYTYPE &&
           (unsigned(shape->getUserIndex2()) >> 30) == 1;
}

// Clip a segment to three slabs. A negative entrance means we started
// inside, in which case a ray may still enter another cell of this box.
static int gridEntry(const btVector3& p, const btVector3& v, const btVector3& h,
                     unsigned cuts, btScalar& t) {
    btScalar first = -BT_LARGE_FLOAT, last = t;
    int axis = -1;
    for (int k = 0; k < 3; ++k) {
        if (v[k] == 0) {
            if (btFabs(p[k]) >= h[k]) return -1;
            continue;
        }
        btScalar start = h[k] + (v[k] > 0 ? p[k] : -p[k]);
        btScalar speed = btFabs(v[k]);
        btScalar nearT = -start / speed, farT = (2 * h[k] - start) / speed;
        if (nearT > first) { first = nearT; axis = k; }
        if (farT < last) last = farT;
        if (first >= last || last <= 0) return -1;
    }
    if (first >= 0) { t = first; return axis; }
    axis = -1;
    for (int k = 0; cuts && k < 3; ++k, cuts >>= 10) {
        int n = cuts & 1023;
        if (!n || !v[k]) continue;
        btScalar width = 2 * h[k] / (n + 1);
        btScalar start = h[k] + (v[k] > 0 ? p[k] : -p[k]);
        int next = int(start / width) + 1;
        btScalar f = (next * width - start) / btFabs(v[k]);
        if (next <= n && f > 0 && f < last) { axis = k; last = f; }
    }
    t = last;
    return axis;
}

// A hint is just a child index. Always test the current box and segment,
// including internal cell boundaries, before skipping the tree traversal.
bool c3dProbeGridBox(const btCompoundShape& compound, int child, const btTransform& body,
                     const btVector3& from, const btVector3& to) {
    if (unsigned(child) >= unsigned(compound.getNumChildShapes())) return false;
    auto* shape = compound.getChildShape(child);
    if (!c3dGridBox(shape)) return false;
    auto* box = static_cast<const btBoxShape*>(shape);
    auto tr = body * compound.getChildTransform(child);
    auto p = tr.invXform(from);
    btScalar t = 1;
    return gridEntry(p, tr.invXform(to) - p, box->getHalfExtentsWithMargin(),
                     box->getUserIndex2() & 0x3fffffff, t) >= 0;
}

static void gridRayTest(const btCollisionObjectWrapper* target, const btVector3& from,
                        const btVector3& to, btCollisionWorld::RayResultCallback& cb) {
    const auto& tr = target->getWorldTransform();
    auto* box = static_cast<const btBoxShape*>(target->getCollisionShape());
    const btVector3 p = tr.invXform(from), v = tr.invXform(to) - p;
    btScalar t = cb.m_closestHitFraction;
    int k = gridEntry(p, v, box->getHalfExtentsWithMargin(), box->getUserIndex2() & 0x3fffffff, t);
    if (k < 0) return;
    auto normal = tr.getBasis().getColumn(k) * (v[k] > 0 ? -1 : 1);
    btCollisionWorld::LocalRayResult hit(target->getCollisionObject(), nullptr, normal, t);
    cb.addSingleResult(hit, true);
}

static bool gridSweepTest(const btCollisionObjectWrapper* target, const btConvexShape* cast,
                          const btTransform& from, const btTransform& to,
                          btCollisionWorld::ConvexResultCallback& cb) {
    const auto& tr = target->getWorldTransform();
    if (cast->getShapeType() != BOX_SHAPE_PROXYTYPE || !(from.getBasis() == tr.getBasis()) ||
        !(to.getBasis() == tr.getBasis())) return false;
    const auto pad = static_cast<const btBoxShape*>(cast)->getHalfExtentsWithMargin();
    const auto half = static_cast<const btBoxShape*>(target->getCollisionShape())->getHalfExtentsWithMargin();
    const btVector3 p = tr.invXform(from.getOrigin()), v = tr.invXform(to.getOrigin()) - p;
    btScalar t = cb.m_closestHitFraction;
    int k = gridEntry(p, v, half + pad, 0, t);
    if (k < 0) return true;
    btVector3 point = p + t * v;
    point.setMax(-half);
    point.setMin(half);
    point[k] = v[k] > 0 ? -half[k] : half[k];
    auto normal = tr.getBasis().getColumn(k) * (v[k] > 0 ? -1 : 1);
    btCollisionWorld::LocalConvexResult hit(target->getCollisionObject(), nullptr, normal, tr * point, t);
    cb.addSingleResult(hit, true);
    return true;
}
