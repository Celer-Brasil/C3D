// APP1, convex hull vs triangle mesh. The mesh BVH only tests overlapping
// boxes. Before creating a transient dispatch algorithm, try to prove a gap
// along the face normal or an edge normal. An inconclusive test falls
// through to Bullet, including for points within the contact threshold.
static bool c3dSeparatedTriangle(const btCollisionObjectWrapper& body,
                                 const btCollisionObjectWrapper& mesh,
                                 const btVector3 *triangle, btScalar padding) {
    const auto *shape = body.getCollisionShape();
    if (shape->getShapeType() != CONVEX_HULL_SHAPE_PROXYTYPE || !(padding >= 0))
        return false;
    const auto* hull = static_cast<const btConvexHullShape*>(shape);
    const auto *table = static_cast<const uint16_t *>(hull->getUserPointer());
    if (!table || table[1] != 99 || hull->getNumPoints() != table[0])
        return false;
    const auto &a = body.getWorldTransform(), &b = mesh.getWorldTransform();
    const btVector3 delta = b.getOrigin() - a.getOrigin();
    auto vertex = [&](int i) { return b.getBasis() * triangle[i] + delta; };
    const btVector3 p[] = {vertex(0), vertex(1), vertex(2)};
    const btVector3 normal = (p[1] - p[0]).cross(p[2] - p[0]);
    // Use all three projections even when a computed axis is not exactly
    // perpendicular. Transforms are rigid. Pad for the difference between
    // relative coordinates here and Bullet's shifted world coordinates.
    auto magnitude = [](const btVector3& v) {
        return btFabs(v.x()) + btFabs(v.y()) + btFabs(v.z());
    };
    float scale = 1.f + 3.f * table[98] + magnitude(a.getOrigin()) + magnitude(b.getOrigin());
    for (int i = 0; i < 3; ++i)
        scale += magnitude(triangle[i]);
    auto separated = [&](const btVector3& direction) {
        float len2 = direction.length2();
        if (!(len2 > 1e-18f && len2 < 1e30f))
            return false;
        const btVector3 n = direction * (1.f / btSqrt(len2));
        const btVector3 local = n * a.getBasis();
        const btVector3 support = hull->localGetSupportingVertexWithoutMargin(local);
        float boundary = support.dot(local) + hull->getMargin() + padding
                       + 0.00001f * scale;
        return p[0].dot(n) > boundary && p[1].dot(n) > boundary && p[2].dot(n) > boundary;
    };
    if (separated(normal.dot(p[0]) < 0 ? -normal : normal))
        return true;
    for (int i = 0; i < 3; ++i) {
        const btVector3 edge = p[(i+1)%3] - p[i];
        const btVector3 inward = normal.cross(edge);
        if (inward.dot(p[i]) > 0 && separated(inward))
            return true;
    }
    return false;
}
