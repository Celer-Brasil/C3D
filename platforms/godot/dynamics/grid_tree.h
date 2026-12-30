#pragma once

#include <BulletCollision/BroadphaseCollision/btDbvt.h>
#include <BulletCollision/CollisionShapes/btCompoundShape.h>

// The Godot importer appends shapes in cell order. Bullet's incremental
// tree can become hundreds of levels deep. Reuse every leaf and branch,
// including Bullet's child indices. Keep the left-to-right leaf sequence
// for tied ray hits and for stable contact ordering against convex bodies.
namespace grid_tree {
// Volume of possible centers for a unit-sized probe intersecting this box.
// Expansion also gives thin floors and walls a nonzero search cost.
static btScalar cost(const btDbvtVolume& volume) {
    const auto d = volume.Lengths();
    return (d.x() + 1) * (d.y() + 1) * (d.z() + 1);
}

// Minimize estimated search cost weighted by the number of child shapes.
// Neither partition may exceed the remaining depth or 80% of the input.
// The old branch bounds are dead during the rebuild. Store suffix bounds
// there until we choose the split, without another allocation on the S31.
// Keep the temporary volumes off the recursive build frames.
static __attribute__((noinline)) int split(btDbvtNode** leaves, int count, btDbvtNode** branches, int capacity) {
    if (count < 4) return count / 2;
    const int limit = btMax((count + 4) / 5, count - capacity);
    auto suffix = leaves[count - 1]->volume;
    for (int i = count - 1; i >= limit; --i) {
        Merge(leaves[i]->volume, suffix, suffix);
        if (i <= count - limit) branches[i - 1]->volume = suffix;
    }
    auto prefix = leaves[0]->volume;
    int middle = count / 2;
    btScalar best = BT_LARGE_FLOAT;
    for (int i = 1; i <= count - limit; ++i) {
        Merge(prefix, leaves[i - 1]->volume, prefix);
        if (i < limit) continue;
        btScalar score = cost(prefix) * i + cost(branches[i - 1]->volume) * (count - i);
        if (score < best || (score == best && i == count / 2)) {
            best = score;
            middle = i;
        }
    }
    return middle;
}

static btDbvtNode* build(btDbvtNode** leaves, int count, btDbvtNode**& branches, int capacity) {
    if (count == 1) return leaves[0];
    capacity /= 2;
    int middle = split(leaves, count, branches, capacity);
    auto* node = *branches++;
    auto* left = build(leaves, middle, branches, capacity);
    auto* right = build(leaves + middle, count - middle, branches, capacity);
    left->parent = right->parent = node;
    node->childs[0] = left;
    node->childs[1] = right;
    Merge(left->volume, right->volume, node->volume);
    return node;
}

static void balance(btDbvtNode* root, btDbvtNode** leaves, btDbvtNode** storage, int levels) {
    if (root->isleaf()) return;
    // Keep the first splits. Bullet descends both trees in lockstep
    // while the smaller moving compound still has internal nodes.
    if (levels) {
        balance(root->childs[0], leaves, storage, levels - 1);
        balance(root->childs[1], leaves, storage, levels - 1);
        return;
    }
    // Descend using parent links. Never recurse down the unbalanced input.
    auto* parent = root->parent;
    auto* node = root;
    auto** branches = storage;
    int count = 0;
    do {
        while (node->isinternal()) {
            *branches++ = node;
            node = node->childs[0];
        }
        leaves[count++] = node;
        while (node != root && node == node->parent->childs[1])
            node = node->parent;
        if (node != root) node = node->parent->childs[1];
    } while (node != root);

    // Preorder storage keeps this subtree's root at the same address.
    // At most 16 more levels below the four preserved splits.
    auto* head = build(leaves, count, storage, 1 << 16);
    head->parent = parent;
}

static void finish(btCompoundShape* shape) {
    int count = shape->getNumChildShapes();
    auto* tree = shape->getDynamicAabbTree();
    if (!tree || !tree->m_root || count < 64 || count > 16384 || tree->m_leaves != count) return;
    auto** scratch = new btDbvtNode*[2 * count];
    balance(tree->m_root, scratch, scratch + count, 4);
    delete[] scratch;
}
}
