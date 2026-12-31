// A box landing flat on a single triangle needs a support polygon on the
// first step. A lone GJK witness away from the center can tip it and turn
// the following contacts into a second impact. Leave edges and tilted
// faces to Bullet. The convex/concave callback has set the part and face.
static bool c3dBoxOnTriangle(const btCollisionObjectWrapper& convex,
                             const btCollisionObjectWrapper& mesh,
                             const btVector3* triangle, btManifoldResult& result) {
    if (convex.getCollisionShape()->getShapeType() != BOX_SHAPE_PROXYTYPE)
        return false;
    const auto& a = convex.getWorldTransform();
    const auto& b = mesh.getWorldTransform();
    const btVector3 center = b.invXform(a.getOrigin());
    const btVector3 offset = center - triangle[0];
    const btVector3 normal = (triangle[1] - triangle[0]).cross(triangle[2] - triangle[0]);
    if (normal.length2() <= SIMD_EPSILON * SIMD_EPSILON)
        return false;
    btVector3 n = normal.normalized();
    if (n.dot(offset) < 0) n = -n;
    const btVector3 up = b.getBasis() * n;
    const btVector3 local = up * a.getBasis();
    const int axis = local.absolute().maxAxis();
    if (btFabs(local[axis]) < 1 - SIMD_EPSILON)
        return false;
    const auto* box = static_cast<const btBoxShape*>(convex.getCollisionShape());
    const btVector3 half = box->getHalfExtentsWithMargin();
    const btScalar distance = n.dot(offset) - half[axis];
    if (distance > result.getPersistentManifold()->getContactBreakingThreshold())
        return true;
    const int u = (axis + 1) % 3, v = (axis + 2) % 3;
    const btVector3 x = (a.getBasis().getColumn(u) * b.getBasis()) * half[u];
    const btVector3 y = (a.getBasis().getColumn(v) * b.getBasis()) * half[v];
    // Require the entire projected rectangle to be inside all three edges.
    for (int i = 0; i < 3; ++i) {
        const btVector3 edge = triangle[(i + 1) % 3] - triangle[i];
        const btVector3 inward = normal.cross(edge);
        if (inward.dot(center - triangle[i]) < btFabs(inward.dot(x)) + btFabs(inward.dot(y)))
            return false;
    }
    const btVector3 p = center - n * n.dot(offset);
    for (int i = 0; i < 4; ++i)
        result.addContactPoint(up, b * (p + ((i & 1) ? x : -x) + ((i & 2) ? y : -y)), distance);
    return true;
}
