// Included in the pinned Bullet unity file after btDbvtBroadphase.cpp.
// C3D owns the DBVT and opts in only its static, response-free sensors.
// User index 3 is -1 for ordinary objects, -2 before the first full update,
// then the UID of the proxy whose expanded AABB has already been installed.
static bool c3dRefreshArea(btCollisionObject *object, btBroadphaseInterface *bp) {
#if DBVT_BP_PREVENTFALSEUPDATE
#error Review the DBVT stage transition before upgrading Bullet
#endif
    int cached = object->getUserIndex3();
    if (cached == -1 || !object->isStaticObject() || object->hasContactResponse())
        return false;
    auto *proxy = static_cast<btDbvtProxy *>(object->getBroadphaseHandle());
    if (cached != proxy->getUid() || proxy->stage == btDbvtBroadphase::STAGECOUNT) {
        // A new shape, space or collision filter creates a new proxy.
        object->setUserIndex3(proxy->getUid());
        return false;
    }
    // An unchanged bound is already contained by the leaf. Preserve the
    // bookkeeping of setAabb's no-refit path: skipping it entirely would
    // migrate sensors into the fixed tree and reorder other contact pairs.
    auto *tree = static_cast<btDbvtBroadphase *>(bp);
    ++tree->m_updates_call;
    listremove(proxy, tree->m_stageRoots[proxy->stage]);
    proxy->stage = tree->m_stageCurrent;
    listappend(proxy, tree->m_stageRoots[proxy->stage]);
    return true;
}
