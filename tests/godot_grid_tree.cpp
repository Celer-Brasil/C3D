#include "grid_tree.h"
#include <BulletCollision/CollisionShapes/btBoxShape.h>
#include <algorithm>
#include <cassert>
#include <vector>

struct Snapshot {
    std::vector<const btDbvtNode*> top, leaves;
    int depth = 0;
    void visit(const btDbvtNode* node, const btDbvtNode* parent = nullptr, int level = 0) {
        assert(node->parent == parent);
        if (level <= 4) top.push_back(node);
        if (node->isleaf()) {
            leaves.push_back(node);
            depth = std::max(depth, level);
            return;
        }
        auto* a = node->childs[0];
        auto* b = node->childs[1];
        btDbvtVolume expected;
        Merge(a->volume, b->volume, expected);
        assert(expected.Mins() == node->volume.Mins());
        assert(expected.Maxs() == node->volume.Maxs());
        visit(a, node, level + 1);
        visit(b, node, level + 1);
    }
};

static void separatedRooms() {
    // The median cut would leave one branch spanning both rooms. A query
    // in the gap should be able to discard both branches immediately.
    constexpr int count = 256, firstRoom = 56;
    std::vector<btDbvtNode> nodes(2 * count - 1);
    std::vector<btDbvtNode*> leaves, storage;
    for (int i = 0; i < count; ++i) {
        auto& leaf = nodes[i];
        leaf.childs[1] = nullptr;
        leaf.dataAsInt = i;
        const int x = i < firstRoom ? i : 10000 + i;
        leaf.volume = btDbvtVolume::FromCE(btVector3(x, 0, 0), btVector3(.5f, .5f, .5f));
        leaves.push_back(&leaf);
        if (i) storage.push_back(&nodes[count + i - 1]);
    }
    auto** next = storage.data();
    auto* root = grid_tree::build(leaves.data(), count, next, 1 << 16);
    root->parent = nullptr;
    assert(next == storage.data() + count - 1);
    assert(root->childs[0]->volume.Maxs().x() < 100);
    assert(root->childs[1]->volume.Mins().x() > 10000);
    Snapshot result;
    result.visit(root);
    assert(result.depth <= 16);
    for (int i = 0; i < count; ++i) assert(result.leaves.at(i) == leaves[i]);

    // With only eight levels available, every level has to split evenly.
    next = storage.data();
    root = grid_tree::build(leaves.data(), count, next, count);
    root->parent = nullptr;
    Snapshot limited;
    limited.visit(root);
    assert(limited.depth == 8 && limited.leaves == result.leaves);
}

int main() {
    separatedRooms();
    btBoxShape box(btVector3(.45f, .45f, .45f));
    for (int count : {1, 63, 64, 65, 1058}) {
        btCompoundShape grid;
        for (int i = 0; i < count; ++i)
            grid.addChildShape(btTransform(btQuaternion::getIdentity(), btVector3(i, 0, 0)), &box);
        Snapshot before;
        before.visit(grid.getDynamicAabbTree()->m_root);
        for (int i = 0; i < 2; ++i) {
            grid_tree::finish(&grid);
            Snapshot after;
            after.visit(grid.getDynamicAabbTree()->m_root);
            assert(before.top == after.top && before.leaves == after.leaves);
            if (count >= 64) assert(after.depth <= 15 && after.depth < before.depth);
            else assert(after.depth == before.depth);
        }
        grid.removeChildShapeByIndex(count / 2);
        assert(grid.getNumChildShapes() == count - 1);
    }
}
