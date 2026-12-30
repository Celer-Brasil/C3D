"""Pinned physics dependencies. Build the same sources for Node and CLRN RV32."""

import argparse
import concurrent.futures
import errno
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CACHE = ROOT / "build/dynamics"
DEPS = {
    "box2d": ("erincatto/box2d", "v2.4.1", "9ebbbcd960ad424e03e5de6e66a40764c16f51bc", "LICENSE"),
    "bullet": ("bulletphysics/bullet3", "3.25", "2c204c49e56ed15ec5fcfa71d199ab6d6570b3f5", "LICENSE.txt"),
    "jolt": ("jrouwe/JoltPhysics", "v5.3.0", "0373ec0dd762e4bc2f6acdb08371ee84fa23c6db", "LICENSE"),
}


def dependency(name):
    repo, tag, revision, _ = DEPS[name]
    path = CACHE / name
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            subprocess.run(
                [
                    "git",
                    "clone",
                    "--depth=1",
                    "--filter=blob:none",
                    "--sparse",
                    "-b",
                    tag,
                    f"https://github.com/{repo}.git",
                    tmp,
                ],
                check=True,
            )
            subprocess.run(
                ["git", "sparse-checkout", "set", *(["Jolt"] if name == "jolt" else ["src", "include"])],
                cwd=tmp,
                check=True,
            )
            try:
                Path(tmp).rename(path)
            except OSError as exc:
                # A second export may have installed the same pinned checkout.
                if exc.errno not in (errno.EEXIST, errno.ENOTEMPTY):
                    raise
    if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=path, text=True).strip() != revision:
        raise ValueError(f"Revisão incorreta em {path}, esperada {revision}")
    return path


def sdk_module():
    path = Path(os.environ.get("CELEROS_ROOT", ROOT.parent / "CelerOS")) / "tools/native/build_core.py"
    if not path.is_file():
        raise ValueError("Defina CELEROS_ROOT com o caminho do CelerOS")
    spec = importlib.util.spec_from_file_location("clrn", path)
    sdk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sdk)
    return sdk


def scalar_arch(sdk):
    # Shared by both harts on the S31. Only explicit guarded code issues XespV
    # instructions, after checking the hart and the buffer alignment.
    return sdk.RV_S31.split("_xesploop")[0]


def cached_source(path, source):
    directory = CACHE / hashlib.sha256(source.encode()).hexdigest()[:20]
    directory.mkdir(exist_ok=True)
    target = directory / path.name
    if not target.exists():
        with tempfile.NamedTemporaryFile("w", dir=directory, delete=False) as out:
            out.write(source)
        Path(out.name).replace(target)
    return target


def godot_vehicle_source(path):
    """Adapt the pinned Bullet 3.25 vehicle solver for VehicleBody3D."""
    name = "BulletDynamics/Vehicle/btRaycastVehicle.cpp"
    vehicle = (path.parent / name).read_text()
    # VehicleBody3D applies each wheel's brake independently. Suspension
    # starts a radius above the hard point but keeps the same ray endpoint.
    changes = (
        (" / btScalar(numWheelsOnGround);", ";"),
        ("castRay(source, target, rayResults)",
         "castRay(source - wheel.m_wheelsRadius * wheel.m_raycastInfo.m_wheelDirectionWS, target, rayResults)"),
        ("btScalar proj = fwd.dot(", """if (wheel.m_steering != 0)
                fwd = fwd.rotate(btVector3(0,1,0), wheel.m_steering);
            btScalar proj = fwd.dot("""),
        ("btScalar proj2 = fwd.dot(vel);", "btScalar proj2 = fwd.safeNormalize().dot(vel);"),
    )
    for marker, replacement in changes:
        if vehicle.count(marker) != 1:
            raise ValueError("Bullet: implementação de veículo desconhecida")
        vehicle = vehicle.replace(marker, replacement)
    include = f'#include "{name}"'
    unity = path.read_text()
    if unity.count(include) != 1:
        raise ValueError("Bullet: unidade de veículo desconhecida")
    # Compact the vehicle and joint implementations on the S31 while
    # preserving full optimisation for island traversal and impulse solving.
    start = '#include "BulletDynamics/ConstraintSolver/btConeTwistConstraint.cpp"'
    end = '#include "BulletDynamics/ConstraintSolver/btSequentialImpulseConstraintSolver.cpp"'
    if unity.count(start) != 1 or unity.count(end) != 1 or unity.index(end) <= unity.index(start):
        raise ValueError("Bullet: ordem das unidades de restrição desconhecida")
    push = '#ifdef C3D_JOBS\n#pragma GCC push_options\n#pragma GCC optimize ("Os")\n#endif\n'
    pop = '\n#ifdef C3D_JOBS\n#pragma GCC pop_options\n#endif\n'
    unity = unity.replace(start, push + start).replace(end, pop + end)
    vehicle = "// C3D adaptation of Bullet 3.25\n" + push + vehicle + pop
    return cached_source(path, unity.replace(include, vehicle))


def pin_header(path):
    # All Box2D translation units and the bridge must see the same joint size.
    header = path / "include/box2d/b2_revolute_joint.h"
    source = header.read_text()
    marker = "float m_axialMass;"
    if source.count(marker) != 1:
        raise ValueError("Box2D: declaração de pino desconhecida")
    return cached_source(header, source.replace(marker, marker + """
public:
    // C3D: exported pin settings and the velocity bias for the current tick.
    float c3dBias = 0, c3dSoftness = 0;
    float c3dRate = 0, c3dMaxBias = 0, c3dLimitSpeed = 0, c3dAccumulated = 0;
    b2Vec2 c3dCorrection;"""))


def godot_box_source(path):
    """Adapt the pinned Box2D sources in the build cache, preserving the checkout."""
    if path.name not in ("b2_collide_polygon.cpp", "b2_island.cpp", "b2_contact.cpp", "b2_contact_solver.cpp", "b2_revolute_joint.cpp", "b2_wheel_joint.cpp", "b2_distance_joint.cpp"):
        return path
    source = path.read_text()
    if path.name == "b2_island.cpp":
        # Godot damps the incoming velocity before integrating the current force.
        start = source.index("// Integrate velocities.")
        end = source.index("w += h * b->m_invI * b->m_torque;", start)
        force = source[start:source.index(";", end) + 1]
        tail = "w *= 1.0f / (1.0f + h * b->m_angularDamping);"
        source = (source[:start] + """// C3D: GodotPhysics2D integration order.
            v *= b2Max(0.0f, 1.0f - h * b->m_linearDamping);
            w *= b2Max(0.0f, 1.0f - h * b->m_angularDamping);
            """ + force + source[source.index(tail, end) + len(tail):])
    elif path.name == "b2_collide_polygon.cpp":
        # Clip the tangent interval against the real ledge. Keep the normal
        # skin for broadphase and TOI, without extending the lever arm.
        for vertex in ("v11", "v12"):
            old = f"b2Dot(tangent, {vertex}) + totalRadius"
            if source.count(old) != 1:
                raise ValueError("Box2D: recorte poligonal desconhecido")
            source = source.replace(old, f"b2Dot(tangent, {vertex})")
    elif path.name == "b2_contact.cpp":
        # Previous and current witnesses can both belong to the deeper
        # corner. Collapse that pair into a single non-singular constraint.
        marker = "listener->PreSolve(this, &oldManifold);"
        if source.count(marker) != 1:
            raise ValueError("Box2D: atualização do contato desconhecida")
        source = source.replace(marker, marker + """
        if (IsEnabled() && m_manifold.pointCount == 2 &&
            m_fixtureA->GetType() == b2Shape::e_polygon && m_fixtureB->GetType() == b2Shape::e_polygon) {
            b2WorldManifold wm;
            GetWorldManifold(&wm);
            // Godot visits the two incident vertices in tangent order.
            // Keep Box2D's clip order when one endpoint is the ledge.
            if (m_manifold.points[0].id.cf.typeA == m_manifold.points[1].id.cf.typeA &&
                b2Cross(wm.points[1]-wm.points[0],wm.normal)>0) {
                b2Swap(m_manifold.points[0],m_manifold.points[1]);
                b2Swap(wm.separations[0],wm.separations[1]);
            }
            bool a = bodyA->GetType() == b2_staticBody && m_manifold.type == b2Manifold::e_faceA;
            bool b = bodyB->GetType() == b2_staticBody && m_manifold.type == b2Manifold::e_faceB;
            b2Body* box = a ? bodyB : bodyA;
            if (oldManifold.pointCount==2 && (a || b) && box->m_invI && !box->IsBullet() && !m_restitution) {
                int deep = wm.separations[0] < wm.separations[1] ? 0 : 1;
                b2Transform old;
                box->m_sweep.GetTransform(&old, 0);
                const b2Vec2& corner = m_manifold.points[deep].localPoint;
                b2Vec2 travel = box->GetWorldPoint(corner) - b2Mul(old, corner);
                float shift = b2Abs(b2Cross(travel,wm.normal));
                if (shift > 0.01f && shift < 0.015f &&
                    wm.separations[1-deep] - wm.separations[deep] > b2_epsilon &&
                    (oldManifold.points[0].id.key == m_manifold.points[deep].id.key ||
                     oldManifold.points[1].id.key == m_manifold.points[deep].id.key)) {
                    m_manifold.points[0] = m_manifold.points[deep];
                    m_manifold.pointCount = 1;
                }
            }
        }""")
    elif path.name == "b2_contact_solver.cpp":
        # Keep the skin for broadphase and continuous detection, but compute
        # polygon pair separation from the faces drawn in Godot.
        source = source.replace("pc->radiusA = radiusA;", """bool polygons = shapeA->GetType() == b2Shape::e_polygon &&
                shapeB->GetType() == b2Shape::e_polygon;
            pc->radiusA = polygons ? 0 : radiusA;""")
        source = source.replace("pc->radiusB = radiusB;", "pc->radiusB = polygons ? 0 : radiusB;")
        # Keep the lever arms on the two respective faces. The Box2D
        # midpoint changes tangential torque on penetrating polygons.
        marker = "vcp->rB = worldManifold.points[j] - cB;"
        source = source.replace(marker, marker + """
            if (!radiusA && !radiusB) {
                auto gap = 0.5f * worldManifold.separations[j] * vc->normal;
                vcp->rA -= gap;
                vcp->rB += gap;
            }""")
        marker = "if (vRel < -vc->threshold)"
        source = source.replace(marker, """if (!radiusA && !radiusB && vc->restitution) {
                auto* contact = m_contacts[vc->contactIndex];
                auto* a = contact->GetFixtureA()->GetBody();
                auto* b = contact->GetFixtureB()->GetBody();
                auto before = b->GetLinearVelocity() + b2Cross(b->GetAngularVelocity(),vcp->rB)
                            - a->GetLinearVelocity() - b2Cross(a->GetAngularVelocity(),vcp->rA);
                vcp->velocityBias = -vc->restitution * b2Dot(vc->normal,before);
            } else """ + marker)
        marker = "// Solve tangent constraints first because non-penetration is more important"
        if source.count(marker) != 1:
            raise ValueError("Box2D: iteração de atrito desconhecida")
        source = source.replace(marker, """// Godot samples both speeds before applying either impulse.
        if (!m_positionConstraints[i].radiusA && !m_positionConstraints[i].radiusB) {
            for (int j=0; j<pointCount; ++j) {
                auto& p = vc->points[j];
                b2Vec2 dv = vB + b2Cross(wB,p.rB) - vA - b2Cross(wA,p.rA);
                float load = b2Max(0.f,p.normalImpulse + p.normalMass*(p.velocityBias-b2Dot(dv,normal)));
                float shear = b2Clamp(p.tangentImpulse + p.tangentMass*(vc->tangentSpeed-b2Dot(dv,tangent)),
                                      -friction*load,friction*load);
                auto impulse = (load-p.normalImpulse)*normal + (shear-p.tangentImpulse)*tangent;
                p.normalImpulse=load; p.tangentImpulse=shear;
                vA -= mA*impulse; wA -= iA*b2Cross(p.rA,impulse);
                vB += mB*impulse; wB += iB*b2Cross(p.rB,impulse);
            }
            m_velocities[indexA].v=vA; m_velocities[indexA].w=wA;
            m_velocities[indexB].v=vB; m_velocities[indexB].w=wB;
            continue;
        }
        """ + marker)
        # After storing the physical impulses, solve positional bias over
        # the entire island. Reuse the polygon rows (no second allocation).
        # At this point the bodies still hold their pre-integration poses.
        start = source.index("void b2ContactSolver::StoreImpulses()")
        end = source.index("\n}", start)
        source = source[:end] + """
    bool correct = false;
    for (int i=0; i<m_count; ++i) {
        auto& pc = m_positionConstraints[i];
        if (pc.radiusA || pc.radiusB) continue;
        auto& vc = m_velocityConstraints[i];
        auto* contact = m_contacts[vc.contactIndex];
        auto* a = contact->GetFixtureA();
        auto* b = contact->GetFixtureB();
        if (a->GetBody()->IsBullet() || b->GetBody()->IsBullet()) continue;
        b2WorldManifold wm;
        wm.Initialize(contact->GetManifold(),a->GetBody()->GetTransform(),0,b->GetBody()->GetTransform(),0);
        for (int j=0; j<vc.pointCount; ++j) {
            auto& p = vc.points[j];
            p.velocityBias = 0.8f * b2Max(-wm.separations[j]-0.003f,0.f);
            correct |= p.velocityBias > 0;
            pc.localPoints[j].SetZero(); // accumulated angular + centre impulses
        }
        pc.pointCount = 0; // skip Box2D's later projection on these rows
    }
    if (!correct) return;
    for (int k=0; k<m_step.velocityIterations; ++k) for (int i=0; i<m_count; ++i) {
        auto& pc = m_positionConstraints[i];
        if (pc.pointCount) continue;
        auto& vc = m_velocityConstraints[i];
        auto* contact = m_contacts[vc.contactIndex];
        auto* a = contact->GetFixtureA()->GetBody();
        auto* b = contact->GetFixtureB()->GetBody();
        auto& x = m_positions[pc.indexA];
        auto& y = m_positions[pc.indexB];
        float im = pc.invMassA + pc.invMassB;
        for (int j=0; j<vc.pointCount; ++j) {
            auto& p = vc.points[j];
            auto& acc = pc.localPoints[j];
            float u = b2Cross(p.rA,vc.normal), v = b2Cross(p.rB,vc.normal);
            float gap = p.velocityBias - b2Dot((y.c-b->GetWorldCenter())-(x.c-a->GetWorldCenter()),vc.normal)
                      - (y.a-b->GetAngle())*v + (x.a-a->GetAngle())*u;
            float push = b2Max(-acc.x,gap*p.normalMass);
            acc.x += push;
            float extra = b2Max(-acc.y,(gap-push*(im+u*u*pc.invIA+v*v*pc.invIB))/im);
            acc.y += extra;
            x.c -= ((push+extra)*pc.invMassA)*vc.normal;
            y.c += ((push+extra)*pc.invMassB)*vc.normal;
            x.a -= push*u*pc.invIA;
            y.a += push*v*pc.invIB;
        }
    }""" + source[end:]
    elif path.name == "b2_distance_joint.cpp":
        # A tagged DampedSpringJoint2D applies Hooke's impulse once, then
        # dissipates relative anchor velocity at each solver iteration.
        init = "if (m_stiffness > 0.0f && m_minLength < m_maxLength)"
        solve = "if (m_stiffness > 0.0f)"
        if source.count(init) != 1 or source.count(solve) != 1:
            raise ValueError("Box2D: implementação de mola desconhecida")
        source = source.replace(init, """if (m_userData.pointer) {
            const b2Vec2 push = (data.step.dt * m_stiffness * (m_length-m_currentLength)) * m_u;
            vA -= m_invMassA * push;
            wA -= m_invIA * b2Cross(m_rA,push);
            vB += m_invMassB * push;
            wB += m_invIB * b2Cross(m_rB,push);
            // Compute 1-exp(-x) by range reduction, also on freestanding RV32.
            float x = b2Clamp(m_damping * data.step.dt * invMass, 0.f, 20.f);
            int halves = 0;
            while (x > 0.125f) { x *= 0.5f; ++halves; }
            m_gamma = x*(1-x*(0.5f-x*(1.f/6-x*(1.f/24-x/120))));
            while (halves--) m_gamma *= 2-m_gamma;
            m_bias = m_impulse = 0;
        } else """ + init)
        source = source.replace(solve, """if (m_userData.pointer) {
            const b2Vec2 relative = vB+b2Cross(wB,m_rB)-vA-b2Cross(wA,m_rA);
            const float error = b2Dot(relative,m_u)-m_bias;
            m_bias = error*(1-m_gamma);
            const b2Vec2 drag = (-m_mass*m_gamma*error)*m_u;
            vA -= m_invMassA*drag;
            wA -= m_invIA*b2Cross(m_rA,drag);
            vB += m_invMassB*drag;
            wB += m_invIB*b2Cross(m_rB,drag);
        } else """ + solve)
    elif path.name == "b2_wheel_joint.cpp":
        # A GrooveJoint2D lets the slider cross the endpoint, then corrects
        # the error by its bias each step. Its spring is always disabled.
        start = source.index("void b2WheelJoint::SolveVelocityConstraints")
        end = source.index("bool b2WheelJoint::SolvePositionConstraints", start)
        velocity = source[start:end]
        term = "b2Max(C, 0.0f)"
        if velocity.count(term) != 2:
            raise ValueError("Box2D: implementação de trilho desconhecida")
        velocity = velocity.replace(term, "(m_userData.pointer ? C * m_damping : b2Max(C, 0.0f))")
        velocity = velocity.replace("m_axialMass * (Cdot", "(m_userData.pointer && C > 0 ? 0 : m_axialMass) * (Cdot")
        # Drop the cached end-stop impulses when returning inside the groove.
        source = source[:start] + velocity + source[end:].replace(
            "if (m_enableLimit)", "if (m_enableLimit && !m_userData.pointer)", 1)
        source = source.replace("m_translation = b2Dot(m_ax, d);", """m_translation = b2Dot(m_ax, d);
            if (m_userData.pointer) m_lowerImpulse = m_upperImpulse = 0;""")
    else:
        # Godot pins apply the angular velocity error as an impulse on each
        # iteration, in kg*pixel^2/s. The bridge uses 100 pixels per metre.
        # Untagged Box2D joints keep their normal effective mass and warm start.
        # Godot corrects the anchor offset in the velocity iterations. A
        # second position pass would erase the strain transmitted down a chain.
        marker = "m_axialMass = iA + iB;"
        source = source.replace(marker, """if (m_userData.pointer) {
            m_K.ex.x += c3dSoftness;
            m_K.ey.y += c3dSoftness;
            c3dCorrection = (c3dBias * data.step.inv_dt) *
                ((data.positions[m_indexB].c + m_rB) - (data.positions[m_indexA].c + m_rA));
            if (m_enableLimit) {
                b2Vec2 delta = (data.positions[m_indexB].c - b2Mul(qB, m_localCenterB)) -
                               (data.positions[m_indexA].c - b2Mul(qA, m_localCenterA));
                b2Vec2 dir = b2MulT(b2Rot(m_referenceAngle), delta);
                float angle = b2Atan2(dir.y, dir.x);
                float error = angle - b2Clamp(angle, m_lowerAngle, m_upperAngle);
                c3dLimitSpeed = b2Clamp(c3dRate * data.step.inv_dt * error, -c3dMaxBias, c3dMaxBias);
                if (b2Abs(c3dLimitSpeed) <= 1e-5f) c3dAccumulated = 0;
            }
        }
        """ + marker)
        # Sample the relative anchor speed before applying angular impulses.
        # The angular accumulator uses kg*m^2/s divided by 100^2 because
        # Godot applies inverse inertia twice (once inside apply_torque_impulse).
        point = "b2Vec2 impulse = m_K.Solve(-Cdot);"
        limit = "if (m_enableLimit && fixedRotation == false)"
        motor = "if (m_enableMotor && fixedRotation == false)"
        if source.count(point) != 1 or source.count(limit) != 2 or source.count(motor) != 1:
            raise ValueError("Box2D: implementação de limite angular desconhecida")
        source = source.replace(limit, "if (!m_userData.pointer && m_enableLimit && !fixedRotation)")
        source = source.replace(motor, "if (!m_userData.pointer && m_enableMotor && !fixedRotation)")
        source = source.replace(point, """if (m_userData.pointer) {
            if ((m_enableLimit || m_enableMotor) && !fixedRotation) {
                float speed = wB - wA + c3dLimitSpeed - (m_enableMotor ? m_motorSpeed : 0);
                float cap = data.step.dt * m_maxMotorTorque * 0.0001f;
                float old = c3dAccumulated;
                c3dAccumulated = b2Clamp(old - speed * m_axialMass * 0.0001f,
                    c3dLimitSpeed < -1e-5f ? 0 : -cap, c3dLimitSpeed > 1e-5f ? 0 : cap);
                wA -= iA * iA * (c3dAccumulated - old);
                wB += iB * iB * (c3dAccumulated - old);
            }
            Cdot += c3dCorrection + c3dSoftness * m_impulse;
        }
        b2Vec2 impulse = m_K.Solve(-Cdot);""")
        position = "// Solve point-to-point constraint.\n\t{"
        if source.count(position) != 1 or source.count(marker) != 1:
            raise ValueError("Box2D: correção de âncora desconhecida")
        source = source.replace(position, "if (!m_userData.pointer)\n\t{")
    return cached_source(path, "// C3D adaptation of Box2D 2.4.1\n" + source)


def sliding_boxes(src, unity):
    # A four-point manifold must discard stale points before it reduces
    # the new support polygon. Otherwise a translated box can lose half
    # its support for one tick and gain a spurious angular impulse.
    path = "BulletCollision/CollisionDispatch/btBoxBoxCollisionAlgorithm.cpp"
    include = f'#include "{path}"'
    code = (src / path).read_text()
    detect = "detector.getClosestPoints(input, *resultOut, dispatchInfo.m_debugDraw);"
    refresh = "resultOut->refreshContactPoints();"
    if code.count(detect) != 1 or code.count(refresh) != 1 or unity.count(include) != 1:
        raise ValueError("Bullet: atualização de contatos de caixa desconhecida")
    code = code.replace(refresh, "if (!support) " + refresh)
    code = code.replace(detect, """// C3D: refresh once, before clipping a moving box against static geometry.
    const bool support = body0Wrap->getCollisionObject()->isStaticObject() !=
                         body1Wrap->getCollisionObject()->isStaticObject();
    if (support && m_ownManifold) resultOut->refreshContactPoints();
    // Keep speculative witnesses within the configured Jolt distance.
    if (m_manifoldPtr->getContactProcessingThreshold() == .02f &&
        body0Wrap->getCollisionObject()->hasContactResponse() &&
        body1Wrap->getCollisionObject()->hasContactResponse()) {
        m_manifoldPtr->setContactBreakingThreshold(.02f);
        input.m_maximumDistanceSquared = .02f * .02f;
    }
    """ + detect)
    unity = unity.replace(include, code)
    # Keep coplanar vertices through clipping when the transformed distance
    # differs by less than a Q16.16 position unit. The solver still sees the
    # signed separation and rejects separating motion.
    path = "BulletCollision/CollisionDispatch/btBoxBoxDetector.cpp"
    include = f'#include "{path}"'
    code = (src / path).read_text()
    if code.count("if (dep[cnum] >= 0)") != 1 or unity.count(include) != 1:
        raise ValueError("Bullet: recorte de faces desconhecido")
    # Pass the gap into SAT, including the non-unit cross-product axes.
    # Preserve positive distances so the solver limits only closing speed.
    for old, new, count in [
        ("int maxc, dContactGeom*", "btScalar gap, int maxc, dContactGeom*", 2),
        ("maxc, contact, skip,", "input.m_maximumDistanceSquared == .02f*.02f ? .02f : 0.f, maxc, contact, skip,", 1),
        ("if (s2 > 0) return 0;", "if (s2 > gap) return 0;", 1),
        ("if (s2 > SIMD_EPSILON) return 0;", "if (s2 > SIMD_EPSILON + gap) return 0;", 1),
        ("s2 /= l;", "s2 /= l; if (gap && s2 > gap) return 0;", 1),
        ("s2 * fudge_factor > s", "s2 * (s2 > 0 ? 1.f / fudge_factor : fudge_factor) > s", 1),
        ("if (dep[cnum] >= 0)", "if (dep[cnum] >= -btMax(gap, 1.f/65536))", 1),
    ]:
        if code.count(old) != count:
            raise ValueError(f"Bullet: eixo de separação desconhecido {old}")
        code = code.replace(old, new)
    return unity.replace(include, code)


def compound_bounds(src, unity):
    """Reuse Bullet's transformed AABB while traversing the other tree."""
    path = "BulletCollision/CollisionDispatch/btCompoundCompoundCollisionAlgorithm.cpp"
    include = f'#include "{path}"'
    code = (src / path).read_text()
    # MycollideTT compares consecutive nodes in the larger tree against
    # the very same leaf of the smaller one. The relative transform and
    # threshold are immutable throughout that call. Keep the original
    # arithmetic and traversal order, including ties between contacts.
    edits = {
        "static DBVT_INLINE bool MyIntersect(const btDbvtAabbMm& a,":
            "static DBVT_INLINE btDbvtAabbMm c3dBound(",
        "return Intersect(a, newb);": "return newb;",
        "int treshold = btDbvt::DOUBLE_STACKSIZE - 4;": """
        int treshold = btDbvt::DOUBLE_STACKSIZE - 4;
        const btDbvtNode* previous = nullptr;
        btDbvtAabbMm bound;""",
        "if (MyIntersect(p.a->volume, p.b->volume, xform, distanceThreshold))": """
            if (p.b != previous)
            {
                previous = p.b;
                bound = c3dBound(p.b->volume, xform, distanceThreshold);
            }
            if (Intersect(p.a->volume, bound))""",
    }
    if unity.count(include) != 1 or any(code.count(k) != 1 for k in edits):
        raise ValueError("Bullet: travessia de formas compostas desconhecida")
    for before, after in edits.items():
        code = code.replace(before, after)
    return unity.replace(include, "// C3D: reuse the last transformed compound bound\n" + code)


def grid_boxes(src, unity):
    path = "BulletCollision/CollisionDispatch/btCollisionWorld.cpp"
    include = f'#include "{path}"'
    code = (src / path).read_text()
    cache = os.environ.get("C3D_AREA_BOUNDS", "1")
    if cache not in ("0", "1"):
        raise ValueError("C3D_AREA_BOUNDS deve ser 0 ou 1")
    if cache == "1":
        update = "updateSingleAabb(colObj);"
        if code.count(update) != 1:
            raise ValueError("Bullet: atualização de limites desconhecida")
        code = (HERE / "area_bounds.h").read_text() + "\n" + code.replace(
            update, "if (!c3dRefreshArea(colObj, getBroadphase())) " + update
        )
    # A compound mesh needs two indices. All meshes built by C3D have a
    # single subpart. Preserve the triangle and pass the child in shapePart.
    marker = "const btScalar result = m_userCallback->addSingleResult(r, b);"
    if code.count(marker) != 2:
        raise ValueError("Bullet: subformas de consulta desconhecidas")
    code = code.replace(marker, """if (r.m_localShapeInfo->m_shapePart >= 0)
                            r.m_localShapeInfo->m_shapePart = m_i;
                        """ + marker)
    hooks = {
        "collisionObjectWrap": """if (c3dGridBox(collisionShape)) {
            gridRayTest(collisionObjectWrap, rayFromTrans.getOrigin(), rayToTrans.getOrigin(), resultCallback);
            return;
        }""",
        "colObjWrap": """if (!allowedPenetration && c3dGridBox(collisionShape) &&
            gridSweepTest(colObjWrap, castShape, convexFromTrans, convexToTrans, resultCallback)) return;""",
    }
    for wrapper, hook in hooks.items():
        marker = f"const btTransform& colObjWorldTransform = {wrapper}->getWorldTransform();"
        if code.count(marker) != 1 or unity.count(include) != 1:
            raise ValueError("Versão do Bullet incompatível com as caixas do GridMap")
        code = code.replace(marker, marker + "\n    " + hook)
    return unity.replace(include, (HERE / "grid_box.h").read_text() + "// C3D: GridMap queries\n" + code)


def area_guards(src, unity):
    # Keep the pair, algorithm and manifold in their original order. Removing
    # broadphase pairs changes the order in which Bullet solves other bodies.
    path = "BulletCollision/CollisionDispatch/btConvexConvexAlgorithm.cpp"
    include = f'#include "{path}"'
    source = (src / path).read_text()
    marker = "resultOut->setPersistentManifold(m_manifoldPtr);"
    if source.count(marker) != 1 or unity.count(include) != 1:
        raise ValueError("Versão do Bullet incompatível com os filtros de Area3D")
    hook = """
    // C3D: APP1 can prove some Area3D callbacks have no effect for a
    // particular script. Only skip response-free, persistent sensor pairs.
    if (m_ownManifold) {
        auto skip = [](const btCollisionObject* a, const btCollisionObject* b) {
            const unsigned id = b->getUserIndex();
            return !a->hasContactResponse() && id < 32 &&
                   !(unsigned(a->getUserIndex2()) & (1u << id));
        };
        auto *a = body0Wrap->getCollisionObject(), *b = body1Wrap->getCollisionObject();
        if (skip(a, b) || skip(b, a)) return;
    }
"""
    return unity.replace(include, source.replace(marker, marker + hook))


def triangle_guard(src, unity):
    path = "BulletCollision/CollisionDispatch/btConvexConcaveCollisionAlgorithm.cpp"
    include = f'#include "{path}"'
    code = (src / path).read_text()
    marker = "btTriangleShape tm(triangle[0], triangle[1], triangle[2]);"
    if code.count(marker) != 1 or unity.count(include) != 1:
        raise ValueError("Versão do Bullet incompatível com a projeção de triângulos")
    hook = """
        if (!m_resultOut->m_closestPointDistanceThreshold &&
            c3dSeparatedTriangle(*m_convexBodyWrap, *m_triBodyWrap, triangle,
                m_collisionMarginTriangle + m_manifoldPtr->getContactBreakingThreshold()))
            return;
        """
    helper = (HERE / "hull_triangle.h").read_text()
    deps = '#include "BulletCollision/CollisionShapes/btConvexHullShape.h"\n'
    deps += '#include "BulletCollision/CollisionDispatch/btCollisionObjectWrapper.h"\n'
    return unity.replace(include, deps + helper + "// C3D: conservative triangle filter\n"
                         + code.replace(marker, hook + marker))


def hull_support(src, unity, indexed=False):
    """Replace only the three support scans in the pinned Bullet unity file."""
    header = (HERE / "hull_support.h").read_text()
    if indexed:
        header = "#define C3D_HULL_INDEX 1\n" + header
        guard = os.environ.get("C3D_HULL_TRIANGLES", "1")
        if guard not in ("0", "1"):
            raise ValueError("C3D_HULL_TRIANGLES deve ser 0 ou 1")
        if guard == "1":
            unity = triangle_guard(src, unity)
    for name, calls in (("btConvexShape", 1), ("btConvexHullShape", 2)):
        path = f"BulletCollision/CollisionShapes/{name}.cpp"
        include = f'#include "{path}"'
        code = (src / path).read_text()
        for direction in ("vec", "scaled"):
            code = code.replace(f"{direction}.maxDot(", f"c3dHullMaxDot({direction}, ")
        if indexed:
            if name == "btConvexShape":
                # The point-cloud path calls the same helper without an index.
                code = code.replace("int numPoints, const btVector3& localScaling)",
                                    "int numPoints, const btVector3& localScaling, const void* index = nullptr)")
                code = code.replace("convexHullShape->getLocalScalingNV());",
                                    "convexHullShape->getLocalScalingNV(), convexHullShape->getUserPointer());")
                code = code.replace("c3dHullMaxDot(vec, points, numPoints, maxDot)",
                                    "c3dHullMaxDot(vec, points, numPoints, maxDot, index)")
            else:
                for var in ("maxDot", "newDot"):
                    end = f"m_unscaledPoints.size(), {var});"
                    code = code.replace(end, end.removesuffix(");") + ", getUserPointer());")
            if code.count("getUserPointer()") != calls:
                raise ValueError("Não foi possível ligar o índice convexo ao Bullet")
        if code.count("c3dHullMaxDot(") != calls or unity.count(include) != 1:
            raise ValueError("Versão do Bullet incompatível com o suporte convexo da C3D")
        unity = unity.replace(include, "// C3D: adapted hull support scan\n" + code)
    return header + "\n" + unity


def compile_sources(
    engines, host=False, library_only=False, vehicles=False, deform=False, *, bullet_kib=1536,
    profile_steps=False, hull_index=False, lto=False,
):
    if not 512 <= bullet_kib <= 1536:
        raise ValueError("C3D_APP_BULLET_KIB deve estar entre 512 e 1536")
    deps = {name: dependency(name) for name in engines}
    sdk = None if host else sdk_module()
    tc = None if host else sdk.find_toolchain(True)
    optimize = os.environ.get("C3D_DYNAMICS_OPT", "2" if len(engines) == 2 else "s")
    if optimize not in ("s", "2"):
        raise ValueError("C3D_DYNAMICS_OPT deve ser s ou 2")
    cxx = "g++" if host else tc["g++"]
    flags = [
        "-DNDEBUG",
        "-std=c++17",
        "-fno-exceptions",
        "-fno-rtti",
        "-fno-strict-aliasing",
        "-ffunction-sections",
        "-fdata-sections",
        "-I",
        str(HERE),
    ]
    if host:
        flags += ["-fPIC", "-O2", "-I", os.environ.get("NODE_INCLUDE", "/usr/include/node")]
    else:
        flags += (
            [f for f in sdk.COMMON_FLAGS if f != "-ffreestanding"]
            + sdk.CXX_FLAGS
            + sdk.RV_FLAGS
            + [
                "-march=" + scalar_arch(sdk),
                "-O" + optimize,
                "-falign-functions=4",
                "-DC3D_CLRN",
                "-fno-math-errno",
                "-fsingle-precision-constant",
            ]
        )
    jobs = not host and "box2d" in engines and "bullet" in engines
    if jobs:
        flags += ["-DC3D_JOBS", "-I", str(Path(sdk.HERE) / "common")]
    sources = [HERE / "box_heap.c"] if jobs else []
    for name, path in deps.items():
        src = path / "src"
        if name == "box2d":
            flags += ["-DC3D_BOX", "-I", str(path / "include"), "-I", str(src)]
            sources += [godot_box_source(p) for p in sorted(src.rglob("*.cpp"))
                        if host or p.name != "b2_settings.cpp"]
        elif name == "bullet":
            flags += ["-DC3D_BULLET", "-DBT_NO_PROFILE", "-I", str(src)]
            # The stock triangle distance promotes to double on RV32F. Generate a
            # marked local variant using Bullet's scalar type, never edit upstream.
            gjk = "BulletCollision/NarrowPhaseCollision/btGjkPairDetector.cpp"
            original = (src / "btBulletCollisionAll.cpp").read_text()
            adapted = (
                (src / gjk)
                .read_text()
                .replace("double u, v, w", "btScalar u, v, w")
                .replace("double s, t, dist", "btScalar s, t, dist")
            )
            flags += ["-I", str((src / gjk).parent)]
            flags += ["-I", str(src / "BulletCollision/CollisionDispatch")]
            original = area_guards(src, original)
            original = sliding_boxes(src, original)
            original = grid_boxes(src, original)
            original = compound_bounds(src, original)
            original = original.replace(
                '#include "' + gjk + '"', "// C3D adaptation for single precision\n" + adapted
            )
            if not host:
                scan = os.environ.get("C3D_HULL_SCAN", "1" if optimize == "s" else "0")
                if scan not in ("0", "1"):
                    raise ValueError("C3D_HULL_SCAN deve ser 0 ou 1")
                if scan == "1":
                    flags += ["-I", str(src / "BulletCollision/CollisionShapes")]
                    original = hull_support(src, original, hull_index)
                # A local EPA object needs ~19 KiB on RV32. The S31 main task
                # already carries the interpreter and convex cast frames. One
                # synchronous Bullet dispatcher per CLRN module owns this buffer.
                epa_path = "BulletCollision/NarrowPhaseCollision/btGjkEpa2.cpp"
                epa = (src / epa_path).read_text()
                if epa.count("EPA epa;") != 1 or original.count('#include "' + epa_path + '"') != 1:
                    raise ValueError("A versão de Bullet não permite mover o EPA para a BSS")
                epa = epa.replace(
                    "EPA epa;",
                    """// C3D: reconstruct the temporary in module BSS.
            static_assert(__is_trivially_destructible(EPA));
            alignas(EPA) static unsigned char storage[sizeof(EPA)];
            EPA& epa = *::new (storage) EPA;""",
                )
                original = "#include <new>\n" + original.replace('#include "' + epa_path + '"', epa)
            # Concurrent exports may select different scans. Never overwrite
            # the unity file between computing its object key and compiling.
            unity = CACHE / hashlib.sha256(original.encode()).hexdigest()[:20]
            unity.mkdir(exist_ok=True)
            unity /= "bullet_host.cpp" if host else "bullet_rv.cpp"
            with tempfile.NamedTemporaryFile("w", dir=unity.parent, delete=False) as out:
                out.write(original)
            Path(out.name).replace(unity)
            dynamics = src / "btBulletDynamicsAll.cpp"
            if host or vehicles:
                dynamics = godot_vehicle_source(dynamics)
            # Compile rigid-body integration separately so the sequential
            # solver can still use fused multiply-adds on the S31.
            rigid = "BulletDynamics/Dynamics/btRigidBody.cpp"
            include = f'#include "{rigid}"'
            code = dynamics.read_text()
            if code.count(include) != 1:
                raise ValueError("Unidade de corpos rígidos do Bullet desconhecida")
            dynamics = cached_source(dynamics, code.replace(include, ""))
            # The linker keeps the first weak definition of out-of-line
            # Bullet vector helpers. Prefer the non-fused implementation.
            sources += [src / rigid, unity, dynamics]
            sources += [
                src / "LinearMath" / f"{x}.cpp"
                for x in (
                    "btAlignedAllocator",
                    "btVector3",
                    "btGeometryUtil",
                    "btConvexHull",
                    "btConvexHullComputer",
                    "btPolarDecomposition",
                    "btThreads",
                    "btQuickprof",
                )
            ]
        else:
            flags += ["-I", str(path)]
            sources += [HERE / "jolt_probe.cpp"]
    if not library_only:
        # Supply the remaining non-fused vector helpers before Bullet.
        sources.insert(0, HERE / "world.cpp")
        if host:
            sources += [HERE / "host.cpp"]
        else:
            sources += [HERE / "port.cpp", Path(sdk.HERE) / "runtime.c"]
    folder = CACHE / ("host" if host else "rv")
    folder.mkdir(exist_ok=True)
    version = subprocess.check_output([cxx, "--version"])

    pin = pin_header(deps["box2d"]) if "box2d" in engines else None

    def compile_one(src):
        args = [cxx, *flags]
        if "box2d" in engines and (src.name == "world.cpp" or src.name.startswith("b2_")):
            args += ["-I", str(deps["box2d"] / "include/box2d"), "-include", str(pin)]
        if src.name in ("b2_collide_polygon.cpp", "b2_island.cpp", "b2_contact.cpp", "b2_contact_solver.cpp", "b2_revolute_joint.cpp", "b2_wheel_joint.cpp", "b2_distance_joint.cpp"):
            args += ["-I", str(deps["box2d"] / "src/dynamics")]
        # One rounding in a dot product or in the world inertia tensor
        # can change which corner supports a stack on FMA targets.
        if src.name in ("world.cpp", "btRigidBody.cpp") and "bullet" in engines:
            args.append("-ffp-contract=off")
        # Near a tie a single rounding can change the supported corner.
        if src.name in ("b2_contact.cpp", "b2_collision.cpp", "b2_collide_polygon.cpp", "b2_contact_solver.cpp", "b2_island.cpp"):
            args.append("-ffp-contract=off")
        if src.name in ("btRigidBody.cpp", "btBulletDynamicsAll.cpp"):
            # Bullet's linear damping path supports Godot coefficients > 1/s.
            args.append("-DBT_USE_OLD_DAMPING_METHOD")
            if host or vehicles:
                args += ["-I", str(deps["bullet"] / "src/BulletDynamics/Vehicle")]
        if src.name == "port.cpp" and "bullet" in engines:
            args.append(f"-DC3D_BULLET_KIB={bullet_kib}")
        if src.name == "world.cpp" and (vehicles or host) and "bullet" in engines:
            args.append("-DC3D_VEHICLES")
        # Prevent speculative references to Bullet's desktop serializer.
        if not host and optimize != "s":
            args += ["-fno-devirtualize", "-fno-devirtualize-speculatively"]
        if src.name == "world.cpp" and (deform or host) and "bullet" in engines:
            args.append("-DC3D_DEFORM")
        if profile_steps and not host and "bullet" in engines and src.name == "world.cpp":
            args.append("-DC3D_PROFILE_STEPS")
        # Keep the mixed native package within the S31 code budget. Compact
        # setup and shape operations without changing the contact solver.
        if jobs and (src.name in ("b2_world.cpp", "b2_body.cpp", "b2_fixture.cpp", "b2_joint.cpp",
                                 "b2_contact_manager.cpp", "b2_broad_phase.cpp", "b2_world_callbacks.cpp")
                     or src.name.startswith("b2_") and src.name.endswith(("_shape.cpp", "_joint.cpp"))):
            args.append("-Os")
        if jobs and deform and src.name in (
            "b2_time_of_impact.cpp", "b2_collide_edge.cpp", "b2_distance.cpp",
        ):
            args.append("-Os")
        if jobs and src.name == "world.cpp":
            args += ["-march=" + sdk.RV_S31]
            # The renderer shares the 512 KiB package budget with physics.
            # Compact the bridge and contact adapters. Bullet and Box2D
            # solver units retain the selected optimisation.
            args.append("-Os")
        if src.suffix == ".c":
            args = [
                tc["gcc"],
                *sdk.COMMON_FLAGS,
                *sdk.RV_FLAGS,
                "-march=" + scalar_arch(sdk),
                "-Os",
                "-I",
                str(sdk.HERE),
                "-ffunction-sections",
                "-fdata-sections",
            ]
        if lto:
            args += ["-flto=auto", "-fno-devirtualize-speculatively"]
        if not host:
            args.append("-fstack-usage")
        inputs = src.read_bytes()
        if src.name == "world.cpp":
            inputs += (HERE / "queries.h").read_bytes()
            inputs += (HERE / "statistics.h").read_bytes()
        if src.name == "world.cpp" and "bullet" in engines:
            inputs += (HERE / "contacts.h").read_bytes()
            inputs += (HERE / "grid_tree.h").read_bytes()
            inputs += (HERE / "sliding_face.h").read_bytes()
            inputs += (HERE / "jolt_face.h").read_bytes()
            inputs += (HERE / "joint_rows.h").read_bytes()
            if deform or host:
                inputs += (HERE / "deform.h").read_bytes()
            if vehicles or host:
                inputs += (HERE / "vehicle.h").read_bytes()
        if src.name == "box_heap.c":
            inputs += (Path(sdk.HERE) / "runtime.c").read_bytes()
        if jobs and src.name in ("port.cpp", "world.cpp"):
            inputs += (Path(sdk.HERE) / "common/celer_io.h").read_bytes()
        key = hashlib.sha256(version + repr((args, DEPS)).encode() + inputs).hexdigest()[:20]
        target = folder / (src.stem + "-" + key + ".o")
        if not target.is_file():
            with tempfile.NamedTemporaryFile(dir=folder, delete=False) as f:
                temp = Path(f.name)
            try:
                subprocess.run([*args, "-c", src, "-o", temp], check=True)
                if not host and not lto:
                    temp.with_suffix(".su").replace(target.with_suffix(".su"))
                temp.replace(target)
            finally:
                temp.unlink(missing_ok=True)
                temp.with_suffix(".su").unlink(missing_ok=True)
        if not host and not lto and src.stem == "bullet_rv":
            # Guard against future toolchains silently inlining large EPA buffers
            # into the call chain used by kinematic sweeps.
            report = target.with_suffix(".su").read_text()
            frames = [
                int(line.split("\t")[1])
                for line in report.splitlines()
                if "btGjkEpaSolver2::Penetration(" in line
            ]
            if not frames or max(frames) > 4096:
                raise ValueError(f"Uso de pilha do EPA fora do orçamento na S31: {frames}")
        return target

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        objects = list(pool.map(compile_one, sources))
    return sdk, tc, objects


def build(engines, output, host=False, vehicles=False, deform=False):
    sdk, tc, objects = compile_sources(engines, host, vehicles=vehicles, deform=deform)
    if host:
        subprocess.run(["g++", "-shared", "-Wl,--gc-sections", "-o", output, *objects], check=True)
        return
    link_module(engines, output, sdk, tc, objects)


class AppSizeError(ValueError):
    """An otherwise valid APP1 module exceeds MAX_NATIVE_FILE."""


def check_app_size(image, total):
    # CelerOS applies MAX_NATIVE_FILE to main.clrn, including the header
    # and runtime relocation sites, before it opens the executable.
    free = 512 * 1024 - total
    if free < 0:
        raise AppSizeError(
            f"APP1: main.clrn excede 512 KiB em {-free} B "
            f"({image} B de imagem + {total - image} B de cabeçalho e relocações)"
        )
    return free


def check_lto_stack(folder):
    # With LTO the EPA implementation is usually inlined into calcPenDepth.
    # Inspect the final RV32 frames, not the compiler's intermediate objects.
    reports = list(folder.glob("*.ltrans.su"))
    frames = []
    for report in reports:
        for line in report.read_text().splitlines():
            name, size, *_ = line.split("\t")
            if (("btGjkEpaPenetrationDepthSolver.cpp" in name and ":calcPenDepth" in name)
                    or ":Penetration" in name):
                frames.append(int(size))
    if not frames or max(frames) > 4096:
        raise ValueError(f"Uso de pilha do EPA com LTO fora do orçamento na S31: {frames}")


def link_module(engines, output, sdk, tc, objects, *, app=False, lto=False):
    entry_name = "core_app" if app else "core_world"
    # The SDK's standard script has no constructor array. Box2D needs it for
    # b2_sizeMap. Retain the SDK's architecture, relocation parser and v2 ABI.
    with tempfile.TemporaryDirectory(dir=CACHE) as folder:
        tmp = Path(folder)
        elf = tmp / "world.elf"
        script = tmp / "world.ld"
        script.write_text("""SECTIONS {
 . = 0;
 .text : { *(.text .text.*) }
 .rodata : ALIGN(16) { *(.rodata .rodata.* .srodata .srodata.*) }
 .data : ALIGN(16) {
    *(.data .data.*)
    . = ALIGN(4);
    __init_begin = .;
    KEEP(*(SORT_BY_INIT_PRIORITY(.init_array.*))) KEEP(*(.init_array))
    __init_end = .;
 }
 .bss (NOLOAD) : ALIGN(16) { *(.bss .bss.*) *(COMMON) }
}
""")
        args = [
            tc["g++"],
            *sdk.RV_FLAGS,
            "-march=" + scalar_arch(sdk),
            "-nostdlib",
            "-Wl,--no-relax,--wrap=malloc,--wrap=free",
            f"-Wl,--emit-relocs,--build-id=none,--gc-sections,-e,{entry_name},-T," + str(script),
            "-o",
            elf,
            *objects,
            "-lgcc",
        ]
        if lto:
            # GCC may create these libc and libgcc calls after symbol pruning.
            args += ["-Os", "-flto=auto", "-flto-partition=one", "-fstack-usage",
                     "-fno-math-errno", "-fsingle-precision-constant",
                     "-Wl,-u,memset,-u,memcpy,-u,memmove,-u,memcmp,-u,__clzsi2,-u,__floatundisf"]
        subprocess.run(args, check=True)
        if lto:
            check_lto_stack(tmp)
        sections = sdk.sections(tc["readelf"], elf)
        for name, (_, size) in sections.items():
            if size and name not in (".text", ".rodata", ".data", ".bss"):
                raise ValueError(f"Seção incompatível com CLRN: {name}")
        raw = tmp / "world.bin"
        subprocess.run([tc["objcopy"], "-O", "binary", elf, raw], check=True)
        image = raw.read_bytes()
        # The link is explicitly --no-relax. libgcc still carries linker
        # hints next to PC-relative calls. Keep rejecting all absolute HI/LO.
        sdk.RV_RELATIVE.add("R_RISCV_RELAX")
        sites = sdk.absolute_relocs(tc["readelf"], elf, sections, tc["nm"], True)
        if len(sites) > sdk.MAX_RELOCS or any(off % 4 or off + 4 > len(image) for off, _ in sites):
            raise ValueError("Relocações inválidas na física")
        reloc = b"".join(struct.pack("<I", off | (kind << 31)) for off, kind in sites)
        symbols = subprocess.check_output([tc["nm"], "-n", elf], text=True)
        (entry,) = [int(s.split()[0], 16) for s in symbols.splitlines() if s.endswith(" T "+entry_name)]
        bss, size = sections[".bss"]
        if entry % 4 or entry >= sections[".text"][1] or bss < len(image):
            raise ValueError("Layout CLRN inválido")
        if app:
            check_app_size(len(image), sdk.HEADER_SIZE + len(image) + len(reloc))
        if len(image) > 512 * 1024 or bss + size > 4 * 1024 * 1024:
            raise ValueError(f"Física acima do limite CLRN: {len(image)} B, imagem e BSS {bss + size} B")
        if app:
            jobs = os.environ.get("C3D_APP_JOBS", "1")
            if jobs not in ("0", "1"):
                raise ValueError("C3D_APP_JOBS deve ser 0 ou 1")
            abi = b"APP1" + bytes(8) + (b"JOB1" if jobs == "1" else bytes(4))
        else:
            abi = b"CIO1" + bytes(8) + b"JOB1" if len(engines) == 2 else bytes(16)
        header = struct.pack(
            sdk.HEADER_FMT,
            sdk.MAGIC,
            sdk.HEADER_SIZE,
            len(image),
            sdk.CHIPS["esp32s31"],
            sdk.API_LEVEL,
            1,
            entry,
            *([0] * 7),
            bss,
            size,
            sdk.HEADER_SIZE + len(image),
            len(sites),
            1,
            0,
            hashlib.sha256(image + reloc).digest(),
            abi,
        )
        Path(output).write_bytes(header + image + reloc)
        print(f"CLRN {engines}: {len(image)} B + {size} B BSS, {len(sites)} relocs")


def licenses(engines, folder):
    Path(folder, "physics-licenses.json").write_text(
        json.dumps({name: (dependency(name) / DEPS[name][3]).read_text() for name in engines}, indent=2)
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("engines", nargs="+", choices=DEPS)
    parser.add_argument("--host", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out:
        build(args.engines, args.out, args.host)
    else:
        compile_sources(args.engines, args.host, True)
