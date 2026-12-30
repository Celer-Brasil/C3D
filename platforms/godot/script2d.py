"""GDScript de nós 2D para o runtime ES5. Reutiliza o AST de rules."""

import ast
import json
from pathlib import Path
import re
import textwrap

from . import rules
from .coroutine import Coroutine


# Preservar strings e comentários durante a normalização para o parser.
TOKEN = re.compile(r"""[&$]?("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')|#.*|\$([\w/]+)|(?<![\w)])%([A-Za-z_]\w*)""")


def normalize(line):
    literals = []

    def replace(m):
        if m[0].startswith("#"):
            return ""
        if m[1]:
            literals.append("get_node(" + m[1] + ")" if m[0].startswith("$") else m[1])
            return f"\x00{len(literals) - 1}\x00"
        return 'get_node("' + (m[2] or "%" + m[3]) + '")'

    line = TOKEN.sub(replace, line)
    # The GDScript query property "from" is a Python keyword.
    line = re.sub(r"\.from\b", ".__gd_from", line)
    line = re.sub(r"\bfor (\w+)\s*:\s*\w+ in ", r"for \1 in ", line)
    line = re.sub(r"\bfunc\((\w+)\):\s*return ", r"lambda \1: ", line)
    line = re.sub(r"([{,]\s*)(\w+)\s*=(?!=)", r'\1"\2":', line)
    return re.sub(r"\x00(\d+)\x00", lambda m: literals[int(m[1])], line).rstrip()


PHYSICS_ENUMS = json.loads((Path(__file__).parent / "dynamics/enums.json").read_text())
SERVER_METHODS = set(
    "custom_shape_create soft_body_create soft_body_get_state soft_body_set_mesh soft_body_set_space "
    "soft_body_set_state soft_body_set_transform soft_body_update_rendering_server "
    "segment_shape_create convex_polygon_shape_create concave_polygon_shape_create heightmap_shape_create "
    "world_boundary_shape_create separation_ray_shape_create shape_set_margin shape_get_margin "
    "space_create space_get_param space_set_param space_is_active space_set_active set_active get_process_info "
    "body_get_collision_priority body_set_collision_priority area_set_ray_pickable body_set_ray_pickable "
    "area_attach_canvas_instance_id area_get_canvas_instance_id body_attach_canvas_instance_id body_get_canvas_instance_id "
    "joint_create joint_clear joint_get_type joint_disable_collisions_between_bodies "
    "joint_is_disabled_collisions_between_bodies joint_set_solver_priority joint_get_solver_priority "
    "joint_set_param joint_get_param pin_joint_get_local_a pin_joint_get_local_b pin_joint_set_local_a pin_joint_set_local_b "
    "generic_6dof_joint_get_angular_target_rotation generic_6dof_joint_set_angular_target_rotation "
    "free_rid circle_shape_create rectangle_shape_create capsule_shape_create box_shape_create sphere_shape_create "
    "cylinder_shape_create shape_set_data shape_get_data shape_get_type body_get_mode body_set_mode "
    "area_set_transform area_get_transform area_set_monitorable body_set_shape_as_one_way_collision "
    "body_set_axis_velocity body_set_continuous_collision_detection_mode body_get_continuous_collision_detection_mode "
    "body_set_enable_continuous_collision_detection body_is_continuous_collision_detection_enabled "
    "body_attach_object_instance_id body_get_object_instance_id area_attach_object_instance_id area_get_object_instance_id "
    "body_set_force_integration_callback body_set_state_sync_callback body_get_direct_state "
    "area_set_monitor_callback area_set_area_monitor_callback "
    "body_test_motion space_get_direct_state body_get_state body_set_state body_get_param body_set_param "
    "area_get_param area_set_param body_get_space area_get_space "
    "body_set_axis_lock body_is_axis_locked body_add_collision_exception body_remove_collision_exception "
    "body_set_omit_force_integration body_is_omitting_force_integration body_reset_mass_properties".split()
)
for family in ("pin","groove","damped_spring","hinge","slider","cone_twist","generic_6dof"):
    SERVER_METHODS.add(f"joint_make_{family}")
    if family != "groove":
        for verb in ("get","set"):
            SERVER_METHODS.add(f"{family}_joint_{verb}_param")
            if family in ("pin","hinge","generic_6dof"):
                SERVER_METHODS.add(f"{family}_joint_{verb}_flag")
SERVER_METHODS.update(f"{kind}_{verb}_collision_{prop}" for kind in ("area", "body")
                      for verb in ("get", "set") for prop in ("mask", "layer"))
SERVER_METHODS.update(f"body_{verb}_{prop}" for verb in ("get", "set")
                      for prop in ("constant_force", "constant_torque", "max_contacts_reported"))
SERVER_METHODS.update(f"{kind}_{method}" for kind in ("area","body") for method in
                      "create set_space add_shape set_shape get_shape get_shape_count set_shape_disabled set_shape_transform get_shape_transform remove_shape clear_shapes".split())
SERVER_METHODS.update(f"soft_body_{verb}_{key}" for verb in ("set", "get") for key in
                      ("collision_layer collision_mask simulation_precision total_mass linear_stiffness shrinking_factor "
                       "pressure_coefficient damping_coefficient drag_coefficient").split())
SERVER_METHODS.update("soft_body_" + key for key in
                      ("get_space get_bounds set_ray_pickable get_point_global_position is_point_pinned pin_point "
                       "move_point remove_all_pinned_points apply_point_force apply_point_impulse apply_central_force "
                       "apply_central_impulse add_collision_exception remove_collision_exception").split())
DYNAMICS_METHODS = set(
    "set_point_cloud get_min_height get_max_height is_backface_collision_enabled set_backface_collision_enabled "
    "is_floor_constant_speed_enabled set_floor_constant_speed_enabled is_floor_block_on_wall_enabled "
    "set_floor_block_on_wall_enabled is_slide_on_ceiling_enabled set_slide_on_ceiling_enabled "
    "get_canvas get_navigation_map get_scenario get_environment set_environment get_fallback_environment "
    "set_fallback_environment get_camera_attributes set_camera_attributes "
    "make_convex_from_siblings update_map_data_from_image get_canvas_item get_debug_mesh draw "
    "get_surface_count surface_get_arrays "
    "collide collide_with_motion collide_and_get_contacts collide_with_motion_and_get_contacts "
    "get_mesh get_joint_rid is_motor_enabled is_angular_limit_enabled get_angular_target_rotation set_angular_target_rotation "
    "clear_angular_target_rotation has_target_rotation get_param set_param get_flag set_flag "
    "is_using_continuous_collision_detection is_gravity_a_point set_gravity_is_point "
    "get_gravity_space_override_mode set_gravity_space_override_mode "
    "get_linear_damp_space_override_mode set_linear_damp_space_override_mode "
    "get_angular_damp_space_override_mode set_angular_damp_space_override_mode "
    "get_direct_space_state get_space get_exclude_bodies set_exclude_bodies get_exclude_objects set_exclude_objects "
    "is_recovery_as_collision_enabled set_recovery_as_collision_enabled is_collide_separation_ray_enabled set_collide_separation_ray_enabled "
    "is_enabled set_enabled get_exclude_parent_body set_exclude_parent_body get_target_position set_target_position "
    "get_inverse_inertia_tensor get_principal_inertia_axes get_collision_result get_max_results set_max_results "
    "get_hit_length add_excluded_object remove_excluded_object clear_excluded_objects get_length set_length "
    "get_margin set_margin get_shape set_shape is_in_contact get_contact_body get_contact_normal get_contact_point "
    "get_rpm get_skidinfo set_use_as_traction set_use_as_steering is_used_as_traction is_used_as_steering "
    "get_bone_id get_joint get_bone_global_pose find_bone is_simulating_physics physical_bones_start_simulation "
    "physical_bones_stop_simulation physical_bones_add_collision_exception physical_bones_remove_collision_exception "
    "is_able_to_sleep set_can_sleep is_using_custom_integrator set_use_custom_integrator "
    "get_point_count get_point_transform set_point_pinned is_point_pinned get_physics_rid "
    "is_rough set_rough is_absorbent set_absorbent is_freeze_enabled set_freeze_enabled set_sleeping "
    "is_lock_rotation_enabled set_lock_rotation_enabled get_continuous_collision_detection_mode "
    "set_continuous_collision_detection_mode is_continuous_collision_detection_enabled set_use_continuous_collision_detection "
    "is_contact_monitor_enabled set_contact_monitor is_floor_stop_on_slope_enabled set_floor_stop_on_slope_enabled "
    "is_monitoring is_monitorable is_ray_pickable is_pickable set_monitoring set_monitorable set_ray_pickable set_pickable "
    "set_axis_velocity get_velocity_at_position get_last_motion get_platform_angular_velocity "
    "is_sync_to_physics_enabled set_sync_to_physics is_overriding_audio_bus set_audio_bus_override "
    "is_using_reverb_bus set_use_reverb_bus get_reverb_amount set_reverb_amount get_reverb_uniformity set_reverb_uniformity "
    "resource_changed is_one_way_collision_enabled set_one_way_collision get_enable_debug_fill set_enable_debug_fill "
    "create_shape_owner remove_shape_owner shape_owner_add_shape shape_owner_remove_shape shape_owner_clear_shapes "
    "get_shape_owner_one_way_collision_direction shape_owner_set_one_way_collision_direction "
    "get_shape_owners shape_find_owner shape_owner_get_owner shape_owner_get_shape shape_owner_get_shape_count "
    "shape_owner_get_shape_index shape_owner_get_transform shape_owner_set_transform is_shape_owner_disabled "
    "shape_owner_set_disabled is_shape_owner_one_way_collision_enabled shape_owner_set_one_way_collision "
    "get_shape_owner_one_way_collision_margin shape_owner_set_one_way_collision_margin "
    "look_at apply_central_impulse apply_impulse apply_central_force apply_force apply_torque apply_torque_impulse "
    "apply_floor_snap add_constant_force add_constant_central_force add_constant_torque "
    "add_collision_exception_with remove_collision_exception_with get_collision_exceptions "
    "get_contact_collider get_contact_collider_id get_contact_collider_object get_contact_collider_shape "
    "get_contact_local_shape get_contact_local_normal get_contact_impulse get_contact_local_position "
    "get_contact_collider_position get_contact_local_velocity_at_position get_contact_collider_velocity_at_position "
    "set_sleep_state get_inverse_mass get_inverse_inertia get_total_gravity get_total_linear_damp get_total_angular_damp "
    "get_step get_center_of_mass_local get_angle get_transform set_transform get_center_of_mass "
    "get_linear_velocity set_linear_velocity get_angular_velocity set_angular_velocity "
    "get_constant_force set_constant_force get_constant_torque set_constant_torque "
    "get_collision_layer set_collision_layer get_collision_mask set_collision_mask is_sleeping "
    "set_axis_lock get_axis_lock get_space_state integrate_forces get_velocity_at_local_position "
    "get_contact_count get_rid get_world_2d get_world_3d intersect_ray intersect_point intersect_shape cast_motion get_rest_info "
    "test_move get_collision_depth get_collision_local_shape get_collision_safe_fraction get_collision_unsafe_fraction "
    "get_depth get_local_shape get_collider_shape_index "
    "collide_shape intersect_ray_into intersect_point_into intersect_shape_into cast_motion_into collide_shape_into get_rest_info_into "
    "get_intersection_count get_max_intersections set_max_intersections get_max_collisions set_max_collisions "
    "get_point_on_colliding_shape get_point_on_queried_shape get_safe_fraction get_unsafe_fraction "
    "get_collider_id get_collider_face_index get_collider_velocity get_point "
    "add_exception add_exception_rid remove_exception remove_exception_rid clear_exceptions "
    "get_collider_shape get_collider_rid get_collision_face_index get_collision_count force_shapecast_update "
    "get_closest_collision_safe_fraction get_closest_collision_unsafe_fraction "
    "force_raycast_update is_colliding get_collider get_collision_point get_collision_normal get_colliding_bodies".split()
)
JOINT_FIELDS = set(("bias node_a node_b exclude_nodes_from_collision solver_priority motor_enabled "
                    "angular_limit_enabled angular_limit_upper angular_limit_lower softness motor_target_velocity "
                    "damping rest_length stiffness initial_offset").split())
DYNAMICS_METHODS.update(f"{verb}_{key}" for verb in ("get","set") for key in JOINT_FIELDS)
DYNAMICS_METHODS.update(f"{verb}_{key}_{axis}" for verb in ("get","set") for key in ("param","flag") for axis in "xyz")
EXTRA_FIELDS = set((
    "wind_source_path wind_force_magnitude wind_attenuation_factor audio_bus_name reverb_bus_name "
    "capture_input_on_drag one_way_collision_direction one_way_collision_margin debug_color debug_shape_custom_color "
    "debug_shape_thickness build_mode depth polygon platform_wall_layers wall_min_slide_angle "
    "a b segments points faces map_width map_depth map_data plane "
    "brake engine_force steering suspension_stiffness suspension_travel suspension_max_force damping_compression "
    "damping_relaxation radius roll_influence friction_slip suspension_rest_length auto_configure_joint "
    "bone2d_index bone2d_nodepath follow_bone_when_simulating simulate_physics joint_type joint_rotation "
    "joint_offset body_offset friction bounce gravity_scale mass linear_damp angular_damp linear_damp_mode "
    "angular_damp_mode linear_stiffness simulation_precision damping_coefficient drag_coefficient pressure_coefficient "
    "shrinking_factor total_mass parent_collision_ignore disable_mode center_of_mass_mode center_of_mass inertia "
    "freeze_mode max_contacts_reported velocity floor_max_angle floor_snap_length platform_floor_layers platform_on_leave "
    "up_direction max_slides safe_margin motion_mode physics_material_override priority gravity gravity_direction "
    "gravity_point_center gravity_point_unit_distance gravity_space_override linear_damp_space_override "
    "angular_damp_space_override collision_priority constant_linear_velocity constant_angular_velocity"
).split())
DYNAMICS_METHODS.update(f"{verb}_{key}" for verb in ("get", "set") for key in
                        "normal distance height mid_height length slide_on_slope custom_solver_bias from to exclude shape_rid motion canvas_instance_id".split())
for key in ("hit_back_faces", "hit_from_inside", "collide_with_areas", "collide_with_bodies"):
    DYNAMICS_METHODS.update(("is_" + key + "_enabled", "set_" + key))
DYNAMICS_METHODS.update(f"{verb}_{field}" for field in EXTRA_FIELDS for verb in ("get","set"))
SERVER_METHODS.update("body_" + k for k in DYNAMICS_METHODS if k.startswith(("apply_", "add_constant_"))
                      and k != "apply_floor_snap")
NODE_METHODS = set(
    "get_draw_mode is_hovered get_viewport get_node get_tree get_child get_children get_child_count add_child move_child "
    "add_sibling reparent is_ancestor_of remove_child get_parent queue_free queue_redraw hide show is_inside_tree is_queued_for_deletion request_ready "
    "get_node_or_null has_node get_index add_to_group remove_from_group is_in_group get_groups "
    "emit_signal connect disconnect is_connected call_deferred get_viewport_rect get_viewport_size "
    "get_physics_process_delta_time get_process_delta_time get_gravity move_and_slide move_and_collide "
    "is_on_floor is_on_wall is_on_ceiling get_floor_normal get_wall_normal get_real_velocity get_platform_velocity get_floor_angle is_on_floor_only is_on_ceiling_only is_on_wall_only "
    "get_last_slide_collision get_slide_collision_count get_slide_collision get_position_delta "
    "get_overlapping_areas get_overlapping_bodies overlaps_body overlaps_area has_overlapping_bodies "
    "has_overlapping_areas set_collision_layer_value set_collision_mask_value get_collision_layer_value "
    "get_collision_mask_value set_deferred set_position get_position set_global_position "
    "get_global_position set_size get_size get_rect get_global_rect set_visible is_visible "
    "is_visible_in_tree set_text get_text set_disabled is_disabled set_pressed is_pressed "
    "set_pressed_no_signal set_value set_value_no_signal get_value get_combined_minimum_size "
    "get_minimum_size set_custom_minimum_size get_custom_minimum_size queue_sort set_columns get_columns".split()
)
PROPERTIES = EXTRA_FIELDS | JOINT_FIELDS | {"d","heights","backface_collision","width","depth","max_height","min_height"} | set(
    "physics_material_override rough absorbent "
    "wheel_rest_length wheel_radius wheel_roll_influence wheel_friction_slip use_as_traction use_as_steering spring_length point_count "
    "action_mode button_down button_up texture_pressed texture_disabled texture_hover texture_hover_pressed "
    "linear_velocity angular_velocity constant_force constant_torque mass gravity_scale can_sleep sleeping "
    "center_of_mass center_of_mass_mode inertia custom_integrator lock_rotation continuous_cd freeze_mode "
    "axis_lock_linear_x axis_lock_linear_y axis_lock_linear_z axis_lock_angular_x axis_lock_angular_y axis_lock_angular_z "
    "priority gravity gravity_point gravity_point_center gravity_point_unit_distance gravity_direction "
    "gravity_space_override linear_damp_space_override angular_damp_space_override linear_damp angular_damp linear_damp_mode angular_damp_mode "
    "body_shape_entered body_shape_exited area_shape_entered area_shape_exited "
    "transform global_transform shape hit_from_inside hit_back_faces exclude_parent collide_with_bodies collide_with_areas collision_result max_results margin "
    "contact_monitor max_contacts_reported freeze target_position enabled "
    "size value step min_value max_value texture_normal columns custom_minimum_size "
    "size_flags_horizontal size_flags_vertical toggle_mode "
    "position visible text theme_type_variation disabled button_pressed wait_time time_left paused name "
    "one_shot autostart pressed toggled gui_input value_changed animation_finished timeout "
    "child_entered_tree child_exiting_tree child_order_changed tree_entered tree_exited tree_exiting ready velocity global_position rotation floor_snap_length "
    "collision_layer collision_mask monitoring monitorable body_entered body_exited sleeping_state_changed area_entered area_exited "
    "canvas navigation_map scenario environment fallback_environment camera_attributes "
    "sync_to_physics audio_bus_override reverb_bus_enabled reverb_bus_amount reverb_bus_uniformity mesh one_way_collision debug_fill floor_constant_speed floor_block_on_wall slide_on_ceiling up_direction platform_on_leave platform_floor_layers floor_max_angle floor_stop_on_slope max_slides safe_margin motion_mode".split()
)
FLAGS = {
    "CONNECT_ONE_SHOT": "4",
    "CONNECT_DEFERRED": "1",
    "CONNECT_REFERENCE_COUNTED": "8",
    "CONNECT_APPEND_SOURCE_OBJECT": "16",
}
BUILTINS = {
    "randf": "Math.random",
    "randi_range": "randomRange",
    "len": "lengthOf",
    "wrapi": "wrap",
    "preload": "packed",
    "Rect2": "rect2",
    "Vector3": "vec3",
    "Vector2": "vec",
    "Vector2i": "ivec",
    "is_instance_valid": "valid",
    "Signal": "signal",
    "abs": "Math.abs",
    "min": "Math.min",
    "max": "Math.max",
    "String": "String",
    "move_toward": "moveToward",
    "sign": "signNumber",
    "signf": "signNumber",
}


# Não deixar uma chamada desconhecida em um ramo que só roda no dispositivo.
RUNTIME_METHODS = NODE_METHODS | set(
    "has_point get_center get_area has_area intersects get_normal get_collider get_position get_travel get_remainder get_visible_rect change_scene_to_file quit instantiate emit connect start stop is_stopped play "
    "create_timer get_nodes_in_group get_first_node_in_group get_node_count_in_group call_group set_group "
    "is_action_pressed is_action_just_pressed is_action_just_released get_action_strength get_action_raw_strength "
    "action_press action_release get_axis get_vector is_key_pressed is_physical_key_pressed is_mouse_button_pressed "
    "is_joy_button_pressed get_joy_axis has_action get_actions action_get_deadzone set_input_as_handled "
    "is_input_handled is_pressed is_echo is_action is_action_released "
    "file_exists open get_open_error get_as_text store_string new parse get_data stringify".split()
)


class Compiler(rules.Method):
    def __init__(self, fields, methods, globals_, signals, project_methods, dynamics):
        super().__init__({x: x for x in fields | PROPERTIES | signals}, {}, {})
        self.globals = globals_
        self.supported = RUNTIME_METHODS | project_methods | methods
        self.script_methods = methods
        self.calls = methods | NODE_METHODS
        self.dynamics = dynamics
        if dynamics:
            self.calls |= DYNAMICS_METHODS
            self.supported |= DYNAMICS_METHODS | SERVER_METHODS
        self.backing = None
        self.enums = set()
        self.number_fields = set()
        self.numbers = set()
        self.classes = {}

    def binary(self, op, a, b):
        if isinstance(op, ast.Mod) and a.startswith('"'):
            return f"formatText({a},{b})"
        if isinstance(op, (ast.Sub, ast.Mult)):
            return ("sub" if isinstance(op, ast.Sub) else "mul") + f"({a},{b})"
        if isinstance(op, ast.Div):
            return f"({a}/{b})"
        return super().binary(op, a, b)

    def numeric(self, node):
        if isinstance(node, ast.Constant):
            return type(node.value) in (int, float)
        if isinstance(node, ast.Name):
            return node.id in (self.numbers if node.id in self.locals else self.number_fields)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return self.numeric(node.operand)
        return (
            isinstance(node, ast.BinOp)
            and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div))
            and self.numeric(node.left)
            and self.numeric(node.right)
        )

    def expr(self, node):
        e = self.expr
        if self.dynamics and isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return f"gdMul({e(node.operand)},-1)"
        # Preservar os caminhos de Variant para vetores e tipos desconhecidos.
        # Em expressões declaradas numéricas, o operador ES5 evita uma chamada
        # de função e testes de Array a cada operação.
        if isinstance(node, ast.BinOp) and self.numeric(node):
            op = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/"}[type(node.op)]
            return f"({e(node.left)} {op} {e(node.right)})"
        if (
            isinstance(node, ast.Compare)
            and len(node.ops) == 1
            and isinstance(node.ops[0], (ast.Eq, ast.NotEq))
        ):
            a, b = node.left, node.comparators[0]
            if any(
                isinstance(term, ast.Constant)
                or self.numeric(term)
                or isinstance(term, ast.Name)
                and term.id in ("true", "false", "null")
                or isinstance(term, ast.Attribute)
                and isinstance(term.value, ast.Name)
                and term.value.id in self.enums
                and term.value.id not in self.locals
                for term in (a, b)
            ):
                op = "===" if isinstance(node.ops[0], ast.Eq) else "!=="
                return f"({e(a)}{op}{e(b)})"
        if isinstance(node, ast.Name) and node.id not in self.locals:
            if node.id == self.backing:
                return "m.$" + node.id
            if node.id in FLAGS:
                return FLAGS[node.id]
            if self.dynamics and node.id in ("PhysicsServer2D", "PhysicsServer3D"):
                return f"world.server({node.id[-2]})"
            if node.id in ("Input", "InputMap"):
                return "gdInput"
            if re.fullmatch(r"(?:KEY|JOY_BUTTON|JOY_AXIS|MOUSE_BUTTON)_[A-Z0-9_]+", node.id):
                if node.id in self.constants:
                    return str(self.constants[node.id])
            if node.id in ("MOUSE_BUTTON_LEFT", "MOUSE_BUTTON_RIGHT"):
                return "1" if node.id.endswith("LEFT") else "2"
            if node.id in self.calls:
                return "m." + node.id
            if node.id == "self":
                return "m"
            if node.id in self.globals:
                return "globals." + node.id
            if node.id in ("FileAccess", "OK", "JSON"):
                return {"JSON": "Json", "OK": "0", "FileAccess": "files"}[node.id]
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], ast.Is):
            test = node.comparators[0]
            if isinstance(test, ast.Name) and test.id in self.classes:
                return f"({e(node.left)}.script==={json.dumps(self.classes[test.id])})"
            if isinstance(test, ast.Name) and test.id in ("RigidBody3D", "RigidBody2D", "Area3D", "Area2D"):
                return f"({e(node.left)}.type==='{test.id}')"
            if isinstance(node.comparators[0], ast.Name) and node.comparators[0].id in {
                "InputEventKey",
                "InputEventMouseButton",
                "InputEventMouseMotion",
                "InputEventScreenTouch",
                "InputEventScreenDrag",
                "InputEventJoypadButton",
                "InputEventJoypadMotion",
            }:
                return f"({e(node.left)}.type==='{node.comparators[0].id}')"
            if isinstance(node.comparators[0], ast.Name) and node.comparators[0].id == "float":
                return f'(typeof {e(node.left)}==="number")'
        # O tamanho lógico da viewport é fixo. Evitar construir Rect2
        # quando o script pede apenas uma cópia do seu Vector2 de tamanho.
        if isinstance(node, ast.Attribute) and node.attr == "size" and isinstance(node.value, ast.Call):
            call = node.value
            if not call.args and not call.keywords:
                if (
                    isinstance(call.func, ast.Name)
                    and call.func.id == "get_viewport_rect"
                    and call.func.id not in self.script_methods
                ):
                    return "data.size.slice()"
                if (
                    isinstance(call.func, ast.Attribute)
                    and call.func.attr == "get_visible_rect"
                    and isinstance(call.func.value, ast.Call)
                    and isinstance(call.func.value.func, ast.Name)
                    and call.func.value.func.id == "get_viewport"
                    and not call.func.value.args
                    and not call.func.value.keywords
                    and "get_viewport" not in self.script_methods
                ):
                    return "data.size.slice()"
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "Gd":
            return e(ast.Name(id=node.attr))
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if self.dynamics and node.attr in PHYSICS_ENUMS.get(node.value.id,{}):
                return str(PHYSICS_ENUMS[node.value.id][node.attr])
            if self.dynamics and node.value.id in ("PhysicsServer2D", "PhysicsServer3D"):
                for prefix, names in (
                    ("AREA_BODY_", "ADDED REMOVED"),
                    ("BODY_MODE_", "STATIC KINEMATIC RIGID RIGID_LINEAR"),
                    ("SHAPE_", "WORLD_BOUNDARY SEPARATION_RAY SEGMENT CIRCLE RECTANGLE CAPSULE" if node.value.id=="PhysicsServer2D" else "WORLD_BOUNDARY SEPARATION_RAY SPHERE BOX CAPSULE CYLINDER"),
                    ("BODY_STATE_", "TRANSFORM LINEAR_VELOCITY ANGULAR_VELOCITY SLEEPING CAN_SLEEP"),
                    ("BODY_PARAM_", "BOUNCE FRICTION MASS INERTIA CENTER_OF_MASS GRAVITY_SCALE LINEAR_DAMP_MODE ANGULAR_DAMP_MODE LINEAR_DAMP ANGULAR_DAMP"),
                    ("AREA_PARAM_", "GRAVITY_OVERRIDE_MODE GRAVITY GRAVITY_VECTOR GRAVITY_IS_POINT GRAVITY_POINT_UNIT_DISTANCE LINEAR_DAMP_OVERRIDE_MODE LINEAR_DAMP ANGULAR_DAMP_OVERRIDE_MODE ANGULAR_DAMP PRIORITY"),
                ):
                    keys = [prefix + name for name in names.split()]
                    if node.attr in keys:
                        return str(keys.index(node.attr))
            if self.dynamics and node.attr == "IDENTITY":
                if node.value.id == "Transform2D":
                    return "({origin:[0,0],rotation:0})"
                if node.value.id == "Transform3D":
                    return "({origin:[0,0,0],rotation:[0,0,0]})"
                if node.value.id == "Quaternion":
                    return "[0,0,0,1]"
                if node.value.id == "Basis":
                    return "[0,0,0]"
            if self.dynamics and node.value.id in ("Area2D","Area3D","RigidBody2D","RigidBody3D","PhysicsServer3D","PhysicsBody3D"):
                constants = {"SPACE_OVERRIDE_DISABLED":0, "SPACE_OVERRIDE_COMBINE":1,
                    "SPACE_OVERRIDE_COMBINE_REPLACE":2, "SPACE_OVERRIDE_REPLACE":3,
                    "SPACE_OVERRIDE_REPLACE_COMBINE":4, "DAMP_MODE_COMBINE":0,"DAMP_MODE_REPLACE":1,
                    "CENTER_OF_MASS_MODE_AUTO":0,"CENTER_OF_MASS_MODE_CUSTOM":1,
                    "FREEZE_MODE_STATIC":0,"FREEZE_MODE_KINEMATIC":1,
                    "CCD_MODE_DISABLED":0,"CCD_MODE_CAST_RAY":1,"CCD_MODE_CAST_SHAPE":2}
                for i,axis in enumerate(("LINEAR_X","LINEAR_Y","LINEAR_Z","ANGULAR_X","ANGULAR_Y","ANGULAR_Z")):
                    constants["BODY_AXIS_"+axis]=1<<i
                    constants["AXIS_"+axis]=1<<i
                if node.attr in constants:
                    return str(constants[node.attr])
            if node.value.id == "BaseButton":
                modes = {
                    "ACTION_MODE_BUTTON_PRESS": 0,
                    "ACTION_MODE_BUTTON_RELEASE": 1,
                    "DRAW_NORMAL": 0,
                    "DRAW_PRESSED": 1,
                    "DRAW_HOVER": 2,
                    "DRAW_DISABLED": 3,
                    "DRAW_HOVER_PRESSED": 4,
                }
                if node.attr in modes:
                    return str(modes[node.attr])
            if node.value.id == "Object" and node.attr in FLAGS:
                return FLAGS[node.attr]
            if node.value.id == "Vector3" and node.attr in ("AXIS_X","AXIS_Y","AXIS_Z"):
                return str("XYZ".index(node.attr[-1]))
            if node.value.id == "Vector3":
                vectors = dict(ZERO=[0,0,0], ONE=[1,1,1], FORWARD=[0,0,-1], BACK=[0,0,1],
                               UP=[0,1,0], DOWN=[0,-1,0], LEFT=[-1,0,0], RIGHT=[1,0,0])
                if node.attr in vectors:
                    return json.dumps(vectors[node.attr])
            if node.value.id in ("Vector2", "Vector2i"):
                if node.attr == "ONE":
                    return "[1, 1]"
                if node.attr in rules.VECTORS:
                    return json.dumps(rules.VECTORS[node.attr])
        if isinstance(node, ast.Lambda) and len(node.args.args) == 1:
            arg = node.args.args[0].arg
            saved, numbers = self.locals, self.numbers
            self.locals = saved | {arg}
            self.numbers = numbers - {arg}
            result = f"function(_{arg}){{return {e(node.body)};}}"
            self.locals, self.numbers = saved, numbers
            return result
        if isinstance(node, ast.Call) and not node.keywords:
            f = node.func
            args = ",".join(map(e, node.args))
            if isinstance(f, ast.Name):
                if self.dynamics and f.id=="Color" and len(node.args) in (3,4):
                    return f"[{args}]"
                if self.dynamics and f.id=="NodePath" and len(node.args)==1:
                    return args
                if self.dynamics and f.id=="Quaternion" and len(node.args) in (0,4):
                    return f"[{args}]" if args else "[0,0,0,1]"
                if self.dynamics and f.id == "Callable":
                    if not args:
                        return "null"
                    if len(node.args) == 2:
                        return f"{e(node.args[0])}[{e(node.args[1])}]"
                if self.dynamics and f.id in ("PackedVector2Array","PackedVector3Array","PackedFloat32Array"):
                    return f"({args}).slice()" if args else "[]"
                if self.dynamics and f.id == "Plane" and len(node.args) in (1,2,4):
                    if len(node.args)==4:
                        return f"({{normal:[{','.join(e(x) for x in node.args[:3])}],d:{e(node.args[3])}}})"
                    return f"({{normal:{e(node.args[0])},d:{e(node.args[1]) if len(node.args)==2 else '0'}}})"
                if self.dynamics and f.id == "RID" and not args:
                    return "0"
                if self.dynamics and f.id in ("Transform2D", "Transform3D") and len(node.args) == 2:
                    return f"({{rotation:{e(node.args[0])},origin:{e(node.args[1])}}})"
                if f.id in ("print_debug", "push_warning", "push_error"):
                    return f"diagnostic({args})"
                if self.dynamics and f.id == "lerp" and len(node.args) == 3:
                    return f"interpolateValue({args})"
                if self.dynamics and f.id == "linear_to_db" and len(node.args) == 1:
                    return f"(20*Math.log({args})/Math.LN10)"
                if self.dynamics and f.id == "load" and len(node.args) == 1:
                    return f"audioResource({args})"
                if f.id in self.calls:
                    return f"m.{f.id}({args})"
                if f.id in ("Vector2", "Vector2i") and not node.args:
                    return "[0,0]"
                if f.id == "clamp" and len(node.args) == 3:
                    a, lo, hi = map(e, node.args)
                    return f"Math.max({lo},Math.min({hi},{a}))"
                if f.id in BUILTINS:
                    return f"{BUILTINS[f.id]}({args})"
            if isinstance(f, ast.Attribute):
                name = f.attr
                if isinstance(f.value, ast.Name) and not args:
                    if f.value.id == "Engine" and name == "get_license_text":
                        return "data.engine_license"
                    if name == "new" and f.value.id in self.classes:
                        return f"make(data.script_classes[{json.dumps(f.value.id)}])"
                if self.dynamics and name in ("dot", "distance_to") and len(node.args) == 1:
                    return f"vectorMetric({e(f.value)},{args},{str(name == 'dot').lower()})"
                if self.dynamics and name == "length" and not args and (
                        isinstance(f.value, ast.Name) and f.value.id in ("position", "linear_velocity", "velocity", "angular_velocity")
                        or isinstance(f.value, ast.Attribute) and f.value.attr in ("position","linear_velocity","velocity","origin")):
                    return f"vectorMetric({e(f.value)},[0,0,0],false)"
                if name == "resize" and len(node.args) == 1:
                    return f"resizeArray({e(f.value)},{args})"
                if name == "pick_random" and not args:
                    return f"randomItem({e(f.value)})"
                if (self.dynamics and isinstance(f.value, ast.Name) and
                        re.fullmatch(r"Physics(Ray|Point|Shape)QueryParameters[23]D",f.value.id)
                        and name in ("new","create")):
                    return f'queryParameters("{f.value.id}"{"," if args else ""}{args})'
                if self.dynamics and name == "new" and isinstance(f.value, ast.Name) and not args:
                    if f.value.id == "PhysicsMaterial":
                        return "physicsMaterial({friction:1,bounce:0,rough:false,absorbent:false})"
                    if re.fullmatch(r"PhysicsTestMotionParameters[23]D", f.value.id):
                        return f"motionOptions({f.value.id[-2]})"
                    if re.fullmatch(r"PhysicsTestMotionResult[23]D", f.value.id):
                        return "motionResult(false)"
                    if re.fullmatch(r"KinematicCollision[23]D", f.value.id):
                        return "motionResult(true)"
                    if re.fullmatch(r"Physics(Intersect(Ray|Point|Shape)|CastMotion|CollideShape|GetRestInfo)Result[23]D",f.value.id):
                        return f'queryResult("{f.value.id}")'
                    if f.value.id in ("WorldBoundaryShape3D","SegmentShape2D","HeightMapShape3D",
                                      "ConvexPolygonShape2D","ConvexPolygonShape3D",
                                      "ConcavePolygonShape2D","ConcavePolygonShape3D","WorldBoundaryShape2D","SeparationRayShape2D","SeparationRayShape3D",
                                      "CircleShape2D", "CapsuleShape2D", "RectangleShape2D",
                                      "BoxShape3D", "SphereShape3D", "CylinderShape3D", "CapsuleShape3D"):
                        return f'shapeResource(queryShape("{f.value.id}"))'
                if (
                    name == "new"
                    and isinstance(f.value, ast.Name)
                    and not args
                    and f.value.id
                    in {
                        "Control",
                        "GridContainer",
                        "Label",
                        "Button",
                        "TextureButton",
                        "HSlider",
                        "ColorRect",
                    }
                ):
                    return f'make(data.constructors["{f.value.id}"])'
                if name == "new" and isinstance(f.value, ast.Name) and not args:
                    if f.value.id == "Node":
                        return 'make({name:"Node",type:"Node"})'
                    if f.value.id == "Node2D":
                        return 'make({name:"Node2D",type:"Node2D",position:[0,0],rotation:0,visible:true})'
                if name == "new" and isinstance(f.value, ast.Name) and f.value.id == "Timer" and not args:
                    return 'make({name:"Timer",type:"Timer",one_shot:false,wait_time:1,time_left:0})'
                if name in ("bind", "unbind"):
                    return f"{name}Args({e(f.value)},[{args}])"
                if name == "normalized" and not args:
                    return f"unit({e(f.value)})"
                if name in ("to_lower", "to_upper") and not args:
                    return e(f.value) + (".toLowerCase()" if name == "to_lower" else ".toUpperCase()")
                if name == "shuffle":
                    return f"shuffle({e(f.value)})"
                if name == "duplicate" and args == "true":
                    return f"duplicate({e(f.value)})"
                if name == "is_empty":
                    if self.dynamics:
                        return f"queryEmpty({e(f.value)})"
                    return f"({e(f.value)}.length===0)"
                if name in {"push_back", "filter", "slice", "any", "all"}:
                    method = {"push_back": "push", "any": "some", "all": "every"}.get(name, name)
                    return f"{e(f.value)}.{method}({args})"
                if (
                    name == "has_point"
                    and isinstance(f.value, ast.Call)
                    and isinstance(f.value.func, ast.Name)
                    and f.value.func.id == "Rect2i"
                ):
                    return super().expr(node)
                if name not in {
                    "get",
                    "append",
                    "erase",
                    "find",
                    "size",
                    "has",
                    "count",
                    "length",
                    "keys",
                    "back",
                    "pop_front",
                    "pop_back",
                    "duplicate",
                    "clear",
                    "push_front",
                    "split",
                }:
                    if name.startswith("__") or name in ("constructor", "prototype"):
                        raise ValueError("Método inválido " + name)
                    if name not in self.supported:
                        raise ValueError("Método 2D sem suporte: " + ast.unparse(f))
                    return f"{e(f.value)}.{name}({args})"
        return super().expr(node)

    def statement(self, node):
        if isinstance(node, ast.Pass):
            return ";"
        if isinstance(node, ast.For) and isinstance(node.target, ast.Name):
            it = node.iter
            if not (isinstance(it, ast.Call) and isinstance(it.func, ast.Name) and it.func.id == "range"):
                self.loops += 1
                i = str(self.loops)
                return (
                    f"for(var a{i}={self.expr(it)},i{i}=0;i{i}<lengthOf(a{i});i{i}++){{"
                    f"{self.expr(node.target)}=typeof a{i}==='number'?i{i}:a{i}[i{i}];"
                    + self.block(node.body)
                    + "}"
                )
        result = super().statement(node)
        # Escrita indireta pode alterar position.x, size.y ou outro vetor
        # compartilhado com um controle, sem passar pelo setter do nó.
        if isinstance(node, (ast.Assign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(
                isinstance(t, ast.Subscript) or isinstance(t, ast.Attribute) and t.attr in ("x", "y", "z")
                for t in targets
            ):
                result = "invalidateLayout();" + result
        return result

    def function(self, params, body, backing=None):
        # Python interpreta identificadores em case como captura. O Godot
        # interpreta constantes nomeadas como valores.
        body = re.sub(
            r"^(\s+)([A-Z][A-Z_0-9]*|[0-9]+|\w+\.\w+):$",
            lambda m: m[1] + "case " + ("Gd." + m[2] if m[2].isidentifier() else m[2]) + ":",
            body,
            flags=re.M,
        )
        tree = rules._parse(body)
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr == "__gd_from":
                node.attr = "from"
        self.backing = backing
        args = {}
        for param in params.split(","):
            if param.strip():
                name, _, default = param.partition("=")
                args[name.partition(":")[0].strip()] = default.strip()
        declared = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        explicit = set(re.findall(r"^\s*var (\w+)\b", body, re.M))
        self.locals = set(args) | explicit | (declared - self.fields.keys())
        self.numbers = set(re.findall(r"^\s*var (\w+)\s*:\s*(?:int|float)\s*=", body, re.M))
        self.numbers.update(re.findall(r"(?:^|,)\s*(\w+)\s*:\s*(?:int|float)\s*(?=,|=|$)", params))
        # O mesmo identificador pode ser reutilizado em blocos diferentes.
        for name in tuple(self.numbers):
            if len(re.findall(rf"^\s*(?:var|for) {name}\b", body, re.M)) + (name in args) > 1:
                self.numbers.discard(name)
        variables = sorted(self.locals - set(args))
        header = "function(" + ",".join("_" + a for a in args) + "){"
        if variables:
            header += "var " + ",".join("_" + v for v in variables) + ";"
        for arg, default in args.items():
            if default:
                header += f"if(_{arg}===undefined)_{arg}={self.expr(ast.parse(default, mode='eval').body)};"
        if any(isinstance(n, ast.Await) for n in ast.walk(tree)):
            return header + Coroutine(self).emit(tree.body)
        return header + self.block(tree.body)[1:]


def blocks(lines):
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        start = i
        while i < len(lines) and lines[i].startswith((" ", "\t")):
            i += 1
        yield line, textwrap.dedent("\n".join(lines[start:i]))


def logical_lines(source):
    # Godot accepts newlines in quoted literals and enum declarations.
    # Collapse them before applying the per-line indentation grammar.
    def compact(match):
        literal = match[0]
        if literal.startswith("#") or "\n" not in literal:
            return literal
        return literal.replace("\n", r"\n").replace("\t", r"\t")
    source = re.sub(r"""#[^\n]*|"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'""", compact, source)
    source = re.sub(r"(?m)^enum (\w+)\s*\{([\w,\s]+)\}", lambda m:
                    "enum " + m[1] + " {" + " ".join(m[2].split()) + "}", source)
    return source.splitlines()


def compile_script(source, globals_, project_methods=frozenset(), constants=None, dynamics=False, classes=None):
    lines = [normalize(line) for line in logical_lines(source)]
    variables, methods, signals = {}, {}, set()
    number_fields, enums = set(), set()
    ready = False
    for line, body in blocks([s for s in lines if s and not s.lstrip().startswith("@warning_ignore")]):
        if line.startswith(("extends ", "class_name ", "@tool", "@export_group")):
            continue
        if line.startswith("@onready"):
            ready = True
            line = line[len("@onready") :].strip()
        line = re.sub(r"^@export(?:_range\(.*?\))?\s*", "", line)
        if not line:
            continue
        if match := re.fullmatch(r"signal (\w+)(?:\(.*\))?", line):
            signals.add(match[1])
        elif match := re.fullmatch(r"enum (\w+) \{([\w, ]+)\}", line):
            enums.add(match[1])
            options = {key.strip(): i for i, key in enumerate(match[2].split(",")) if key.strip()}
            variables[match[1]] = (json.dumps(options), False, "")
        elif match := re.fullmatch(r"func (\w+)\((.*?)\)(?:\s*->\s*[\w\[\]]+)?:", line):
            methods[match[1]] = (match[2], body)
        elif match := re.fullmatch(
            r"(?:var|const) (\w+)\s*(?::\s*([\w\[\]]*)\s*)?(?:=\s*(.*))?", line.removesuffix(":")
        ):
            name, kind, value = match.groups()
            if kind in ("int", "float"):
                number_fields.add(name)
            default = {
                "int": "0",
                "float": "0",
                "bool": "false",
                "String": '""',
                "Vector2i": "Vector2i.ZERO",
                "Vector3": "Vector3.ZERO",
                "PackedVector3Array": "[]",
                "Vector2": "[0,0]",
            }.get(kind, "null")
            variables[name] = (value or default, ready, body)
            ready = False
        else:
            raise ValueError("Declaração sem suporte: " + line)
    gen = Compiler(set(variables), set(methods), globals_, signals, project_methods, dynamics)
    gen.constants = constants or {}
    gen.classes = classes or {}
    gen.number_fields = number_fields
    gen.enums = enums
    result = ["function(m){"]
    deferred = []
    for name in sorted(signals):
        result.append(f'm.{name}=signal(m,"{name}");')
    errors = []
    for name, (args, body) in methods.items():
        try:
            result.append(f"m.{name}=" + gen.function(args, body) + f";m.{name}.$owner=m;")
        except (SyntaxError, ValueError) as exc:
            errors.append(f"{name}: {exc}")
    if errors:
        raise ValueError("\n".join(errors))
    for name, (value, ready, body) in variables.items():
        gen.locals = set()
        gen.backing = None
        expr = gen.expr(ast.parse(value, mode="eval").body)
        target = deferred if ready else result
        if body:
            props = {"get": f"function(){{return m.${name};}}", "set": f"function(v){{m.${name}=v;}}"}
            for signature, code in blocks(body.splitlines()):
                method = re.fullmatch(r"(get|set)(?:\((\w+)\))?:", signature)
                if not method:
                    raise ValueError("Acessor sem suporte: " + signature)
                props[method[1]] = gen.function(method[2] or "", code, name)
            result.append(f'Object.defineProperty(m,"{name}",{{get:{props["get"]},set:{props["set"]}}});')
        target.append("m." + ("$" if body and not ready else "") + name + "=" + expr + ";")
    if deferred:
        result.append("m.$ready=function(){" + "".join(deferred) + "};")
    return "\n".join(result) + "}"


def compile_all(data):
    scripts = []
    sources = data["scripts"]
    if any(
        re.search(r"\btexture_(?:pressed|disabled|hover|hover_pressed)\b", src) for src in sources.values()
    ):
        data["buttonTextures"] = True
    constants = data.pop("input_constants", {})
    errors = list(data.get("errors", []))
    project_methods = {name for src in sources.values() for name in re.findall(r"^func (\w+)\(", src, re.M)}
    classes = {m[1]: path for path, src in sources.items()
               if (m := re.search(r"(?m)^class_name (\w+)", src))}
    for path, source in sources.items():
        try:
            scripts.append(
                json.dumps(path) + ":" + compile_script(source, data["globals"], project_methods, constants,
                    data.get("box2d") or data.get("bullet"), classes)
            )
        except (SyntaxError, ValueError) as exc:
            errors.extend(f"{path}: {line}" for line in str(exc).splitlines())
    if errors:
        raise ValueError("\n".join(errors))
    del data["scripts"]
    extra = (
        Path(__file__).with_name("input2d.js").read_text()
        if "actions" in data
        else "function createInput() { return null; }"
    )
    extra += "\n" + Path(__file__).with_name("control2d.js").read_text()
    if "physics2d" in data:
        # Se nem uma referência puder mudar uma forma, a malha de colisão
        # só precisa ser sincronizada quando o corpo muda de transformação.
        # Operações indiretas, inclusive índices dinâmicos, usam o caminho geral.
        mutable = re.compile(
            r"\b(?:position|global_position|rotation|transform|disabled|one_way_collision|"
            r"collision_layer|collision_mask|set_group|set_deferred|call_deferred|"
            r"add_child|add_sibling|reparent|remove_child|move_child|queue_free)\b|\["
        )

        # Ignorar comentários, preservando nomes em strings usadas por reflexão.
        code = [TOKEN.sub(lambda m: "" if m[0].startswith("#") else m[0], src) for src in sources.values()]

        def animated_shape(node):
            if node["type"] == "AnimationPlayer":
                if node["animation_root"] != ".." or any(
                    track[0] != "." for clip in node["clips"].values() for track in clip["tracks"]
                ):
                    return True
            if node["type"] == "CollisionShape2D" and node.get("children"):
                return True
            return any(animated_shape(child) for child in node.get("children", []))

        data["physics2d"]["fixed_shapes"] = not any(mutable.search(src) for src in code) and not any(
            animated_shape(root) for root in data.get("scenes", {}).values()
        )
        physics = Path(__file__).with_name("physics2d.js").read_text()
        if data.get("box2d") or data.get("bullet"):
            # The solver owns poses unless a script, animated track, nested
            # collider or character controller also writes to them. Impulses
            # go straight to C++ and do not require polling every property.
            def descendants(n):
                yield n
                for child in n.get("children",[]):
                    yield from descendants(child)

            nodes = [n for root in data["scenes"].values() for n in descendants(root)]
            kinds = {n["type"] for n in nodes}
            if "VehicleBody3D" in kinds:
                data["vehicles"] = True
            extras = bool(kinds & {"VehicleBody3D","PhysicalBone2D","PhysicalBone3D","PhysicalBoneSimulator3D",
                                   "SpringArm3D","SoftBody3D"}) or any(n.get("separation") for n in nodes)
            src_text = "\n".join(sources.values())
            server = bool(re.search(r"\bPhysicsServer[23]D\b", src_text))
            joint_api = any(n.get("joint") or n.get("link3") or n["type"]=="PhysicalBone3D" for n in nodes) or bool(
                re.search(r"\b(?:joint_\w+|\w+_joint_\w+)\b",src_text))
            owners = bool(re.search(r"\b(?:\w*shape_owner\w*|shape_find_owner|\w*polygon|\w*build_mode|set_depth)\b",src_text))
            visuals = bool(re.search(r"\b(?:get_debug_mesh|get_canvas_item|draw)\s*\(",src_text))
            shape_api = visuals or "make_convex_from_siblings" in src_text or owners or bool(re.search(r"\b(?:test_move|body_test_motion|PhysicsTestMotion\w*|KinematicCollision[23]D|Physics(?:Point|Ray|Shape)QueryParameters[23]D|\w+Shape[23]D|shape|shape_\w+|get_shape|set_shape)\b",src_text))
            if "make_convex_from_siblings" in src_text or "one_way_collision" in src_text or owners or server or not data["physics2d"]["fixed_shapes"] or re.search(r"\b(?:shape|radius|height|size|set_(?:shape|normal|distance|radius|height|size|disabled|mid_height))\b",src_text):
                data["live_shapes"] = True
            if server or re.search(r"\b(?:set_use_custom_integrator|set_linear_damp\w*|set_angular_damp\w*|custom_integrator|(?:linear|angular)_damp(?:_mode)?)\b", src_text):
                data["live_damping"] = True
            if "wind_" in src_text or server or re.search(r"\b(?:set_gravity\w*|set_priority|set_linear_damp\w*|set_angular_damp\w*|priority|gravity(?:_\w+)?|(?:linear|angular)_damp(?:_space_override)?)\b", src_text):
                data["live_fields"] = True
            # Only the last query is observable when every ray read is in
            # _process. Unknown callers and explicit casts keep per-step updates.
            if data.get("bullet"):
                outside = "\n".join(re.sub(
                    r"(?m)^func _process\([^\n]*\n(?:[ \t].*\n|\n)*", "", src + "\n"
                ) for src in code)
                ray_api = r"\b(?:is_colliding|get_collider\w*|get_collision_\w+|get_closest_collision_\w+|collision_result)\b"
                indirect = r"\b(?:call\w*|force_\w+cast_update|Callable|await|_process)\b"
                if (not server and not re.search(ray_api, outside)
                        and not re.search(indirect, outside)
                        and not re.search(r"\b(?:await|force_\w+cast_update)\b", src_text)):
                    data["process_rays"] = True
            setters = re.compile(
                r"\b(?:set_\w+|move_\w+|mass|freeze|sleeping|can_sleep|gravity_scale|"
                r"_integrate_forces|axis_lock_\w+|center_of_mass\w*|inertia|custom_integrator|continuous_cd|lock_rotation|"
                r"linear_damp\w*|angular_damp\w*|linear_velocity|angular_velocity|constant_linear_velocity|constant_angular_velocity|add_constant_\w+|constant_force|constant_torque|"
                r"position|rotation|global_position|transform|global_transform|translate|velocity|contact_monitor|max_contacts_reported|physics_material_override|rough|absorbent|friction|bounce|"
                r"collision_layer|collision_mask|reparent|add_child|call\w*)\b|\[")

            def needs_sync(node, under_body=False):
                body = "collision_layer" in node
                torque = node.get("constant_torque", 0)
                if isinstance(torque, list):
                    torque = any(torque)
                if (body and under_body or node["type"] in (
                        "AnimationPlayer", "CharacterBody2D", "CharacterBody3D",
                        "AnimatableBody2D", "AnimatableBody3D") or node.get("sleeping")
                        or any(node.get("constant_force", [])) or torque):
                    return True
                return any(needs_sync(child, under_body or body) for child in node.get("children", []))
            data["solver_owns_poses"] = not extras and not data.get("live_fields") and not any(setters.search(src) for src in code) and not any(
                needs_sync(root) for root in data["scenes"].values())
            # Borrow read-only poses only when scripts cannot change the
            # topology, visual order, or body settings. Otherwise use the
            # ordinary per-node bridge, also used by the desktop preview.
            writes = re.compile(
                r"\b(?:queue_free|free|add_sibling|remove_child|instantiate|change_scene\w*|"
                r"visible|show|hide|color|size|modulate|monitoring|monitorable|contact_monitor|max_contacts_reported|"
                r"sleeping_state_changed|connect|disconnect|emit_signal|set|tween\w*)\b"
            )
            def static_tree(node):
                if node.get("field") or node.get("tile_boxes") or node.get("tint"):
                    return False
                if any(link[0] == "sleeping_state_changed" for link in node.get("links", [])):
                    return False
                return all(static_tree(child) for child in node.get("children", []))

            root = data["scenes"][data["main"]]
            if (data.get("bullet") and data["solver_owns_poses"] and len(data["scenes"]) == 1
                    and not any(writes.search(src) for src in code) and static_tree(root)):
                data["pose_packet"] = True
                # An unchanging canvas with simple leaves can go in the same
                # packet. General UI, pad and cameras keep normal traversal.
                def simple(node, parent=None):
                    if not node.get("visible", True):
                        return False
                    if node["type"] == "ColorRect":
                        return (parent in ("RigidBody2D", "StaticBody2D") and not node["children"]
                                and "color" in node and not node.get("thickness"))
                    if not node.get("spatial") and node["type"] not in (
                        "Node", "Node2D", "Timer", "RigidBody2D", "Area2D", "StaticBody2D",
                        "CollisionShape2D", "CollisionPolygon2D", "PinJoint2D",
                        "GrooveJoint2D", "DampedSpringJoint2D", "RayCast2D"
                    ):
                        return False
                    return all(simple(child, node["type"]) for child in node.get("children", []))

                def count_rects(node):
                    return int(node["type"] == "ColorRect") + sum(
                        count_rects(child) for child in node.get("children", []))

                data["canvas_packet"] = (not data.get("touch") and simple(root)
                                         and count_rects(root) <= 96)
            source = Path(__file__).parent / "dynamics"
            bridge = (source / "bridge.js").read_text().replace("module.exports=", "var dynamicsBridge=")
            if data.get("bullet"):
                bridge += "\n" + (source / "space.js").read_text()
            bridge += "\n" + (source / "queries.js").read_text()
            if re.search(r"\b(?:(?:get_|set_)?(?:canvas|navigation_map|scenario|environment|fallback_environment|camera_attributes))\b",src_text):
                bridge += "\n" + (source / "worlds.js").read_text()
                bridge = bridge.replace("/* WORLD RESOURCES */","worldResources(world2,world3);")
                renderer = data.get("renderer", {})
                if renderer.get("environment"):
                    data["world_settings"] = {"environment": renderer["environment"]}
            bridge += "\n" + (source / "body.js").read_text()
            if shape_api or server:
                bridge += "\n" + (source / "shape_api.js").read_text()
                if re.search(r"\bcollide(?:_with_motion)?(?:_and_get_contacts)?\b",src_text):
                    bridge += "\n" + (source / "compare.js").read_text()
                    bridge = bridge.replace("/* PAIR METHODS */",'if(s.type.slice(-2)==="2D") pairMethods(s);')
            if server:
                server_code = (source / "server.js").read_text()
                if re.search(r"\b(?:body_create|area_create|soft_body_create|space_create|\w+_shape_create|free_rid|shape_\w+|(?:body|area)_(?:\w*shape\w*|set_space|get_mode|set_mode|set_transform|get_transform|set_monitorable))\b",src_text):
                    bridge += "\n" + (source / "resources.js").read_text()
                    server_code = server_code.replace("    return api;", "    installResources(api,dim,w,space,body,field); return api;")
                if joint_api:
                    server_code = server_code.replace("return api;", "world.joints.server(api,dim,body); return api;")
                bridge += "\n" + server_code
            box = (source / "box.js").read_text().replace(
                "/* SPACE */null", "space3D(w,proto,emit,Contact,monitor)" if data.get("bullet") else "null")
            if joint_api:
                bridge += "\n" + (source / "joints.js").read_text()
                box = box.replace("/* EXT INIT */", "world.joints=installJoints(world,proto,w,space,transform); /* EXT INIT */")
                box = box.replace("/* EXT ADD */","if(world.joints.add(n)) return; /* EXT ADD */")
                box = box.replace("/* EXT REMOVE */","world.joints.remove(n); /* EXT REMOVE */")
                box = box.replace("/* FLUSH JOINTS */","world.joints.flush();")
            if shape_api or server:
                box = box.replace("/* EXT INIT */","world.resolveQueryShape=resolveQueryShape; world.pieces=shapePieces; installConvex(proto); /* EXT INIT */")
                box = box.replace("/* EXT ADD */","if(n.shape && n.shape.type) shapeResource(n.shape); /* EXT ADD */")
            if owners:
                bridge += "\n" + (source / "owners.js").read_text()
                box = box.replace("/* EXT INIT */","installOwners(proto,w); /* EXT INIT */")
            if visuals:
                bridge += "\n" + (source / "visuals.js").read_text()
                bridge = bridge.replace("/* SHAPE VISUALS */","shapeVisuals(s);")
                box = box.replace("/* EXT INIT */","installCanvas(proto); /* EXT INIT */")
            if "make_convex_from_siblings" in src_text or "resource_changed" in src_text or owners or extras or re.search(r"\b(?:get_\w+|is_\w+|set_\w+|shape_\w+|PhysicsMaterial|physics_material_override)\b",src_text):
                bridge += "\n" + (source / "properties.js").read_text()
                box = box.replace("/* EXT INIT */","installProperties(proto,w,space,transform); /* EXT INIT */")
                box = box.replace("/* EXT ADD */","if(n.physics_material_override) physicsMaterial(n.physics_material_override); /* EXT ADD */")
            if "SoftBody3D" in kinds or (data.get("bullet") and "soft_body_" in src_text):
                data["deform"]=True
                bridge += "\n" + (source / "fabric.js").read_text()
                box = box.replace("/* EXT INIT */","var fabric=installFabric(proto,w,space,fields); world.bindSoft=fabric.bindServer; /* EXT INIT */")
                for key in ("add","remove"):
                    box = box.replace(f"/* EXT {key.upper()} */",f"if(n.soft) {{fabric.{key}(n);return;}} /* EXT {key.upper()} */")
                box = box.replace("/* EXT AFTER */","fabric.step(); /* EXT AFTER */")
                box = box.replace("render:space && space.render","render:function(set){space.render(set);fabric.render(set);}")
            if extras:
                bridge += "\n" + (source / "extensions.js").read_text()
                box = box.replace("/* EXT INIT */","var components=installExtensions(proto,w,space,transform,Contact);")
                for key in ("add","remove","before","after"):
                    args = "n" if key in ("add","remove") else ""
                    box = box.replace(f"/* EXT {key.upper()} */",f"components.{key}({args});")
            if re.search(r"\b(?:test_move|body_test_motion|PhysicsTestMotion\w*|KinematicCollision[23]D)\b",src_text):
                bridge += "\n" + (source / "motion.js").read_text()
                box = box.replace("/* MOTION */", "installMotion(proto,w,space);")
            if server or "_integrate_forces" in src_text:
                box = box.replace("/* SYNC STATES */", "rigidState.sync();")
            if server:
                box = box.replace("/* SERVERS */", "var servers={}; world.directState=rigidState.direct; world.server=function(dim){"
                                  "return servers[dim]||(servers[dim]=physicsServer(dim,w,proto));};")
            physics = bridge + "\n" + box + "\n" + physics
            physics = physics.replace("if (data.$native) return nativeWorld(proto,Contact);",
                "return boxWorld(proto,register,unregister,transform,emit,Contact);")
        elif data.get("native2d"):
            dynamic = re.compile(
                r"\b(?:floor_\w+|platform_\w+|max_slides|safe_margin|motion_mode|"
                r"up_direction|monitorable|change_scene_to_file|instantiate)\b"
            )
            if any(dynamic.search(src) for src in code):
                raise ValueError("Parâmetros de física dinâmicos ou troca de cena requerem o backend JS.")
            physics += "\n" + Path(__file__).with_name("native2d.js").read_text()
        else:
            physics = physics.replace("    if (data.$native) return nativeWorld(proto,Contact);", "")
        extra += "\n" + physics
    else:
        data["retained"] = True
        extra += "\nfunction createPhysics() { return null; }"
    return "var scripts={\n" + ",\n".join(scripts) + "\n};\n" + extra
