"""Native APP1 export for the CelerOS S31 game profile."""

import json
import math
import os
import re
import shutil
import subprocess
import sys
from itertools import groupby
from pathlib import Path

from PIL import Image

from . import audio, lights
from .ir import METHODS, MATH_METHODS, SPACE_METHODS, TEXT_METHODS, LIST_METHODS, DERIVED, Emitter, Script, quote
from .prototypes import Prototypes

HERE = Path(__file__).resolve().parent
KINDS = """Node Node2D Sprite2D Control Timer TextureButton HSlider Button CheckBox HSeparator VSeparator Label ColorRect
Panel PanelContainer ScrollContainer GridContainer TextureRect MarginContainer VBoxContainer HBoxContainer CenterContainer
SubViewportContainer SubViewport AnimationPlayer Camera2D Area2D CollisionShape2D""".split()
SPATIAL_KINDS = """Node3D GridMap StaticBody3D RigidBody3D VehicleBody3D VehicleWheel3D Area3D CollisionShape3D MeshInstance3D
Camera3D SpringArm3D Marker3D Skeleton3D RayCast3D ShapeCast3D WorldEnvironment ReflectionProbe SpotLight3D DirectionalLight3D OmniLight3D
PinJoint3D HingeJoint3D SliderJoint3D ConeTwistJoint3D Generic6DOFJoint3D
Path3D CSGBox3D CSGSphere3D CSGCylinder3D CSGTorus3D CSGPolygon3D CSGMesh3D CSGCombiner3D AnimatableBody3D""".split()
SPACE_UI = "AnimationTree AudioStreamPlayer AudioStreamPlayer3D".split()
SPACE_PROPS = """z rotation mass freeze sleeping linear_velocity angular_velocity enabled target_position
playing transform origin basis global_position global_transform top_level""".split()
PROPS = """name position size visible disabled button_pressed texture_normal text theme_type_variation
wait_time time_left paused value min_value max_value step x y pressed button_index toggle_mode action_mode""".split()
SIGNALS = "gui_input pressed toggled value_changed timeout area_entered area_exited button_down button_up".split()
HOOKS = "_ready @implicit_ready @implicit_new _process _physics_process".split()


def named_accessors(source, members):
    """GDNC lists inline accessors as @field_setter but named ones as normal functions."""
    for line in source.splitlines():
        match = re.match(r"^(?:@\w+(?:\([^)]*\))?\s+)*var\s+(\w+)\b([^#]*)", line)
        if not match or match[1] not in members:
            continue
        tail = match[2].rsplit(":", 1)[-1]
        if not re.fullmatch(r"\s*(?:get|set)\s*=\s*\w+\s*(?:,\s*(?:get|set)\s*=\s*\w+\s*)?", tail):
            continue
        for kind, method in re.findall(r"\b(get|set)\s*=\s*(\w+)", tail):
            yield match[1], kind, method


def extract(project, paths, work):
    compiler = os.environ.get("GDNC", "gdnc")
    if not shutil.which(compiler):
        raise ValueError(
            "Defina GDNC com o executável do compilador GDNC rc6.6 para Godot 4.8."
        )
    path = work / "scripts.json"
    result = subprocess.run(
        [
            compiler,
            "--headless",
            "--path",
            project,
            "-s",
            HERE / "extract.gd",
            "--",
            path,
            *paths,
        ],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=90,
    )
    if result.returncode or "ERROR:" in result.stdout or not path.exists():
        raise ValueError("GDNC: " + result.stdout[-3000:])
    return json.loads(path.read_text())


def make_atlas(path):
    # RLE in display order. A single decode at boot keeps large, mostly empty
    # sprite sheets out of the executable image size limit.
    def words():
        with Image.open(path) as image:
            rgb = image.convert("RGB")
        pixels = (
            rgb.get_flattened_data()
            if hasattr(rgb, "get_flattened_data")
            else rgb.getdata()
        )
        for r, g, b in pixels:
            yield (r >> 3) << 11 | (g >> 2) << 5 | (b >> 3)

    data = []
    for color, group in groupby(words()):
        n = sum(1 for _ in group)
        while n:
            count = min(65535, n)
            data.append(str((count << 16) | color) + "u")
            n -= count
    return ",\n".join(",".join(data[i : i + 16]) for i in range(0, len(data), 16))


def enum(names):
    return {name: i for i, name in enumerate(names, 1)}


def needs_basis_snapshot(ir):
    for line in ir.splitlines():
        if (
            "type=Transform3D " in line or "=Transform3D(" in line
            or "global_transform" in line
            or "get_camera_transform " in line or ".get_transform " in line
            or ".set_transform " in line
            or "global_position" in line
            or "top_level" in line
        ):
            return True
        if "Basis" not in line:
            continue
        if "get_named target=temp[" in line and ":Basis name=basis source=" in line:
            continue
        if re.search(
            r"get_named target=.*:Vector3 name=[xyz] source=temp\[\d+\]:Basis$", line
        ):
            continue
        return True
    return False


def spatial_capacity(data):
    """Count the static floor. Dynamically created nodes still need headroom."""
    automatic = "C3D_APP_NODES" not in os.environ
    capacity = int(os.environ.get("C3D_APP_NODES", "192"))
    if not 1 <= capacity <= 768:
        raise ValueError("C3D_APP_NODES deve estar entre 1 e 768")

    def count(n):
        return 1 + sum(count(child) for child in n.get("children", ()))

    # Dynamic rigid templates can all coexist with the largest level. Reserve
    # their children too when scaling beyond the legacy default automatically.
    # PackedScene.instantiate builds the replacement before add_child chooses
    # the oldest live body. Its old subtree is freed at the deferred flush.
    replacement = int(os.environ.get("C3D_APP_RECYCLE") == "1")
    instances = sum(
        count(root) * (len(root["shifts"]) + replacement) for root in data["scenes"].values()
        if root.get("rigid_template") and "shifts" in root
    )
    if data.get("composition"):
        minimum = 1 + len(data["globals"]) + sum(
            count(n) for n in data["scenes"].values() if not n.get("rigid_template")
        )
        if automatic:
            capacity = min(768, max(capacity, minimum + instances))
    for path, scene in data["scenes"].items():
        minimum = len(data["globals"]) + count(scene)
        if automatic and not scene.get("rigid_template"):
            minimum += instances
            capacity = min(768, max(capacity, minimum))
        if minimum > capacity:
            raise ValueError(f"{path}: precisa de {minimum} nós, C3D_APP_NODES={capacity}")
    return capacity


RAY_GETTERS = {
    "get_collision_point", "get_collision_normal", "get_collider",
    "get_collider_rid", "get_collider_shape", "get_collision_face_index",
}


class Project:
    def __init__(self, data, dumps):
        if data.get("errors"):
            raise ValueError("\n".join(data["errors"]))
        self.spatial = bool(data.get("bullet"))
        self.composition = self.spatial and bool(data.get("composition"))
        # Direct transform.basis.x/y/z reads need only the object's rotation.
        # A basis copied into a variable, composed or written back must instead
        # carry its own snapshot. Avoid three extra floats per Variant otherwise.
        self.audio = self.spatial and bool(data.get("sounds"))
        self.basis = self.audio or self.spatial and any(
            needs_basis_snapshot(ir) for ir in dumps.values()
        )
        if data.get("box2d"):
            raise ValueError("APP1 ainda não liga mundos Box2D")
        def has_kind(node, kind):
            return node["type"] == kind or any(has_kind(c, kind) for c in node.get("children", []))

        roots = [*data["scenes"].values(), *data.get("constructors", {}).values()]
        def moving_mesh(n):
            return (n.get("mesh_motion") and "mesh_slot" in n) or any(
                moving_mesh(c) for c in n.get("children", [])
            )

        self.moving_copies = self.spatial and any(moving_mesh(n) for n in roots)
        self.basis |= self.moving_copies or self.composition
        self.preserve_grid_faces = any(has_kind(n, "ShapeCast3D") for n in roots)
        def parameters(node):
            yield from node.get("tree_parameters", {})
            for child in node.get("children", []):
                yield from parameters(child)

        self.tree_parameters = {key for n in roots for key in parameters(n)}
        self.grid_rays = any(has_kind(n, "RayCast3D") for n in roots)
        self.texture_progress = any(has_kind(n, "TextureProgressBar") for n in roots)
        self.progress = self.texture_progress or any(has_kind(n, "ProgressBar") for n in roots)
        self.node_types = KINDS + (["ProgressBar"] if self.progress else [])
        self.touch_buttons = any(has_kind(n, "TouchScreenButton") for n in roots)
        if self.touch_buttons:
            self.node_types.append("TouchScreenButton")
        self.canvas_layers = any(has_kind(n, "CanvasLayer") for n in roots)
        if self.touch_buttons or self.canvas_layers:
            self.node_types.append("CanvasLayer")
        if self.texture_progress:
            self.node_types.append("TextureProgressBar")
        self.nine_patch = data.get("nine_patch", False)
        if self.nine_patch:
            self.node_types.append("NinePatchRect")
        if self.spatial:
            self.node_types += SPACE_UI + SPATIAL_KINDS
        self.fields = PROPS + (SPACE_PROPS if self.spatial else [])
        if self.touch_buttons:
            self.fields.extend(["action", "passby_press"])
        self.modulation = data.get("modulation", False) or any("modulate" in ir for ir in dumps.values())
        if self.modulation:
            self.fields.extend(["modulate", "self_modulate"])
        self.lamps = self.spatial and lights.active(data.get("renderer", {}))
        def walk(n):
            yield n
            for child in n.get("children", ()):
                yield from walk(child)

        multi_camera = self.spatial and len(data.get("renderer", {}).get("cameras", [])) > 1
        if multi_camera:
            for root in roots:
                for n in walk(root):
                    if n.get("fixed_camera"):
                        n["live_camera"] = True
            self.basis = True
        self.live_meshes = self.spatial and any(n.get("live_mesh") for root in roots for n in walk(root))
        if self.live_meshes:
            self.basis = True
        self.ocean = self.spatial and any(n.get("c3d_ocean") for root in roots for n in walk(root))
        self.sway = self.spatial and any(n.get("c3d_sway") for root in roots for n in walk(root))
        self.atmosphere = self.spatial and any("c3d_atmosphere" in n for root in roots for n in walk(root))
        self.astar = self.spatial and any("AStar3D" in ir for ir in dumps.values())
        self.spring_arms = self.spatial and any(has_kind(n, "SpringArm3D") for n in roots)
        self.live_fov = self.spatial and (self.spring_arms or multi_camera or any(" name=fov " in ir for ir in dumps.values()))
        if self.live_fov:
            self.fields.append("fov")
        if self.spatial:
            self.node_types.append("AudioListener3D")
        if self.audio:
            self.fields.extend(["stream", "pitch_scale", "volume_db"])
        self.sky = self.spatial and bool(data.get("sky_materials"))
        if self.sky:
            self.fields.extend(["environment", "sky", "sky_material", "fog_light_color", "sdfgi_enabled"])
        self.rotation_degrees = self.spatial and any(" name=rotation_degrees " in ir for ir in dumps.values())
        if self.rotation_degrees:
            self.fields.append("rotation_degrees")
        self.live_sun = self.lamps and (self.rotation_degrees or any(
            " name=light_color " in ir for ir in dumps.values()
        ))
        if self.live_sun:
            self.fields.append("light_color")
            data["renderer"]["live_sun"] = True

        tracks = {
            track[2] for root in roots for n in walk(root)
            for clip in n.get("clips", {}).values() for track in clip["tracks"]
        }
        # A Label can start upright and receive its first rotation in _ready.
        # Don't pull glyph transforms into a 3D game that only rotates bodies.
        def writes_label_angle(ir):
            return (re.search(r"set_named target=\S+:Label name=rotation ", ir)
                    or (" extends Label\n" in ir and "set_member name=rotation " in ir)
                    or (not self.spatial and " name=rotation " in ir))

        self.label_rotation = data.get("label_rotation", False) or (
            any(n["type"] == "Label" for root in roots for n in walk(root))
            and any(writes_label_angle(ir) for ir in dumps.values())
        )
        if self.label_rotation:
            if not self.spatial:
                self.fields.append("rotation")
            self.fields.append("pivot_offset_ratio")
        self.forces = self.spatial and any(
            any(field in ir for ir in dumps.values()) or
            any(any(n.get(field, ())) for root in roots for n in walk(root) if n.get("spatial"))
            for field in ("constant_force", "constant_torque")
        )
        if self.forces:
            self.fields.extend(["constant_force", "constant_torque"])
        probes = sum(n["type"] == "ReflectionProbe" for root in roots for n in walk(root))
        if probes:
            self.basis = True
        self.billboards = any("billboard3" in n for root in roots for n in walk(root))
        if self.billboards:
            self.basis = True
            self.fields.append("transparency")
        self.mesh_scale = self.spatial and "mesh_scale" in tracks
        if self.mesh_scale:
            self.fields.append("mesh_scale")
        if self.lamps:
            self.fields += ["light_energy", "shadow_enabled"]
            if "omni_range" in tracks or any(n.get("body_lamp") for root in roots for n in walk(root)):
                self.fields.append("omni_range")
                data["renderer"]["moving_omni"] = True

        def character(n):
            return n["type"] == "CharacterBody3D" or any(
                character(c) for c in n.get("children", [])
            )

        self.character = self.spatial and any(
            character(scene) for scene in data["scenes"].values()
        )
        self.methods = METHODS | (SPACE_METHODS if self.spatial else set())
        if self.audio:
            self.methods.update("get_bus_index get_bus_volume_linear set_bus_volume_linear set_bus_mute is_bus_mute".split())
        self.vehicles = self.spatial and any(has_kind(n, "VehicleBody3D") for n in roots)
        if self.vehicles:
            self.basis = True
            self.fields.extend(
                "engine_force brake steering wheel_radius wheel_rest_length wheel_friction_slip "
                "wheel_roll_influence suspension_stiffness suspension_travel suspension_max_force "
                "damping_compression damping_relaxation use_as_traction use_as_steering".split()
            )
            self.methods.update(
                "get_rpm is_in_contact get_skidinfo get_contact_body get_contact_point get_contact_normal".split()
            )
        self.scripts = [Script(k, dumps[k]) for k in data["scripts"]]
        calls = {
            fields.get("function", fields.get("method", "")).split(".")[-1]
            for script in self.scripts
            for fn in script.functions
            for _, _, fields in fn.lines
        }
        # 2D scalar and Vector2 math lives in math.h without libm. Link the
        # whole switch once any routine is used so every M_ case compiles.
        self.math = not self.spatial and bool(calls & MATH_METHODS)
        if self.math:
            self.methods.update(MATH_METHODS)
        # String and container methods live in their own headers; each is linked
        # only when the project calls something from it.
        self.text, self.lists = bool(calls & TEXT_METHODS), bool(calls & LIST_METHODS)
        self.json = bool(calls & {"parse", "parse_string", "stringify", "get_data"})
        if self.json:
            self.methods.update(("parse", "parse_string", "stringify", "get_data"))
        mode_methods = {"get_process_mode", "set_process_mode", "can_process"}
        mode_access = any("process_mode" in ir for ir in dumps.values())
        modes = {n.get("process_mode", 0) for root in roots for n in walk(root)}
        collisions = self.spatial or any(has_kind(n, 'Area2D') for n in roots)
        self.physics_modes = collisions and (
            4 in modes or mode_access or any("disable_mode" in ir for ir in dumps.values()))
        if self.physics_modes:
            self.fields.append("disable_mode")
            self.methods.update(("set_disable_mode", "get_disable_mode"))
        self.process_modes = bool(calls & mode_methods or modes - {0} or mode_access or self.physics_modes)
        if self.process_modes:
            self.methods.update(mode_methods)
        callbacks = set("""set_process is_processing set_physics_process is_physics_processing
            set_process_input is_processing_input set_process_unhandled_input is_processing_unhandled_input""".split())
        self.process_flags = bool(calls & callbacks)
        if self.process_flags:
            self.methods.update(callbacks)
        self.methods.update(("set_pause", "is_paused", "set_paused", "get_current_scene"))
        self.gradients = {}
        self.methods.add("sample")
        self.dynamic_ink = "add_theme_color_override" in calls or bool({"font_ink", "outline_ink"} & tracks)
        if self.dynamic_ink:
            self.fields.extend(["font_ink", "outline_ink"])
            self.methods.add("add_theme_color_override")
        self.methods.update(calls & {"remap", "add_theme_color_override"})
        edges = {"is_action_just_pressed", "is_action_just_released"}
        self.action_edges = bool(calls & edges)
        if self.action_edges:
            self.methods.update(edges)
        self.ray_hits = self.grid_rays and bool(calls & RAY_GETTERS)
        self.force_ray = self.grid_rays and "force_raycast_update" in calls
        if self.ray_hits:
            self.methods.update(RAY_GETTERS)
        if self.force_ray:
            self.methods.add("force_raycast_update")
        if self.ray_hits or self.force_ray:
            self.basis = True
        self.dynamic_rays = "instantiate" in calls or bool(data.get("constructors"))
        self.methods.add("is_touchscreen_available")
        if self.touch_buttons:
            self.methods.update(("is_pressed", "is_action_just_pressed", "is_action_just_released"))
        if self.spring_arms:
            self.basis = True
            self.fields.extend(("spring_length", "margin", "collision_mask", "near"))
            self.methods.update("get_hit_length set_length get_length set_margin get_margin "
                                "set_collision_mask get_collision_mask add_excluded_object "
                                "remove_excluded_object clear_excluded_objects".split())
        self.integration = self.spatial and any("_integrate_forces" in ir for ir in dumps.values())
        if self.integration:
            self.basis = True
            self.methods.add("get_gravity")
        self.clip_queue = self.spatial and any("AnimationPlayer.queue " in ir for ir in dumps.values())
        self.labels3 = self.spatial and any(has_kind(n, "Label3D") for n in roots)
        if self.labels3:
            self.basis = True
            self.node_types.append("Label3D")
        self.decals = self.spatial and any(has_kind(n, "Decal") for n in roots)
        if self.decals:
            self.basis = True
            self.node_types.append("Decal")
        self.particles = self.spatial and any(has_kind(n,"CPUParticles3D") for n in roots)
        if self.particles:
            self.basis = True
            self.node_types.append("CPUParticles3D")
            self.fields.append("emitting")
        if self.integration:
            self.fields.extend(["axis_lock_angular_x","axis_lock_angular_y","axis_lock_angular_z","collision_layer"])
            self.methods.update("get_step get_linear_velocity get_contact_collider_object get_contact_local_normal set_angular_velocity set_linear_velocity".split())
        if self.clip_queue:
            self.methods.add("queue")
            self.fields.extend(["queued_clips","next_clip"])
        if self.basis:
            self.methods.add("looking_at")
        self.actor_math = self.spatial and any(
            re.search(r"(?:function|method)=(?:\w+\.)?(?:get_vector|cross|signf|absf|acos|atan2|sin|cos|scaled|orthonormalized|set_linear_velocity|add_collision_exception_with|remove_collision_exception_with) ", ir)
            for ir in dumps.values()
        )
        if self.actor_math or self.labels3 or self.billboards or self.moving_copies:
            self.fields.append("uniform_scale")
        if self.actor_math:
            self.methods.update("get_vector cross signf absf acos atan2 sin cos set_linear_velocity add_collision_exception_with remove_collision_exception_with".split())
            if self.basis:
                self.methods.update(("scaled", "orthonormalized"))
        self.ray_queries = self.spatial and any(
            "PhysicsRayQueryParameters3D" in ir or "PhysicsDirectSpaceState3D" in ir
            or "get_world_3d" in ir for ir in dumps.values()
        )
        if self.ray_queries:
            self.methods.update("get_world_3d get_space space_get_direct_state get_direct_space_state intersect_ray get_instance_id".split())
        if self.basis:
            self.methods.update(("set_as_top_level", "is_set_as_top_level", "get_global_transform",
                                 "set_global_transform", "get_transform", "set_transform",
                                 "set_global_position"))
        self.validity = any("function=is_instance_valid " in ir for ir in dumps.values())
        if self.validity:
            self.methods.add("is_instance_valid")
        self.zero_test = "is_zero_approx" in calls
        if self.zero_test:
            self.methods.add("is_zero_approx")
        if self.modulation:
            self.methods.update("get_modulate set_modulate get_self_modulate set_self_modulate".split())

        def containers(node):
            return (
                node.get("clip_contents")
                or node["type"]
                in {
                    "ScrollContainer",
                    "PanelContainer",
                    "MarginContainer",
                    "GridContainer",
                    "VBoxContainer",
                    "HBoxContainer",
                    "CenterContainer",
                }
                or any(containers(child) for child in node.get("children", []))
            )

        apis = set(
            """queue_sort remove_child get_rect get_global_rect has_point get_center get_area
        get_size get_position get_global_position get_text set_text is_visible_in_tree is_visible
        set_pressed_no_signal set_pressed is_pressed get_draw_mode is_hovered set_disabled is_disabled set_value get_value
        set_value_no_signal get_combined_minimum_size set_columns get_columns set_custom_minimum_size""".split()
        )
        def wraps(node):
            return node.get("autowrap_mode") or any(wraps(ch) for ch in node.get("children", []))

        self.flow = any(
            wraps(n) for n in [*data["scenes"].values(), *data.get("constructors", {}).values()]
        ) or any("autowrap_mode" in ir or "get_line_count" in ir for ir in dumps.values())
        if self.flow:
            self.fields.append("autowrap_mode")
            apis.update(("get_line_count", "get_autowrap_mode", "set_autowrap_mode"))
        self.frames = any(" await " in ir for ir in dumps.values())
        self.post_draw = self.frames and any("name=frame_post_draw " in ir for ir in dumps.values())
        if self.nine_patch:
            # Margin IDs follow the Godot Side enum. Keep this block contiguous.
            self.fields.extend("patch_margin_left patch_margin_top patch_margin_right patch_margin_bottom "
                               "axis_stretch_horizontal axis_stretch_vertical draw_center region_rect texture".split())
            patch_methods = set(
                "set_texture get_texture set_region_rect get_region_rect set_patch_margin get_patch_margin "
                "set_draw_center is_draw_center_enabled set_h_axis_stretch_mode get_h_axis_stretch_mode "
                "set_v_axis_stretch_mode get_v_axis_stretch_mode".split()
            )
            # Property-only projects need no runtime switch for method calls.
            self.patch_calls = any(
                name in patch_methods
                for ir in dumps.values()
                for name in re.findall(r"(?:function|method)=(?:\w+\.)?(\w+)", ir)
            )
            if self.patch_calls:
                apis.update(patch_methods)
        self.texture_rects = self.touch_buttons or data.get("texture_rects", False)
        if self.texture_rects:
            self.fields.extend("stretch_mode expand_mode flip_h flip_v".split())
            apis.update("get_stretch_mode set_stretch_mode get_expand_mode set_expand_mode "
                        "is_flipped_h set_flip_h is_flipped_v set_flip_v".split())
        if self.progress:
            self.fields.extend(["fill_mode", "show_percentage", "ratio"])
            apis.update("get_fill_mode set_fill_mode is_percentage_shown set_show_percentage get_as_ratio set_as_ratio".split())
        self.layout = self.progress or self.flow or self.texture_rects or self.nine_patch or any(
            containers(n)
            for n in [*data["scenes"].values(), *data.get("constructors", {}).values()]
        ) or any(
            m in apis
            for ir in dumps.values()
            for m in re.findall(r"(?:function|method)=(?:\w+\.)?(\w+)", ir)
        )
        if self.layout:
            self.fields.extend(
                "custom_minimum_size size_flags_horizontal size_flags_vertical size_flags_stretch_ratio columns end scroll_vertical scroll_horizontal".split()
            )
            self.methods.update(apis)
        if self.character:
            self.node_types.append("CharacterBody3D")
            self.fields.extend(
                "velocity up_direction motion_mode max_slides safe_margin floor_max_angle floor_snap_length floor_stop_on_slope platform_floor_layers platform_on_leave".split()
            )
            self.methods.update(
                "get_gravity move_and_slide get_platform_velocity is_on_floor is_on_wall is_on_ceiling get_slide_collision_count get_floor_normal".split()
            )
        self.signals = SIGNALS + (
            ["body_entered", "body_exited"] if self.spatial else []
        )
        if self.touch_buttons:
            self.signals.append("released")
        self.focus = any(re.search(r"\b(grab_focus|release_focus|has_focus|focus_entered|focus_exited)\b", ir)
                         for ir in dumps.values())
        self.deferred = any("call_deferred" in ir or "set_deferred" in ir for ir in dumps.values())
        self.tweens = any(".create_tween " in ir or "method=Tween." in ir for ir in dumps.values())
        self.methods.update(("get_nodes_in_group", "get_first_node_in_group", "is_in_group",
                             "has_group", "get_node_count_in_group"))
        if self.focus:
            self.signals.extend(("focus_entered", "focus_exited"))
            self.methods.update(("grab_focus", "release_focus", "has_focus"))
        if self.deferred:
            self.methods.add("call_deferred")
        self.data = data
        self.scenes = enum(data["scenes"])
        self.ids = enum(data["scripts"])
        self.functions = {fn.name for s in self.scripts for fn in s.functions}
        self.mouse_motion = any("InputEventMouseMotion" in ir for ir in dumps.values())
        self.screen_input = bool({"_input", "_unhandled_input"} & self.functions)
        self.action_input = any("method=Input.action_" in ir for ir in dumps.values())
        self.canvas_transform = any("get_global_transform_with_canvas" in ir for ir in dumps.values())
        self.meta = bool(calls & {"get_meta", "has_meta"})
        self.shader_params = self.spatial and ("set_shader_parameter" in calls)
        if self.shader_params:
            self.fields.extend(k for k in ("mesh", "material") if k not in self.fields)
        self.virtual_stick = None
        if self.spatial and not self.touch_buttons and not self.screen_input and not data.get("touch"):
            vec_re = re.compile(
                r'method=Input\.get_vector args=\['
                r'const\[\d+\]=&?"([^"]+)":String(?:Name)?,\s*'
                r'const\[\d+\]=&?"([^"]+)":String(?:Name)?,\s*'
                r'const\[\d+\]=&?"([^"]+)":String(?:Name)?,\s*'
                r'const\[\d+\]=&?"([^"]+)":String(?:Name)?'
            )
            tap_re = re.compile(
                r'method=Input\.is_action_just_pressed args=\[const\[\d+\]=&?"([^"]+)":String(?:Name)?\]'
            )
            vec_hit = next((m.groups() for ir in dumps.values() if (m := vec_re.search(ir))), None)
            if vec_hit:
                taps = {m.group(1) for ir in dumps.values() for m in tap_re.finditer(ir)}
                tap_action = next(iter(taps)) if len(taps) == 1 else ""
                self.virtual_stick = (*vec_hit, tap_action)
        if self.screen_input:
            self.fields.extend(k for k in ("index", "action", "strength", "relative") if k not in self.fields)
            self.methods.update(("set_input_as_handled", "is_action", "is_action_released",
                                 "is_echo", "is_pressed"))
        if self.action_input:
            self.methods.update(("action_press", "action_release", "is_action_just_pressed",
                                 "is_action_just_released", "get_vector", "get_axis"))
        if self.canvas_transform or self.label_rotation:
            self.fields.append("pivot_offset")
        if self.canvas_transform:
            self.methods.update(("get_global_transform_with_canvas", "get_scale"))
            if not self.spatial:
                self.fields.append("global_position")
        self.methods.update(("limit_length", "length_squared", "distance_to"))
        self.globals = enum(data["globals"].values())
        self.keys = enum(self.signals + HOOKS)
        if self.focus:
            self.key("grab_focus")
            self.key("release_focus")
        if self.process_modes:
            self.fields.append("process_mode")
        if any("name=current_scene " in ir for ir in dumps.values()):
            self.fields.append("current_scene")
        self.props = enum(self.fields)
        self.kinds = set()
        self.defs = []
        self.extras = []
        self.anim = []
        self.links = []
        self.prototypes = Prototypes()
        self.ctors = {
            kind: len(self.scenes) + i
            for i, kind in enumerate(data.get("constructors", {}), 1)
        }
        for n in sorted(self.functions):
            self.key(n)
        for src in data["scripts"].values():
            for name in re.findall(r"(?m)^signal\s+(\w+)", src):
                self.key(name)
        for s in self.scripts:
            for n in s.members.values():
                if not n.startswith("@"):
                    self.prop(n)

    def prop(self, name):
        return self.props.setdefault(name, len(self.props) + 1)

    def key(self, name):
        return self.keys.setdefault(name, len(self.keys) + 1)

    def descendants(self, name):
        """As classes de nó que o projeto conhece e que são `name` ou descendem dela,
        para `is` e `as`; vazio quando `name` não é uma classe de nó do perfil."""
        if name == "Node3D":
            below = set(SPATIAL_KINDS + SPACE_UI)
        else:
            below = set()
        seen, frontier = set(), [name, *DERIVED.get(name, []), *below]
        while frontier:
            item = frontier.pop()
            if item in seen:
                continue
            seen.add(item)
            frontier += DERIVED.get(item, [])
        return sorted(k for k in seen if k in self.node_types)

    def known_resource(self, path):
        """A resource the exporter packed, as val() resolves preload() constants."""
        path = self.data.get("aliases", {}).get(path, path)
        return (
            path in self.data.get("sounds", {})
            or path in self.scenes
            or path in self.data.get("sky_materials", {})
            or self.spatial and path in self.ids
            or path in self.data["textures"]
        )

    def literal(self, v, lists=False):
        if v is None:
            return "V{}"
        if lists and isinstance(v, str) and v.startswith("@") and "(" in v:
            # Marcador de Vector2(x, y), Color(...) e afins dentro da constante (ir.literal_text).
            kind, rest = v[1:].split("(", 1)
            nums = [float(x) for x in rest.rstrip(")").split(",") if x.strip()]
            if kind in ("Vector2", "Vector2i") and len(nums) == 2:
                return f"vec({nums[0]}f,{nums[1]}f{',IVEC' if kind == 'Vector2i' else ''})"
            if kind == "Color" and len(nums) in (3, 4):
                return "rgba(" + ",".join(f"{x}f" for x in nums) + ")"
            if kind == "Rect2" and len(nums) == 4:
                return "rectangle(" + ",".join(f"{x}f" for x in nums) + ")"
            if kind == "Vector3":
                raise ValueError("Vector3 requer o perfil APP1 3D")
            raise ValueError("constante com " + kind)
        if lists and isinstance(v, dict):
            return "literalList(DICT,{" + ",".join(self.literal(x, lists) for kv in v.items() for x in kv) + "})"
        if lists and isinstance(v, list):
            return "literalList(ARRAY,{" + ",".join(self.literal(x, lists) for x in v) + "})"
        if isinstance(v, dict) and set(v) == {"gradient", "constant"}:
            stops = tuple((float(x), int(c) & 0xffffffff) for x, c in v["gradient"])
            if not stops or any(not math.isfinite(x) for x, _ in stops):
                raise ValueError("Gradient requer pontos válidos")
            slot = self.gradients.setdefault((stops, v["constant"]), len(self.gradients))
            return f"V{{GRADIENT,{slot}}}"
        if isinstance(v, dict) and set(v) == {"packed_scene"}:
            return f"resource({self.scenes[v['packed_scene']]})"
        if isinstance(v, dict) and set(v) == {"abgr"}:
            return f"rgba8({int(v['abgr']) & 0xffffffff}u)"
        if isinstance(v, bool):
            return "boolean(" + str(int(v)) + ")"
        if isinstance(v, str):
            return "text(" + quote(v) + ")"
        if isinstance(v, int) and -2147483648 <= v <= 2147483647:
            return f"integer({v})"
        if isinstance(v, float) and math.isfinite(v):
            return f"number({v}f)"
        if isinstance(v, float):
            return "number(" + ("__builtin_nanf(\"\")" if math.isnan(v) else ("-__builtin_inff()" if v < 0 else "__builtin_inff()")) + ")"
        if (
            self.spatial
            and isinstance(v, list)
            and len(v) == 3
            and all(isinstance(x, (int, float)) for x in v)
        ):
            return "vec3(" + ",".join(f"{float(x)}f" for x in v) + ")"
        if isinstance(v, list) and len(v) == 2:
            return f"vec({float(v[0])}f,{float(v[1])}f)"
        raise ValueError("Literal incompatível: " + str(v))

    def exported_literal(self, value):
        # scene2d.gd encodes PackedScene, Gradient and Color as tagged objects.
        # Only GDNC constants use dictionary literals and @Type(...) strings.
        if isinstance(value, list):
            return "literalList(ARRAY,{" + ",".join(self.literal(item) for item in value) + "})"
        return self.literal(value)

    def functions_cpp(self):
        self.max_call_width = 1
        impl = []
        dispatch = []
        setters = []
        getters = []
        # Uma função recusada não esconde as outras: o relatório lista todas de
        # uma vez e o app não é gerado.
        errors = []
        stub = "fail(90);return {};"
        for i, s in enumerate(self.scripts, 1):
            dispatch.append(f"case {i}:switch(key){{")
            for field, kind, method in named_accessors(self.data["scripts"][s.path], s.members.values()):
                target = setters if kind == "set" else getters
                if not any(fn.name == method for fn in s.functions):
                    errors.append(f"{s.path}: acessor ausente {method}")
                    continue
                target.append(f"if(script=={i}&&p=={self.prop(field)})return {self.key(method)};")
            for j, fn in enumerate(s.functions):
                k = self.key(fn.name)
                emitter = Emitter(self, s, fn)
                code = None
                if fn.params > 5:
                    errors.append(f"{s.path}: {fn.name}: mais de cinco parâmetros")
                else:
                    try:
                        code = emitter.emit()
                    except ValueError as error:
                        errors.extend(str(error).splitlines())
                if code is None:
                    code = stub
                else:
                    self.max_call_width = max(self.max_call_width, emitter.count)
                impl.append(
                    f"static V fn{i}_{j}(int me,const V *argv,int argc){{\n{code}\n}}"
                )
                dispatch.append(f"case {k}:return fn{i}_{j}(me,argv,argc);")
                if m := re.fullmatch(r"@(.+)_(setter|getter)", fn.name):
                    target = setters if m[2] == "setter" else getters
                    target.append(f"if(script=={i}&&p=={self.prop(m[1])})return {k};")
            dispatch.append("}break;")
        if errors:
            raise ValueError("\n".join(errors))
        return "\n".join(
            impl
            + [
                "V dispatch(int me,int key,const V *argv,int argc){switch(nodes[me].script){",
                *dispatch,
                "}return {};}",
                "int setter(int script,int p){",
                *setters,
                "return 0;}",
                "int getter(int script,int p){",
                *getters,
                "return 0;}",
            ]
        )

    def visit(self, n, parent):
        ty = n["type"]
        # CheckButton é o toggle do CheckBox com o ícone de interruptor do tema.
        if ty == "CheckButton":
            n["type"] = ty = "CheckBox"
        if ty not in self.node_types:
            raise ValueError(f"APP1: nó {ty} em {n['path']}")
        if (n.get("rotation") and not n.get("spatial") and ty != "Label") or n.get("one_way_collision"):
            raise ValueError("APP1: transformação/colisão " + n["path"])
        if (
            self.basis
            and (n.get("billboard3") or n.get("attached_mesh") or ty in ("Node3D", "ReflectionProbe", "Camera3D", "SpringArm3D", "Marker3D", "Label3D", "Decal", "AudioListener3D", "AudioStreamPlayer3D") or n.get("mesh_motion") or n.get("live_mesh"))
            and "local_position" in n
            and not n.get("top_level")
        ):
            n.update(position=n["local_position"], rotation=n["local_rotation"])
        if (self.integration or self.ray_hits or self.force_ray) and "ray_local" in n:
            n.update(n["ray_local"])
        if self.integration and n.get("collision_layer", 0) > 2147483647:
            n["collision_layer"] -= 1 << 32
        self.kinds.add(ty)
        i = len(self.defs) + 1
        get = n.get
        layer, z = self.canvas_order[parent]
        if ty == "CanvasLayer":
            layer, z = get("canvas_layer", 1), 0
        else:
            z = get("canvas_z", 0) + (z if get("z_relative", True) else 0)
        self.canvas_order.append((layer, z))
        self.defs.append(n)
        sid = self.ids.get(get("script"), 0)
        if ty == "CharacterBody3D" and get("platform_floor_layers", 0) > 2147483647:
            n["platform_floor_layers"] -= 1 << 32
        self.prototypes.add(self, i, parent, sid, n)
        if ty == "NinePatchRect":
            region = ",".join(f"{float(v)}f" for v in n["region"])
            self.extras.append(f"nodes[a[{i}]].v[P_region_rect]=rectangle({region});")
        for key, value in get("props", {}).items():
            if self.spatial and isinstance(value, list):
                field = f"nodes[a[{i}]].v[{self.prop(key)}]"
                self.extras.append(f"{field}=array();")
                for item in value:
                    self.extras.append(f"append({field},{self.literal(item)});")
            else:
                self.extras.append(
                    f"write(node(a[{i}]),{self.prop(key)},{self.exported_literal(value)});"
                )
        for key, value in n.get("tree_parameters", {}).items():
            self.extras.append(f"nodes[a[{i}]].v[{self.prop(key)}]={self.literal(value)};")
        for key, path in n.get("node_refs", {}).items():
            self.extras.append(
                f"write(node(a[{i}]),{self.prop(key)},node(find(root,{quote(path)})));"
            )
        for event, target, method in get("links", []):
            if method not in self.functions:
                raise ValueError("Conexão desconhecida: " + method)
            self.links.append((i, self.key(event), target, self.key(method)))
        if get("autoplay") and ty == "AnimationPlayer":
            # Store a one-based UTF-8 offset in the shared prototype. A
            # repeated scene no longer emits code for each autoplay node.
            n["autoplay_ref"] = self.prototypes.intern(n["autoplay"]) + 1
        for name, clip in get("clips", {}).items():
            for target, frames, prop, *other in clip["tracks"]:
                vector = (
                    self.spatial
                    and prop in ("position", "rotation")
                    and frames
                    and all(isinstance(k[1], list) and len(k[1]) == 3 for k in frames)
                )
                flag = prop == "visible" or (self.spatial and prop in ("playing", "queue_free"))
                if prop.startswith("call:") and self.spatial:
                    if prop[5:] not in self.functions:
                        raise ValueError("Método de animação desconhecido: " + prop[5:])
                    flag = True
                if self.particles and prop == "emitting":
                    flag = True
                if prop in ("mesh_scale", "omni_range", "transparency") and prop in self.fields:
                    flag = True
                if prop == "rotation" and self.label_rotation and all(isinstance(k[1], (float, int)) for k in frames):
                    flag = True
                if (prop not in ("modulate", "self_modulate", "font_ink", "outline_ink") and not flag and not vector) or not frames:
                    raise ValueError(f"APP1: trilha {prop}")
                if (clip["loop"] and len(other) > 1 and other[1] and not other[0] and
                        len(frames) > 1 and frames[0][0] == 0 and frames[-1][0] < clip["length"]):
                    frames = [*frames, [clip["length"], *frames[0][1:]]]
                self.anim.append(
                    (i, name, target, clip, frames, prop, bool(other and other[0]))
                )
        for child in n["children"]:
            self.visit(child, i)
        return i

    def scene_links(self, first):
        # Resolve paths against the same scene that serialized them. Node IDs
        # are assigned at instantiation, so index the per-instance array a[].
        if not self.links:
            return []
        paths = {node.get("path"): i for i, node in enumerate(self.defs[first-1:], first)}
        if all(target in paths for _, _, target, _ in self.links):
            rows = ",".join(f"{{{src},{event},{paths[target]},{method}}}"
                            for src, event, target, method in self.links)
            return [
                f"static constexpr uint16_t wires[][4]={{{rows}}};",
                "for(const auto &w:wires)connect(a[w[0]],w[1],a[w[2]],w[3]);",
            ]
        return [f"connect(a[{src}],{event},find(root,{quote(target)}),{method});"
                for src, event, target, method in self.links]

    def assets(self):
        data = self.data
        self.canvas_order = [(0, 0)]
        code = ["int instantiate(int scene){int root=0;switch(scene){"]
        trees = [(self.scenes[path], n) for path, n in data["scenes"].items()]
        trees.extend(
            (self.ctors[ty], n) for ty, n in data.get("constructors", {}).items()
        )
        for scene, n in trees:
            self.links = []
            self.extras = []
            i = self.visit(n, 0)
            code += [
                f"case {scene}:{{int a[{len(self.defs) + 1}]={{}};",
                f"createTree(a,{i},{len(self.defs) + 1});",
                f"root=a[{i}];if(error)return 0;",
                *self.scene_links(i),
                *self.extras,
                "break;}",
            ]
        code += ["default: fail(40);break;}return root;}", "void boot(){"]
        if self.composition:
            self.defs.append({"type": "Node"})
            code.append(f'viewportRoot=create({len(self.defs)},0,0);nodes[viewportRoot].v[P_name]=text("root");'
                        'nodes[viewportRoot].inside=true;')
        for name, path in data["globals"].items():
            self.defs.append({"type": "Node"})
            i = len(self.defs)
            g = self.globals[path]
            code.append(
                f"globals[{g}]=create({i},{self.ids[path]},0);nodes[globals[{g}]].v[P_name]=text({quote(name)});"
            )
        for i in self.globals.values():
            code.append(f"ready(globals[{i}]);")
        code += [
            "change("
            + str(self.scenes[data["aliases"].get(data["main"], data["main"])])
            + ");}"
        ]
        code += ["int sceneId(const char *s){"]
        for k, v in {**{p: p for p in self.scenes}, **data["aliases"]}.items():
            if v in self.scenes:
                code.append(f"if(same(s,{quote(k)}))return {self.scenes[v]};")
        code += ["fail(41);return 0;}", "int icon(const char *s,int fallback){"]
        for k, v in data["icons"].items():
            code.append(f"if(same(s,{quote(k)}))return {int(v)};")
        code += ["return fallback;}", "int propertyKey(int p){switch(p){"]
        for name, k in self.keys.items():
            if name in self.props:
                code.append(f"case {self.props[name]}:return {k};")
        code.append("}return 0;}")
        # Equal AnimationPlayers share code, never the playback cursor or targets.
        # Preserve authored track order inside each player.
        programs = {}
        owners = [0]
        for i, node in enumerate(self.defs, 1):
            if node.get("clips"):
                key = json.dumps([node["clips"], node.get("animation_root", ".."),
                                  node.get("speed_scale", 1)], sort_keys=True)
                owners.append(programs.setdefault(key, i))
            else:
                owners.append(i)
        shared = any(i != a for i, a in enumerate(owners))
        if shared:
            code.append("constexpr uint16_t animationOwner[]={" + ",".join(map(str, owners)) + "};")
        code.append("void animate(int id,const char *s,float t,float previous){")
        owner = "animationOwner[nodes[id].def]" if shared else "nodes[id].def"
        for i, name, target, clip, frames, prop, discrete in self.anim:
            if owners[i] != i:
                continue
            dur = float(clip["length"])
            if dur <= 0:
                raise ValueError(name)
            player = self.defs[i - 1]
            root_path = player.get("animation_root", "..")
            speed = float(player.get("speed_scale", 1))
            code.append(
                f"if({owner}=={i}&&same(s,{quote(name)})){{float time=t*{speed}f;"
            )
            if clip["loop"]:
                code.append(f"time-=int(time/{dur}f)*{dur}f;")
            code.append(f"int n=find(find(id,{quote(root_path)}),{quote(target)});")
            if prop.startswith("call:"):
                key = self.key(prop[5:])
                at = float(frames[0][0])
                crossed = f"time>={at}f&&previous*{speed}f<{at}f" if at else "previous==0&&time>0"
                code.append(f"if(n&&{crossed})invoke(node(n),{key},{{}});}}")
                continue
            if prop == "queue_free":
                code.append(f"if(n&&time>={float(frames[0][0])}f)builtin(node(n),M_queue_free,{{}});}}")
                continue
            if prop == "emitting" and not clip["loop"]:
                # A discrete key starts a burst once. Reapplying it every
                # frame would restart short emitters before the clip ends.
                for at, value, *_ in frames:
                    at = float(at)
                    crossed = (f"previous*{speed}f<{at}f&&time>={at}f" if at
                               else "previous<0||(previous==0&&time>0)")
                    code.append(f"if(n&&({crossed}))nodes[n].v[P_emitting]={self.literal(value)};")
                code.append("}")
                continue
            for k, (time, value, *curve) in reversed(list(enumerate(frames))):
                code.append(
                    f"if({'true' if k == 0 else 'time>=' + str(float(time)) + 'f'}){{"
                )
                color = prop in ("modulate", "self_modulate", "font_ink", "outline_ink")
                scalar = prop in ("mesh_scale", "omni_range", "transparency") or (prop == "rotation" and not isinstance(value, list))
                mix = "mixColor" if color else "mix3"
                def literal(v):
                    return f"rgba8({int(v) & 0xffffffff}u)" if color else self.literal(v)

                expr = literal(value)
                if not discrete and k + 1 < len(frames):
                    end, final, *_ = frames[k + 1]
                    easing = float(curve[0] if curve else 1)
                    if easing not in (1, -2, 2, 0) or end <= time:
                        raise ValueError(f"APP1: curva sem suporte em {name}")
                    code.append(
                        f"float u=(time-{float(time)}f)/{float(end - time)}f; if(u<0)u=0;"
                    )
                    if easing == -2:
                        code.append("u=u<.5f?2*u*u:1-2*(1-u)*(1-u);")
                    elif easing == 2:
                        code.append("u*=u;")
                    elif easing == 0:
                        code.append("u=0;")
                    if scalar:
                        expr = f"number({float(value)}f+({float(final)}f - {float(value)}f)*u)"
                    else:
                        expr = f"{mix}({expr},{literal(final)},u)"
                code.append(f"nodes[n].v[P_{prop}]={expr};")
                if self.spatial and not scalar and prop in ("position", "rotation", "disabled"):
                    target_id = "nodes[n].parent" if prop == "disabled" else "n"
                    code.append(f"requestBodySync({target_id});")
                code.append("}")
                if k:
                    code.append("else ")
            code.append("}")
        code += ["}", "bool padStrength(const char *s){"]
        zones = {}
        for index, (name, *_) in enumerate(data.get("touch", [])):
            actions = [name] if name in data.get("actions", {}) else name.split("+")
            for action in actions:
                zones.setdefault(action, []).append(index)
        for name, pads in zones.items():
            test = "||".join(f"touchZone(pads[{i}])" for i in pads)
            code.append(f"if(same(s,{quote(name)})&&({test}))return 1;")
        code += ["return false;}", "float strength(const char *s){"]
        if self.touch_buttons:
            code.append("if(touchStrength(s))return 1;")
        if zones:
            code.append("if(padStrength(s))return 1;")
        if self.virtual_stick:
            code.append("if(float v=virtualStickStrength(s);v>0)return v;")
        code.append("return actionState[actionSlot(s)].value;}" if self.action_input else "return 0;}")
        if self.atmosphere:
            code.append("void updateAtmosphere(){")
            for idx, record in enumerate(self.defs, 1):
                atm = record.get("c3d_atmosphere")
                if not atm:
                    continue
                def read_global(expr, is_vec=False):
                    if not expr or "." not in expr:
                        return "vec3()" if is_vec else "0.f"
                    gname, prop = expr.split(".", 1)
                    gpath = data["globals"].get(gname)
                    if not gpath:
                        return "vec3()" if is_vec else "0.f"
                    gid = self.globals[gpath]
                    pid = self.prop(prop)
                    return f"nodes[globals[{gid}]].v[{pid}]" if is_vec else f"nodes[globals[{gid}]].v[{pid}].real()"
                clk = read_global(atm.get("clock", ""))
                rn = read_global(atm.get("rain", ""))
                st = read_global(atm.get("strike", ""))
                wn = read_global(atm.get("warning", ""))
                tg = read_global(atm.get("target", ""), True)
                code.append(
                    f"if(int aid=byDef[{idx}];aid&&nodes[aid].inside&&truth(nodes[aid].v[P_visible])){{"
                    f"V tgt={tg};"
                    f"rasterAtmosphere(true,{clk},{rn},{st},{wn},tgt.x,tgt.y,tgt.z,"
                    f"{int(atm.get('lamp_slot',0))},{float(atm.get('ground',0))}f,"
                    f"{int(bool(atm.get('flat',False)))},"
                    f"{int(atm.get('profile_start',0))},{int(atm.get('profile_count',0))},"
                    f"{int(atm.get('amount',0))},{float(atm.get('speed',0))}f,"
                    f"{float(atm.get('slope',0))}f,{int(atm.get('color565',0))}u);"
                    f"return;}}"
                )
            code.append("rasterAtmosphere(false,0,0,0,0,0,0,0,0,0,false,0,0,0,0,0,0);}")
        if self.clip_queue:
            code.append("float clipEnd(int def,const char *s){")
            if shared:
                code.append("def=animationOwner[def];")
            for index, record in enumerate(self.defs,1):
                if owners[index] != index:
                    continue
                for name,clip in record.get("clips",{}).items():
                    speed = float(record.get("speed_scale",1))
                    if not clip["loop"] and speed>0:
                        end = float(clip["length"])/speed
                        code.append(f"if(def=={index}&&same(s,{quote(name)}))return {end}f;")
            code.append("return -1;}")
        if self.spatial:
            code.append("V newScript(int script){switch(script){")
            for cls in data.get("script_classes", {}).values():
                sid = self.ids[cls["script"]]
                if cls["type"] not in self.node_types:
                    raise ValueError(cls["type"])
                self.defs.append({"type": cls["type"]})
                code.append(
                    f"case {sid}: return node(create({len(self.defs)},{sid},0));"
                )
            code.append("default: fail(64);return {};}}")
        self.pad_actions = zones
        return self.prototypes.source() + "\n" + "\n".join(code)

    def frame_rays(self):
        # A ray observed exclusively from _process can be queried once, on
        # the last fixed step. Any helper or signal reader disables batching.
        return not self.force_ray and all(
            fn.name == "_process"
            for script in self.scripts
            for fn in script.functions
            for _, _, fields in fn.lines
            if fields.get("function", fields.get("method", "")).split(".")[-1]
            in RAY_GETTERS | {"is_colliding"}
        )

    def generate(self, atlas):
        body = self.functions_cpp()
        scenes = self.assets()
        data = self.data
        capacity = spatial_capacity(data) if self.spatial else 192
        W, H = data["size"]
        # In APP1 3D the touch controls overlay the world. Neither menus
        # nor in-game Controls need the 2D exporter's lateral gutters.
        # Keep atlas resolution independent of text and layout resolution.
        if self.spatial and data.get("touch"):
            data["ui_scale"] = min(1024 / W, 600 / H)
        aw, ah = data["atlas"]

        def decl(kind, names):
            return (
                "enum {" + ",".join(f"{kind}_{k}={v}" for k, v in names.items()) + "};"
            )

        unique_names = "owner" in self.props or any(n.get("unique") for n in self.defs)
        memberships = [f"{{{i},{quote(group)}}}" for i, n in enumerate(self.defs, 1)
                       for group in n.get("groups", [])]
        records = ["{},"]
        for n in self.defs:
            font = n.get("font") or {}
            vals = [
                n.get(k, d)
                for k, d in dict(
                    image=-1,
                    centered=0,
                    bg=-1,
                    color=-1,
                    align=0,
                    valign=0,
                    uppercase=0,
                    border=-1,
                    thickness=0,
                    toggle_mode=0,
                    one_shot=0,
                    autostart=0,
                    unique=0,
                    collision_layer=1,
                    collision_mask=1,
                    monitoring=1,
                    monitorable=1,
                ).items()
            ]
            vals += [
                font.get(k, 0 if k != "image" else -1)
                for k in ("image", "cols", "rows", "first")
            ]
            vals.append(
                n.get("expandLeft", False)
                or (self.spatial and n.get("growLeft", False))
            )
            # Layer and mask use all 32 bits, including the sign bit in the
            # fixed-width command ABI. C++ list initialization rejects narrowing.
            for i in (13, 14):
                if 0x80000000 <= vals[i] <= 0xFFFFFFFF:
                    vals[i] -= 1 << 32
            vals[2:2] = [n.get("mesh_motion", False) or n.get("attached_mesh", False) or n.get("live_mesh", False), n.get("autoplay_ref", 0)]
            vals.append(
                n.get("type") in ("AnimationPlayer", "Timer")
                and n.get("physics", False)
            )
            vals.append(n.get("owner_depth", 0) if unique_names else 0)
            shape = n.get("separator_growth", n.get("box", [0, 0]))
            records.append(
                "{K_"
                + n["type"]
                + ","
                + ",".join(str(int(x)) for x in vals)
                + f",{float(shape[0])}f,{float(shape[1])}f,{float(n.get('radius', 0))}f"
                + "},"
            )
        # Scene indices identify individual nodes (including physics bodies).
        # Only share their immutable defaults, never the indices themselves.
        unique = dict.fromkeys(records)
        defs = [f"constexpr int DEF_COUNT={len(records)};"]
        if (len(records) - len(unique)) * 80 > len(records) + 64:
            indices = {record: i for i, record in enumerate(unique)}
            defs += [
                "const Def defaults[]={",
                *unique,
                "};",
                ("const uint8_t defIndex[]={" if len(unique) <= 256 else "const uint16_t defIndex[]={")
                + ",".join(str(indices[r]) for r in records)
                + "};",
                "struct Definitions { const Def& operator[](int i) const {"
                " return defaults[defIndex[i]]; } };",
                "constexpr Definitions defs{};",
            ]
        else:
            defs += ["const Def defs[]={", *records, "};"]
        defs.append("const Image images[]={")
        for rect in data["images"]:
            defs.append("{" + ",".join(str(int(c)) for c in rect) + "},")
        defs.append("{} };")
        if self.spatial:
            from . import spatial

            defs.append(spatial.assets(self, atlas))
        else:
            defs += ["const uint32_t packed[]={", make_atlas(atlas), "};"]
        from . import ui

        defs.append(ui.assets(self))
        # Named enums accessed through another script are dynamic dictionaries
        # in Godot. Keep only referenced integer entries in flash.
        constants = []
        for path, groups in data.get("script_enums", {}).items():
            for name, values in groups.items():
                if name not in self.props:
                    continue
                for key, value in values.items():
                    if key in self.props:
                        constants.append(f"{{{self.ids[path]},{self.props[name]},{self.props[key]},{value}}}")
        if constants:
            defs.append("#define WITH_ENUM_KEYS 1\n"
                        "constexpr struct EnumKey {int script, group, key, value;} enumKeys[]={"
                        + ",".join(constants) + "};")
        if self.gradients:
            rows, points = [], []
            for stops, constant in self.gradients:
                rows.append(f"{{{len(points)},{len(stops)},{int(constant)}}}")
                points.extend(f"{{{x}f,{color}u}}" for x, color in stops)
            defs.extend(["#define WITH_GRADIENT 1",
                         "constexpr struct GradientPoint {float at; unsigned color;} stops[]={" + ",".join(points) + "};",
                         "constexpr struct Ramp {int first, count; bool constant;} ramps[]={" + ",".join(rows) + "};"])
        levels = sorted(set(self.canvas_order))
        if len(levels) > 1:
            ranks = {key: i for i, key in enumerate(levels)}
            indices = [ranks[key] for key in self.canvas_order]
            indices.extend([ranks[(0, 0)]] * (len(self.defs) + 1 - len(indices)))
            defs.append("constexpr uint16_t paintOrder[]={" + ",".join(map(str, indices)) + "};")
        if self.touch_buttons:
            areas = ["{}"]
            for n in self.defs:
                if "touch_area" in n:
                    x, y, w, h, sx, sy, circle = n["touch_area"]
                    areas.append(f"{{{float(x)}f,{float(y)}f,{float(w)}f,{float(h)}f,{float(sx)}f,{float(sy)}f,{circle}}}")
                    n["touch_index"] = len(areas)-1
            defs.append("constexpr struct TouchArea {float x,y,w,h,sx,sy;bool circle;} touchAreas[]={" +
                        ",".join(areas) + "};")
            defs.append("constexpr uint16_t touchIndex[]={0," +
                        ",".join(str(n.get("touch_index",0)) for n in self.defs) + "};")
        if self.process_modes:
            defs.append("constexpr uint8_t processModes[]={0," + ",".join(
                str(n.get("process_mode", 0)) for n in self.defs) + "};")
        if self.spatial or self.process_flags:
            # Indexed by the same script number as dispatch(). A signal-only
            # script still receives init, ready and explicit invocations.
            hooks = ("_process", "_physics_process", "_integrate_forces", "_input", "_unhandled_input")
            masks = [0]
            for script in self.scripts:
                methods = {fn.name for fn in script.functions}
                masks.append(sum(1 << i for i, name in enumerate(hooks) if name in methods))
            defs.append("constexpr uint8_t scriptTicks[]={" + ",".join(map(str, masks)) + "};")
        if self.spatial:
            if self.live_meshes:
                defs.append("constexpr uint8_t liveMeshFlags[]={0," + ",".join(
                    str(int(bool(n.get("live_mesh")))) for n in self.defs) + "};")
            if self.ocean:
                defs.append("constexpr uint8_t oceanFlags[]={0," + ",".join(
                    str(int(bool(n.get("c3d_ocean")))) for n in self.defs) + "};")
            if self.sway:
                defs.append("constexpr uint8_t swayFlags[]={0," + ",".join(
                    str(int(bool(n.get("c3d_sway")))) for n in self.defs) + "};")
            if data.get("app_static_layer"):
                defs.append("constexpr uint8_t staticLayerFlags[]={0," + ",".join(
                    str(int(bool(n.get("static_layer")))) for n in self.defs) + "};")
        if self.meta:
            entries = []
            for idx, n in enumerate(self.defs, 1):
                for mkey, mval in n.get("meta", {}).items():
                    if isinstance(mval, bool):
                        entries.append(f"{{{idx},{quote(mkey)},1,{int(mval)},0,0,0,nullptr}}")
                    elif isinstance(mval, int):
                        entries.append(f"{{{idx},{quote(mkey)},2,{mval},0,0,0,nullptr}}")
                    elif isinstance(mval, float):
                        entries.append(f"{{{idx},{quote(mkey)},3,0,{mval}f,0,0,nullptr}}")
                    elif isinstance(mval, str):
                        entries.append(f"{{{idx},{quote(mkey)},4,0,0,0,0,{quote(mval)}}}")
                    elif isinstance(mval, dict) and "vec2" in mval:
                        vx, vy = mval["vec2"]
                        entries.append(f"{{{idx},{quote(mkey)},5,0,{float(vx)}f,{float(vy)}f,0,nullptr}}")
                    elif isinstance(mval, dict) and "vec3" in mval:
                        vx, vy, vz = mval["vec3"]
                        entries.append(f"{{{idx},{quote(mkey)},6,0,{float(vx)}f,{float(vy)}f,{float(vz)}f,nullptr}}")
            defs.append("constexpr struct MetaEntry {int def; const char *key; int kind, i; float x, y, z; const char *s;} nodeMeta[]={"
                        + ",".join(entries or ["{0,nullptr,0,0,0,0,0,nullptr}"]) + "};")
        seed = int(os.environ.get("C3D_AOT_SEED", "0"))
        if not 0 <= seed < 2147483647:
            raise ValueError("C3D_AOT_SEED")
        if len(self.props) > (255 if self.spatial else 96) or len(self.defs) > (1024 if self.spatial else 256):
            raise ValueError(f"APP1: limite de propriedades ou protótipos ({len(self.props)}, {len(self.defs)})")
        # Include all scene prototypes, dynamically instantiated types and
        # autoloads. A Control under a 3D actor still needs normal layout.
        world_kinds = set(SPATIAL_KINDS + SPACE_UI) | {
            "Node", "AnimationPlayer", "Timer", "Label3D", "CPUParticles3D", "CharacterBody3D", "Decal"
        }
        pad_events = bool(self.pad_actions) and self.screen_input
        if self.action_input or self.action_edges or pad_events:
            actions = dict(data.get("actions", {}))
            for name in self.pad_actions:
                actions.setdefault(name, [0.5])
            defs.append("constexpr struct Action {const char *name;float dead;} actionMap[]={"
                        + ",".join(f"{{{quote(name)},{float(values[0])}f}}" for name, values in actions.items())
                        + ("," if actions else "") + "{nullptr,0}};")
            if (self.action_edges or pad_events) and self.pad_actions:
                slots = {name: i for i, name in enumerate(actions)}
                defs.append("constexpr unsigned padActions[]={" +
                            ",".join(str(slots[name]) for name in self.pad_actions) + "};")
        world_only = self.spatial and not self.screen_input and all(n["type"] in world_kinds for n in self.defs)
        if self.ray_hits and not self.dynamic_rays:
            # In a static scene each definition owns at most one snapshot.
            indices = [0]
            count = 0
            for n in self.defs:
                if n["type"] == "RayCast3D":
                    count += 1
                indices.append(count if n["type"] == "RayCast3D" else 0)
            defs.append("constexpr uint16_t rayIndex[]={" + ",".join(map(str, indices)) + "};")
            defs.append(f"#define STATIC_RAYS {count}")
        code = [
            f"#define COMPACT_RUNTIME {int(self.spatial and os.getenv('C3D_APP_COMPACT') == '1')}",
            *([ "#define APP_WIDE_MESHES 1" ] if data.get("wide_meshes") else []),
            f"#define WITH_ASTAR {int(self.astar)}",
            f"#define WITH_META {int(self.meta)}",
            f"#define WITH_SHADER_PARAMS {int(self.shader_params)}",
            f"#define WITH_LIVE_MESHES {int(self.live_meshes)}",
            f"#define WITH_OCEAN {int(self.ocean)}",
            f"#define WITH_SWAY {int(self.sway)}",
            f"#define WITH_STATIC_LAYER {int(bool(data.get('app_static_layer')))}",
            f"#define WITH_ATMOSPHERE {int(self.atmosphere)}",
            f"#define WITH_VIRTUAL_STICK {int(bool(self.virtual_stick))}",
            *([
                f"#define STICK_NEG_X {quote(self.virtual_stick[0])}",
                f"#define STICK_POS_X {quote(self.virtual_stick[1])}",
                f"#define STICK_NEG_Y {quote(self.virtual_stick[2])}",
                f"#define STICK_POS_Y {quote(self.virtual_stick[3])}",
                f"#define STICK_TAP {quote(self.virtual_stick[4])}",
            ] if self.virtual_stick else []),
            f"#define MAX_CALL_WIDTH {self.max_call_width}",
            f"#define WORLD_ONLY {int(world_only)}",
            f"#define INPUT_HOOK {self.keys.get('_input',0) if self.screen_input else 0}",
            f"#define UNHANDLED_HOOK {self.keys.get('_unhandled_input',0) if self.screen_input else 0}",
            f"#define WITH_PAD_EVENTS {int(pad_events)}",
            f"#define WITH_ACTION_EDGES {int(self.action_edges)}",
            f"#define WITH_PAD_EDGES {int(self.action_edges and bool(self.pad_actions))}",
            f"#define WITH_ACTION_INPUT {int(self.action_input)}",
            f"#define WITH_CANVAS_TRANSFORM {int(self.canvas_transform)}",
            f"#define WITH_TOUCH_BUTTONS {int(self.touch_buttons)}",
            f"#define WITH_MOUSE_MOTION {int(self.screen_input and self.mouse_motion)}",
            f"#define WITH_CONTACTS {int(self.screen_input or self.touch_buttons or bool(self.pad_actions) or bool(self.virtual_stick))}",
            f"#define WITH_CANVAS_LAYERS {int(self.canvas_layers)}",
            f"#define WITH_PAINT_ORDER {int(len(levels)>1)}",
            f"#define WITH_MOVING_COPIES {int(self.moving_copies)}",
            f"#define WITH_AUTOPLAY {int(any('autoplay_ref' in n for n in self.defs))}",
            f"#define WITH_UNIQUE_NAMES {int(unique_names)}",
            f"#define WITH_SPARSE_FIELDS {int(self.spatial and (capacity > 192 or len(self.props) > 96))}",
            f"#define WITH_MODULATION {int(self.modulation)}",
            f"#define WITH_LAMPS {int(self.lamps)}",
            f"#define WITH_LIVE_FOV {int(self.live_fov)}",
            f"#define WITH_OMNI_RANGE {int('omni_range' in self.fields)}",
            f"#define WITH_MESH_SCALE {int(self.mesh_scale)}",
            f"#define WITH_LAYOUT {int(self.layout)}",
            f"#define WITH_FLOW {int(self.flow)}",
            f"#define WITH_FONT_SPACING {int(any('font_spacing' in n for n in self.defs))}",
            f"#define WITH_PATCH_CALLS {int(self.nine_patch and self.patch_calls)}",
            f"#define WITH_NINE_PATCH {int(self.nine_patch)}",
            f"#define WITH_TEXTURE_RECTS {int(self.texture_rects)}",
            f"#define WITH_TEXTURE_PROGRESS {int(self.texture_progress)}",
            f"#define WITH_PROGRESS_BAR {int(self.progress)}",
            f"#define WITH_SEPARATORS {int(bool(self.kinds & {'HSeparator', 'VSeparator'}))}",
            f"#define WITH_SLIDER_SKINS {int(any('slider' in n for n in self.defs))}",
            f"#define WITH_SCROLL {int('ScrollContainer' in self.kinds)}",
            f"#define WITH_PROCESS_MODES {int(self.process_modes)}",
            f"#define WITH_PHYSICS_MODES {int(self.physics_modes)}",
            f"#define WITH_PROCESS_FLAGS {int(self.process_flags)}",
            f"#define WITH_CURRENT_SCENE {int('current_scene' in self.fields)}",
            f"#define WITH_FRAMES {int(self.frames)}",
            f"#define WITH_POST_DRAW {int(self.post_draw)}",
            f"#define WITH_FOCUS {int(self.focus)}",
            f"#define WITH_DEFERRED {int(self.deferred)}",
            f"#define WITH_TWEENS {int(self.tweens)}",
            f"#define WITH_COMPOSITION {int(self.composition)}",
            f"#define WITH_POOL {int(any(n.get('rigid_template') for n in self.defs))}",
            f"#define WITH_CAST {int('ShapeCast3D' in self.kinds)}",
            f"#define WITH_RIG {int(any('rig' in n for n in self.defs))}",
            f"#define WITH_VEHICLES {int(self.vehicles)}",
            f"#define WITH_BASIS {int(self.basis or any('rig' in n for n in self.defs) or 'ShapeCast3D' in self.kinds)}",
            f"#define WITH_CHARACTER {int(self.character)}",
            f"#define WITH_RAY_QUERIES {int(self.ray_queries)}",
            f"#define WITH_RAY_HITS {int(self.ray_hits)}",
            f"#define WITH_FORCE_RAY {int(self.force_ray)}",
            f"#define WITH_BILLBOARDS {int(self.billboards)}",
            f"#define WITH_LABEL3 {int(self.labels3)}",
            f"#define WITH_DECALS {int(self.decals)}",
            f"#define WITH_AUDIO {int(self.audio)}",
            f"#define WITH_SKY {int(self.sky)}",
            f"#define WITH_ROTATION_DEGREES {int(self.rotation_degrees)}",
            f"#define WITH_LIVE_SUN {int(self.live_sun)}",
            f"#define WITH_PARTICLES {int(self.particles)}",
            f"#define WITH_CLIP_QUEUE {int(self.clip_queue)}",
            f"#define WITH_INTEGRATE {int(self.integration)}",
            f"#define INTEGRATE_HOOK {self.keys.get('_integrate_forces',0)}",
            f"#define WITH_ACTOR_MATH {int(self.actor_math)}",
            f"#define WITH_TRANSFORM_CALLS {int(self.basis)}",
            f"#define WITH_VALIDITY {int(self.validity)}",
            f"#define WITH_ZERO_TEST {int(self.zero_test)}",
            f"#define WITH_MATH {int(self.math)}",
            f"#define WITH_TEXT {int(self.text)}",
            f"#define WITH_LISTS {int(self.lists)}",
            f"#define WITH_JSON {int(self.json)}",
            f"#define FRAME_RAYS {int(self.frame_rays())}",
            f"#define APP_PROFILE {int(self.spatial and os.environ.get('C3D_PROFILE') == '1')}",
            f"#define APP_DEFLATE {int(data.get('app_deflate', False))}",
            f"#define WITH_CONSTANT_FORCES {int(self.forces)}",
            f"#define WITH_LABEL_ROTATION {int(self.label_rotation)}",
            f"#define WITH_DYNAMIC_INK {int(self.dynamic_ink)}",
            f"#define WITH_REMAP {int('remap' in self.methods)}",
            f"#define WITH_SPACE {int(self.spatial)}",
            f"#define SPATIAL_NODE_CAPACITY {capacity}",
            f"#define WITH_AREAS {int('Area2D' in self.kinds)}",
            "#include <initializer_list>",
            '#include "celer_app.h"',
            '#include "sd_asset.h"' if "sd_store" in data else "",
            "#if WITH_AREAS",
            "#define core_world physicsWorld",
            '#include "../physics2d.cpp"',
            "#undef core_world",
            "#endif",
            "namespace app {",
            f"constexpr int TICKS={int(data['clock']['ticks'])}, MAX_STEPS={int(data['clock']['steps'])};",
            f"constexpr int WIDTH={int(W)}, HEIGHT={int(H)}, AW={int(aw)}, AH={int(ah)}, KEY={int(data['key'])}, BACKGROUND={int(data['background'])}, SEED={seed};",
            f"constexpr float AZ={float(data['scale'])}f, Z={float(data.get('ui_scale', data['scale']))}f;",
            f"constexpr int PROP_COUNT={len(self.props) + 1}, GLOBAL_COUNT={len(self.globals) + 1};",
            decl("K", enum(self.node_types)),
            decl("P", enum(self.fields)),
            decl("M", enum(sorted(self.methods))),
            decl("S", enum(self.signals)),
            ("constexpr struct GroupEntry {int def; const char *name;} nodeGroups[]={"
             + ",".join(memberships or ["{0,nullptr}"]) + "};"),
            decl("F", {k:self.keys[k] for k in ("grab_focus", "release_focus")}) if self.focus else "",
            ("constexpr bool focusable[]={false," + ",".join(
                str(int(n.get("focusable", False))) for n in self.defs) + "};") if self.focus else "",
            decl(
                "H",
                dict(
                    zip(
                        ("ready", "onready", "init", "process", "physics"),
                        [self.keys[x] for x in HOOKS],
                    )
                ),
            ),
            '#include "types.h"',
            *defs,
            audio.compile_audio(self) if self.audio else "",
            '#include "runtime.h"',
            '#include "space.h"' if self.spatial else "",
            body,
            scenes,
            '#include "canvas.h"',
            "}",
        ]
        return "\n".join(code) + "\n"


def compile_app(data, app, sdk, args, preview_path):
    from ..dynamics import build_native

    work = app.parent
    tools = sdk / "tools/native"
    dumps = extract(args.project, data["scripts"], work)
    source = work / "app.cpp"
    project = Project(data, dumps)
    objects = []
    if os.getenv("C3D_APP_SD_ASSETS") == "1":
        if not project.spatial:
            raise ValueError("sd_assets requer uma cena 3D APP1.")
        if "CELER_APP_ASSETS_V1" not in (tools / "common/celer_app.h").read_text():
            raise ValueError("Atualize o SDK e o firmware CelerOS para APP1 com suporte a assets.bin.")
        data["sd_store"] = bytearray()
    if project.spatial:
        from . import spatial

        if project.lamps:
            data["renderer"]["script_shadows"] = any(
                "shadow_enabled" in script.members.values()
                or any(op.get("name") == "shadow_enabled"
                       for fn in script.functions for _, _, op in fn.lines)
                for script in project.scripts
            )
        spatial.renderer(
            data, work, preserve_faces=project.preserve_grid_faces,
            seams=project.ray_queries or project.grid_rays,
        )
        objects = [HERE / "raster.cpp", *spatial.host_objects()]
        build_native.licenses(["bullet"], app)
    parts = []
    if project.audio:
        if "CELER_APP_AUDIO_V1" not in (tools / "common/celer_app.h").read_text():
            raise ValueError("Atualize o SDK e o firmware CelerOS para o perfil de áudio AUD1.")
        parts, data["sound_bank"] = audio.pack(args.project, data["sounds"], app)
    source.write_text(project.generate(app / "atlas.png"))
    if (store := data.pop("sd_store", None)) is not None:
        for index, offset in enumerate(range(0, len(store), spatial.ASSET_PART)):
            part = app / ("assets1.bin" if index else "assets.bin")
            part.write_bytes(store[offset:offset + spatial.ASSET_PART])
            parts.append(part)
        print(f"APP1 · microSD {len(store)} bytes em {(len(store)+spatial.ASSET_PART-1)//spatial.ASSET_PART} arquivo(s)")
    if directory := os.environ.get("C3D_AOT_INSPECT"):
        output = Path(directory)
        output.mkdir(parents=True, exist_ok=False)
        shutil.copy2(source, output)
        for part in parts:
            shutil.copy2(part, output)
        if project.spatial:
            for f in ("behaviors.inc", "model.inc"):
                shutil.copy2(work / f, output)
        (output / "symbols.json").write_text(
            json.dumps({"fields": project.props, "methods": project.keys}, indent=2)
        )
    # Preview the exact translation unit shipped to the S31, without a JS runtime.
    host = work / "host.cpp"
    host.write_text('#include "app.cpp"\n' + (HERE / "host.cpp").read_text())
    include = tools / "common"
    subprocess.run(
        [
            "g++",
            "-std=c++17",
            "-fwrapv",
            "-O2",
            "-I",
            HERE,
            "-I",
            include,
            "-I",
            work,
            host,
            *objects,
            "-o",
            work / "host",
        ],
        check=True,
        timeout=90,
    )
    raw = work / "pixels"
    subprocess.run([work / "host", str(args.ms), raw, app / "main.clrn"], check=True, timeout=30)
    if preview_path:
        from array import array

        words = array("H", raw.read_bytes())
        if sys.byteorder == "little":
            words.byteswap()
        im = Image.frombytes(
            "RGB",
            (1024, 600),
            bytes(
                c
                for v in words
                for c in (
                    (v >> 11) * 255 // 31,
                    ((v >> 5) & 63) * 255 // 63,
                    (v & 31) * 255 // 31,
                )
            ),
        )
        im.save(preview_path)
    target = app / "main.clrn"
    if project.spatial:
        spatial.link(source, include, target)
    else:
        subprocess.run(
            [
                sys.executable,
                tools / "build_core.py",
                "--app",
                "--target",
                "esp32s31",
                "--compact",
                "core_app",
                "--include",
                HERE,
                "--include",
                include,
                "--src",
                source,
                "--src",
                tools / "runtime.c",
                "--out",
                target,
            ],
            check=True,
            timeout=120,
        )
    (app / "atlas.png").unlink()
    print(
        f"APP1: {len(dumps)} scripts, {sum(len(s.functions) for s in project.scripts)} funções nativas"
    )
