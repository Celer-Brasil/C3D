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
    line = re.sub(r"\bfunc\(([\w\s,]*)\):\s*(return )?", lambda m: "lambda " +
                  ", ".join(a.strip() for a in m[1].split(",") if a.strip()) + ": ", line)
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
    "get_minimum_size set_custom_minimum_size get_custom_minimum_size queue_sort set_columns get_columns "
    "set_process set_physics_process is_processing is_physics_processing find_child "
    "set_meta get_meta has_meta remove_meta create_tween "
    "set_stretch_mode set_expand_mode set_flip_h set_flip_v set_fill_mode "
    "set_tint_under set_tint_progress set_tint_over "
    "set_h_axis_stretch_mode set_v_axis_stretch_mode set_patch_margin get_patch_margin "
    "set_texture get_texture set_region_rect get_region_rect set_draw_center is_draw_center_enabled "
    "get_h_axis_stretch_mode get_v_axis_stretch_mode set_as_ratio get_stretch_mode get_expand_mode "
    "get_flip_h get_flip_v get_fill_mode "
    "set_limit_left set_limit_top set_limit_right set_limit_bottom "
    "get_limit_left get_limit_top get_limit_right get_limit_bottom "
    "set_offset get_offset set_anchor_mode get_anchor_mode".split()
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
    "stretch_mode expand_mode flip_h flip_v fill_mode texture_under texture_progress texture_over "
    "tint_under tint_progress tint_over nine_patch_stretch "
    "limit_left limit_top limit_right limit_bottom limit_enabled anchor_mode "
    "size_flags_horizontal size_flags_vertical toggle_mode "
    "position visible text theme_type_variation disabled button_pressed wait_time time_left paused name "
    "one_shot autostart pressed toggled gui_input value_changed animation_finished timeout "
    "child_entered_tree child_exiting_tree child_order_changed tree_entered tree_exited tree_exiting ready velocity global_position rotation floor_snap_length "
    "collision_layer collision_mask monitoring monitorable body_entered body_exited sleeping_state_changed area_entered area_exited "
    "canvas navigation_map scenario environment fallback_environment camera_attributes "
    "sync_to_physics audio_bus_override reverb_bus_enabled reverb_bus_amount reverb_bus_uniformity mesh one_way_collision debug_fill floor_constant_speed floor_block_on_wall slide_on_ceiling up_direction platform_on_leave platform_floor_layers floor_max_angle floor_stop_on_slope max_slides safe_margin motion_mode".split()
)
# Enum do Godot 4 acessado como Classe.CONSTANTE em scripts 2D.
CLASS_CONSTANTS = {
    "TextureRect": dict(STRETCH_SCALE=0, STRETCH_TILE=1, STRETCH_KEEP=2, STRETCH_KEEP_CENTERED=3,
                        STRETCH_KEEP_ASPECT=4, STRETCH_KEEP_ASPECT_CENTERED=5, STRETCH_KEEP_ASPECT_COVERED=6,
                        EXPAND_KEEP_SIZE=0, EXPAND_IGNORE_SIZE=1, EXPAND_FIT_WIDTH=2,
                        EXPAND_FIT_WIDTH_PROPORTIONAL=3, EXPAND_FIT_HEIGHT=4, EXPAND_FIT_HEIGHT_PROPORTIONAL=5),
    "TextureButton": dict(STRETCH_SCALE=0, STRETCH_TILE=1, STRETCH_KEEP=2, STRETCH_KEEP_CENTERED=3,
                          STRETCH_KEEP_ASPECT=4, STRETCH_KEEP_ASPECT_CENTERED=5, STRETCH_KEEP_ASPECT_COVERED=6),
    "NinePatchRect": dict(AXIS_STRETCH_MODE_STRETCH=0, AXIS_STRETCH_MODE_TILE=1, AXIS_STRETCH_MODE_TILE_FIT=2),
    "TextureProgressBar": dict(FILL_LEFT_TO_RIGHT=0, FILL_RIGHT_TO_LEFT=1, FILL_TOP_TO_BOTTOM=2,
                               FILL_BOTTOM_TO_TOP=3, FILL_CLOCKWISE=4, FILL_COUNTER_CLOCKWISE=5,
                               FILL_BILINEAR_LEFT_AND_RIGHT=6, FILL_BILINEAR_TOP_AND_BOTTOM=7,
                               FILL_CLOCKWISE_AND_COUNTER_CLOCKWISE=8),
    "Control": dict(PRESET_TOP_LEFT=0, PRESET_TOP_RIGHT=1, PRESET_BOTTOM_LEFT=2, PRESET_BOTTOM_RIGHT=3,
                    PRESET_CENTER_LEFT=4, PRESET_CENTER_TOP=5, PRESET_CENTER_RIGHT=6, PRESET_CENTER_BOTTOM=7,
                    PRESET_CENTER=8, PRESET_LEFT_WIDE=9, PRESET_TOP_WIDE=10, PRESET_RIGHT_WIDE=11,
                    PRESET_BOTTOM_WIDE=12, PRESET_VCENTER_WIDE=13, PRESET_HCENTER_WIDE=14, PRESET_FULL_RECT=15,
                    LAYOUT_MODE_POSITION=0, LAYOUT_MODE_ANCHORS=1, LAYOUT_MODE_CONTAINER=2, LAYOUT_MODE_UNCONTROLLED=3,
                    SIZE_SHRINK_BEGIN=0, SIZE_FILL=1, SIZE_EXPAND=2, SIZE_EXPAND_FILL=3, SIZE_SHRINK_CENTER=4,
                    SIZE_SHRINK_END=8, FILL=1, EXPAND=2, EXPAND_FILL=3, SHRINK_CENTER=4, SHRINK_END=8,
                    GROW_DIRECTION_BEGIN=0, GROW_DIRECTION_END=1, GROW_DIRECTION_BOTH=2,
                    ANCHOR_LEFT=0, ANCHOR_TOP=1, ANCHOR_RIGHT=2, ANCHOR_BOTTOM=3,
                    SIDE_LEFT=0, SIDE_TOP=1, SIDE_RIGHT=2, SIDE_BOTTOM=3,
                    MOUSE_FILTER_STOP=0, MOUSE_FILTER_PASS=1, MOUSE_FILTER_IGNORE=2,
                    FOCUS_NONE=0, FOCUS_CLICK=1, FOCUS_ALL=2),
    "HorizontalAlignment": dict(HORIZONTAL_ALIGNMENT_LEFT=0, HORIZONTAL_ALIGNMENT_CENTER=1,
                                HORIZONTAL_ALIGNMENT_RIGHT=2, HORIZONTAL_ALIGNMENT_FILL=3),
    "VerticalAlignment": dict(VERTICAL_ALIGNMENT_TOP=0, VERTICAL_ALIGNMENT_CENTER=1,
                              VERTICAL_ALIGNMENT_BOTTOM=2, VERTICAL_ALIGNMENT_FILL=3),
    "Label": dict(AUTOWRAP_OFF=0, AUTOWRAP_ARBITRARY=1, AUTOWRAP_WORD=2, AUTOWRAP_WORD_SMART=3,
                  OVERRUN_NO_TRIMMING=0, OVERRUN_TRIM_CHAR=1, OVERRUN_TRIM_WORD=2, OVERRUN_ELLIPSIS=3,
                  OVERRUN_TRIM_ELLIPSIS=4, OVERRUN_WORD_ELLIPSIS=5),
    "Node": dict(PROCESS_MODE_INHERIT=0, PROCESS_MODE_PAUSABLE=1, PROCESS_MODE_WHEN_PAUSED=2,
                 PROCESS_MODE_ALWAYS=3, PROCESS_MODE_DISABLED=4),
    "Timer": dict(TIMER_PROCESS_PHYSICS=0, TIMER_PROCESS_IDLE=1),
    "Tween": dict(TRANS_LINEAR=0, TRANS_SINE=1, TRANS_QUINT=2, TRANS_QUART=3, TRANS_QUAD=4, TRANS_CUBIC=5,
                  TRANS_CIRC=6, TRANS_EXPO=7, TRANS_ELASTIC=8, TRANS_BACK=9, TRANS_BOUNCE=10,
                  EASE_IN=0, EASE_OUT=1, EASE_IN_OUT=2, EASE_OUT_IN=3,
                  TWEEN_PROCESS_PHYSICS=0, TWEEN_PROCESS_IDLE=1,
                  TWEEN_PAUSE_BOUND=0, TWEEN_PAUSE_STOP=1, TWEEN_PAUSE_PROCESS=2),
    "AnimationMixer": dict(ANIMATION_METHOD_CALL_MODE_IMMEDIATE=0, ANIMATION_METHOD_CALL_MODE_DEFERRED=1),
    "AnimationPlayer": dict(ANIMATION_METHOD_CALL_MODE_IMMEDIATE=0, ANIMATION_METHOD_CALL_MODE_DEFERRED=1),
    "Animation": dict(ANIMATION_MODE_CONTINUOUS=0, ANIMATION_MODE_DISCRETE=1, ANIMATION_MODE_CAPTURE=2,
                      INTERPOLATION_NEAREST=0, INTERPOLATION_LINEAR=1, INTERPOLATION_CUBIC=2,
                      INTERPOLATION_LINEAR_ANGLE=3, INTERPOLATION_CUBIC_ANGLE=4,
                      UPDATE_CONTINUOUS=0, UPDATE_DISCRETE=1, UPDATE_CAPTURE=2,
                      LOOP_NONE=0, LOOP_LINEAR=1, LOOP_PINGPONG=2),
    "Camera2D": dict(ANCHOR_MODE_FIXED_TOP_LEFT=0, ANCHOR_MODE_DRAG_CENTER=1,
                     CAMERA2D_PROCESS_PHYSICS=0, CAMERA2D_PROCESS_IDLE=1),
    "CharacterBody2D": dict(MOTION_MODE_GROUNDED=0, MOTION_MODE_FLOATING=1,
                            PLATFORM_ON_STOP=0, PLATFORM_ON_UP=1, PLATFORM_ON_DOWN=2),
    "CollisionObject2D": dict(DISABLE_MODE_REMOVE=0, DISABLE_MODE_MAKE_STATIC=1, DISABLE_MODE_KEEP_ACTIVE=2),
    "TouchScreenButton": dict(VISIBILITY_ALWAYS=0, VISIBILITY_TOUCHSCREEN_ONLY=1),
    "BoxContainer": dict(ALIGNMENT_BEGIN=0, ALIGNMENT_CENTER=1, ALIGNMENT_END=2),
}
# Constantes globais do Godot 4 (enums sem prefixo de classe). As de teclado,
# mouse e controles vêm do projeto, avaliadas pelo Godot na extração.
GLOBAL_CONSTANTS = {
    **{"SIDE_" + k: i for i, k in enumerate("LEFT TOP RIGHT BOTTOM".split())},
    **{"CORNER_" + k: i for i, k in enumerate("TOP_LEFT TOP_RIGHT BOTTOM_RIGHT BOTTOM_LEFT".split())},
    **{"HORIZONTAL_ALIGNMENT_" + k: i for i, k in enumerate("LEFT CENTER RIGHT FILL".split())},
    **{"VERTICAL_ALIGNMENT_" + k: i for i, k in enumerate("TOP CENTER BOTTOM FILL".split())},
    **{"TYPE_" + k: i for i, k in enumerate(
        "NIL BOOL INT FLOAT STRING VECTOR2 VECTOR2I RECT2I VECTOR3 VECTOR3I TRANSFORM2D VECTOR4 VECTOR4I PLANE QUATERNION "
        "AABB BASIS TRANSFORM3D PROJECTION COLOR STRING_NAME NODE_PATH RID OBJECT CALLABLE SIGNAL DICTIONARY ARRAY PACKED_BYTE_ARRAY "
        "PACKED_INT32_ARRAY PACKED_INT64_ARRAY PACKED_FLOAT32_ARRAY PACKED_FLOAT64_ARRAY PACKED_STRING_ARRAY PACKED_VECTOR2_ARRAY "
        "PACKED_VECTOR3_ARRAY PACKED_COLOR_ARRAY".split())},
}
# Classes que o script pode criar com Classe.new() no perfil 2D ES5.
FRESH_CONTROLS = {"Control", "Label", "Button", "TextureButton", "TextureRect", "ColorRect", "Panel", "PanelContainer",
                  "ProgressBar", "TextureProgressBar", "HSlider", "NinePatchRect", "GridContainer", "HBoxContainer",
                  "VBoxContainer", "CenterContainer", "MarginContainer"}
FRESH_RANGES = {"ProgressBar", "TextureProgressBar", "HSlider"}
FRESH_TYPES = FRESH_CONTROLS | {"Sprite2D", "AudioStreamPlayer", "Camera2D", "AnimationPlayer"}
COLORS = {
    "WHITE": [1, 1, 1, 1], "BLACK": [0, 0, 0, 1], "TRANSPARENT": [1, 1, 1, 0], "RED": [1, 0, 0, 1],
    "GREEN": [0, 1, 0, 1], "BLUE": [0, 0, 1, 1], "YELLOW": [1, 1, 0, 1], "CYAN": [0, 1, 1, 1],
    "MAGENTA": [1, 0, 1, 1], "GRAY": [0.5, 0.5, 0.5, 1], "DARK_GRAY": [0.25, 0.25, 0.25, 1],
    "LIGHT_GRAY": [0.75, 0.75, 0.75, 1], "ORANGE": [1, 0.5, 0, 1], "ORANGE_RED": [1, 0.25, 0, 1],
    "PURPLE": [0.63, 0.13, 0.94, 1], "PINK": [1, 0.44, 0.85, 1], "GOLD": [1, 0.84, 0, 1],
    "BROWN": [0.4, 0.22, 0.09, 1], "INDIGO": [0.29, 0, 0.51, 1], "FIREBRICK": [0.7, 0.13, 0.13, 1],
    "DARKGREEN": [0, 0.39, 0, 1], "OLIVE": [0.5, 0.5, 0, 1], "NAVY_BLUE": [0, 0, 0.5, 1],
    "SKY_BLUE": [0.33, 0.71, 0.92, 1], "CORNFLOWER_BLUE": [0.39, 0.58, 0.93, 1], "TURQUOISE": [0.25, 0.88, 0.82, 1],
    "VIOLET": [0.54, 0.17, 0.89, 1], "WHEAT": [0.96, 0.9, 0.66, 1], "LIME_GREEN": [0.2, 0.8, 0.2, 1],
    "YELLOW_GREEN": [0.6, 0.8, 0.2, 1], "TOMATO": [1, 0.39, 0.28, 1], "SALMON": [0.98, 0.5, 0.45, 1],
    "DARKSLATEGRAY": [0.18, 0.31, 0.31, 1], "REBECCA_PURPLE": [0.4, 0.2, 0.6, 1], "HOT_PINK": [1, 0.41, 0.71, 1],
}
TWEEN_METHODS = set(
    "tween_property tween_interval tween_callback tween_method set_trans set_ease set_parallel parallel chain "
    "set_loops set_delay set_speed_scale set_process_mode set_pause_mode bind_node kill pause is_running "
    "is_valid get_total_elapsed_time get_loops_left custom_step".split()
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
) | TWEEN_METHODS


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
        self.int_fields, self.float_fields = set(), set()
        self.ints, self.floats = set(), set()
        self.classes = {}
        self.lambdas = []

    def lambda_function(self, index):
        """Lambda de corpo: as mesmas instrucoes de um metodo. Como no GDScript,
        as variaveis locais da funcao que a criou entram por valor, a cada chamada."""
        args, raw = self.lambdas[index]
        saved = self.locals, self.numbers, self.backing, self.ints, self.floats
        body = "\n".join(normalize(line) for line in logical_lines(hoist_lambdas(raw, self.lambdas)))
        names = {a.partition(":")[0].strip() for a in args.split(",") if a.strip()}
        used = {n.id for n in ast.walk(rules._parse(body)) if isinstance(n, ast.Name)}
        declared = set(re.findall(r"^\s*var (\w+)\b", body, re.M))
        captured = sorted(used & self.locals - names - declared)
        params = [a.partition(":")[0].strip() for a in args.split(",") if a.strip()]
        types = {c: k for c in captured if (k := self.kind(ast.Name(id=c, ctx=ast.Load())))}
        code = self.function(",".join([a for a in args.split(",") if a.strip()] + captured), body, types=types)
        self.locals, self.numbers, self.backing, self.ints, self.floats = saved
        if not captured:
            return code
        # Sem captura reiniciada, a alteracao de uma chamada passaria a seguinte.
        header = "function(" + ",".join("_" + n for n in params + captured) + "){"
        assert code.startswith(header), code[:len(header)]
        inner = "function(" + ",".join("_" + n for n in params) + "){" + "".join(
            f"var _{c}=__c3d_{k};" for k, c in enumerate(captured)) + code[len(header):]
        return ("(function(" + ",".join(f"__c3d_{k}" for k in range(len(captured))) + "){return " + inner
                + ";})(" + ",".join("_" + c for c in captured) + ")")

    def binary(self, op, a, b):
        if isinstance(op, ast.Mod) and a.startswith('"'):
            return f"formatText({a},{b})"
        if isinstance(op, (ast.Sub, ast.Mult)):
            return ("sub" if isinstance(op, ast.Sub) else "mul") + f"({a},{b})"
        if isinstance(op, ast.Div):
            return f"({a}/{b})"
        return super().binary(op, a, b)

    @staticmethod
    def is_range(node):
        return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "range"

    def kind(self, node):
        """int, float ou None para o que o GDScript decide estaticamente."""
        if isinstance(node, ast.Constant):
            return "int" if type(node.value) is int else "float" if type(node.value) is float else None
        if isinstance(node, ast.Name):
            if node.id in self.locals:
                if node.id in self.ints:
                    return "int"
                return "float" if node.id in self.floats else None
            if node.id in self.int_fields:
                return "int"
            return "float" if node.id in self.float_fields else None
        if isinstance(node, ast.Attribute):
            return "float" if node.attr in ("x", "y", "z") else None
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            return self.kind(node.operand)
        if isinstance(node, ast.BinOp):
            left, right = self.kind(node.left), self.kind(node.right)
            if left == right:
                return left
            # Em +, -, * e /, um float leva o resultado ao float, mesmo com um lado sem tipo.
            arithmetic = isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div))
            return "float" if "float" in (left, right) and arithmetic else None
        if isinstance(node, ast.Call) and not node.keywords:
            f = node.func
            name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None
            if name in INT_CALLS:
                return "int"
            if name in FLOAT_CALLS:
                return "float"
            if name in SAME_CALLS:
                kinds = {self.kind(arg) for arg in node.args}
                return "int" if kinds == {"int"} else None
        return None

    def divide(self, node, left, right):
        """`/` e `%` como no Godot 4: int por int da divisao inteira (truncada em
        direcao ao zero); com um float, divisao real; `%` so existe entre inteiros.
        Sem tipo estatico, decide pelo valor em tempo de execucao."""
        # Vale também para /= e %=, onde os operandos são target e value.
        first, second = (node.left, node.right) if isinstance(node, ast.BinOp) else (node.target, node.value)
        a, b = self.kind(first), self.kind(second)
        if isinstance(node.op, ast.Mod):
            if a == b == "int":
                return f"({left}%{right})"
            if "float" in (a, b):
                raise ValueError("Operador % so entre inteiros, como no Godot: " + ast.unparse(node))
            return f"gdMod({left},{right})"
        if a == b == "int":
            return f"gdInt({left}/{right})"
        if "float" in (a, b):
            return f"({left}/{right})"
        return f"gdDiv({left},{right})"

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
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Div, ast.Mod)):
            left = e(node.left)
            if isinstance(node.op, ast.Mod) and left.startswith('"'):
                return f"formatText({left},{e(node.right)})"
            return self.divide(node, left, e(node.right))
        if isinstance(node, ast.Name) and re.fullmatch(re.escape(LAMBDA) + r"\d+__", node.id):
            return self.lambda_function(int(node.id[len(LAMBDA):-2]))
        # Callable guardado em variavel, membro ou lambda: cb.call(a) chama a
        # funcao. Com um texto literal e sem Callable conhecida, e o Object.call
        # dinamico, que segue sem suporte.
        if (isinstance(node, ast.Call) and not node.keywords and isinstance(node.func, ast.Attribute)
                and node.func.attr == "call" and not (
                    node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)
                    and not (isinstance(node.func.value, ast.Name)
                             and (node.func.value.id in self.locals or node.func.value.id in self.fields)))):
            return "(" + e(node.func.value) + ")(" + ",".join(map(e, node.args)) + ")"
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
            if node.id in GLOBAL_CONSTANTS:
                return str(GLOBAL_CONSTANTS[node.id])
            if node.id in ("MOUSE_BUTTON_LEFT", "MOUSE_BUTTON_RIGHT"):
                return "1" if node.id.endswith("LEFT") else "2"
            if node.id in self.calls:
                # Nome de metodo como valor vira Callable amarrado a self, como no Godot.
                return f"gdMethod(m,{json.dumps(node.id)})"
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
            if node.attr in CLASS_CONSTANTS.get(node.value.id, {}) and node.value.id not in self.locals:
                return str(CLASS_CONSTANTS[node.value.id][node.attr])
            if node.value.id == "Color" and node.attr in COLORS:
                return json.dumps(COLORS[node.attr])
            if node.value.id == "Vector2" and node.attr == "INF":
                return "[Infinity,Infinity]"
            # self.metodo e um Callable amarrado ao objeto, como no Godot.
            if node.value.id == "self" and not node.attr.startswith("$"):
                return f"gdMethod(m,{json.dumps(node.attr)})" if node.attr in self.calls else "m." + node.attr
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
        # obj.metodo como valor (Callable) amarra o objeto, como no Godot.
        if isinstance(node, ast.Attribute) and node.attr in self.calls and node.attr not in self.fields:
            return f"gdMethod({e(node.value)},{json.dumps(node.attr)})"
        if isinstance(node, ast.Lambda) and not node.args.defaults and not node.args.kwonlyargs:
            names = [arg.arg for arg in node.args.args]
            saved, numbers = self.locals, self.numbers
            self.locals = saved | set(names)
            self.numbers = numbers - set(names)
            result = "function(" + ",".join("_" + arg for arg in names) + "){return " + e(node.body) + ";}"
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
                if f.id in ("print", "print_rich", "print_debug", "push_warning", "push_error"):
                    # Como no Godot, todos os argumentos entram, separados por espaco.
                    return f"diagnostic(gdText([{args}]))"
                if f.id == "lerp" and len(node.args) == 3:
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
                # O painel e a unica plataforma alvo: nenhum recurso do Godot 4 se aplica.
                if isinstance(f.value, ast.Name) and f.value.id == "OS" and name == "has_feature" and len(node.args) == 1:
                    return "(" + args + '==="celeros" || ' + args + '==="s31")'
                if isinstance(f.value, ast.Name) and not args:
                    if f.value.id == "Engine" and name == "get_license_text":
                        return "data.engine_license"
                    if f.value.id == "Engine" and name == "get_physics_steps_per_second":
                        return "(1/physicsDelta)"
                    if f.value.id == "Engine" and name in ("get_time_scale", "is_editor_hint"):
                        return "1" if name == "get_time_scale" else "false"
                    if f.value.id == "Time" and name in ("get_ticks_msec", "get_ticks_usec"):
                        return "elapsed" + ("*1000" if name.endswith("usec") else "")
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
                # Nós de interface e de cena criados por script, com os padrões do Godot.
                if name == "new" and isinstance(f.value, ast.Name) and not args and f.value.id in FRESH_TYPES:
                    fresh = '{"name":"' + f.value.id + '","type":"' + f.value.id + '","position":[0,0],"rotation":0,"visible":true'
                    if f.value.id in FRESH_RANGES:
                        fresh += ',"value":0,"min_value":0,"max_value":100,"step":0.01'
                    if f.value.id in FRESH_CONTROLS:
                        fresh += ',"size":[0,0]'
                    return "make(" + fresh + "})"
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
                    return f"gdEmpty({e(f.value)})"
                if name in {"push_back", "filter", "slice", "any", "all", "map", "reduce"}:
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
                    "values",
                    *rules.STRINGS,
                    "substr",
                    "rfind",
                    "to_int",
                    "to_float",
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
        # for k in 5 e for i in range(n): a variavel do laco e inteira.
        if isinstance(node, ast.For) and isinstance(node.target, ast.Name) and (
                self.kind(node.iter) == "int" or self.is_range(node.iter)):
            self.ints.add(node.target.id)
        if isinstance(node, ast.For) and isinstance(node.target, ast.Name):
            it = node.iter
            if not self.is_range(it):
                self.loops += 1
                i = str(self.loops)
                return (
                    f"for(var a{i}=gdIter({self.expr(it)}),i{i}=0;i{i}<lengthOf(a{i});i{i}++){{"
                    f"{self.expr(node.target)}=typeof a{i}==='number'?i{i}:a{i}[i{i}];"
                    + self.block(node.body)
                    + "}"
                )
        if isinstance(node, ast.AugAssign) and isinstance(node.op, (ast.Div, ast.Mod)):
            target = self.expr(node.target)
            result = target + "=" + self.divide(node, target, self.expr(node.value)) + ";"
        else:
            result = super().statement(node)
        # Escrita indireta pode alterar position.x, size.y ou outro vetor
        # compartilhado com um controle, sem passar pelo setter do nó. Quando o alvo
        # é um eixo da posição de um nó, o runtime repinta só a região dele.
        if isinstance(node, (ast.Assign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            moved = [base for base in map(position_axis, targets) if base]
            if moved and len(moved) == len(targets):
                return result + "".join(f"invalidateMove({self.expr(base)});" for base in moved)
            if any(
                isinstance(t, ast.Subscript) or isinstance(t, ast.Attribute) and t.attr in ("x", "y", "z")
                for t in targets
            ):
                result = "invalidateLayout();" + result
        return result

    def function(self, params, body, backing=None, types=None):
        # Python interpreta identificadores em case como captura. O Godot
        # interpreta constantes nomeadas como valores.
        def branch(match):
            # A exclusao esta ancorada no inicio da linha: depois do grupo de
            # indentacao, o retrocesso deixaria passar um `if` dentro do ramo.
            patterns = [p.strip() for p in match[2].split(",")]
            return match[1] + "case " + " | ".join(("Gd." + p if p.isidentifier() and p != "_" else p) for p in patterns) + ":"

        body = re.sub(r"^(?![ \t]*(?:if|elif|else|for|while|match|class|func|var|const|return|pass|break|continue|print)\b)"
                      r"([ \t]+)([^:\n]+):$", branch, body, flags=re.M)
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
        self.ints, self.floats = set(), set()
        for name, kind in re.findall(r"^\s*var (\w+)\s*:\s*(int|float)\s*=", body, re.M):
            (self.ints if kind == "int" else self.floats).add(name)
        for name, kind in re.findall(r"(?:^|,)\s*(\w+)\s*:\s*(int|float)\s*(?=,|=|$)", params):
            (self.ints if kind == "int" else self.floats).add(name)
        # var n := 5 infere int; var x := 0.5 infere float.
        for name, value in re.findall(r"^\s*var (\w+)\s*:=\s*(-?\d+(?:\.\d+)?)\s*$", body, re.M):
            (self.ints if "." not in value else self.floats).add(name)
        for name, kind in (types or {}).items():
            (self.ints if kind == "int" else self.floats).add(name)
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


# Lambda com corpo de instrucoes: o parser so aceita expressao, entao a passada
# abaixo tira cada uma do texto e deixa esse marcador no lugar.
LAMBDA = "__c3d_lambda_"
LAMBDA_HEAD = re.compile(r"func\s*\(")


# O que cada chamada devolve, para `/` e `%` seguirem o Godot: entre inteiros a
# divisao e inteira e o modulo so existe entre inteiros.
INT_CALLS = set(("int floori ceili roundi randi randi_range absi mini maxi wrapi posmod len size count find rfind to_int "
                 "get_index get_child_count get_child_count hash alphanumeric_char_at").split())
FLOAT_CALLS = set(("float sin cos tan atan atan2 sqrt pow floorf ceilf roundf absf fmod fposmod log exp lerp lerpf remap "
                   "randf randf_range minf maxf clampf to_float deg_to_rad rad_to_deg smoothstep ease snappedf "
                   "get_process_delta_time get_physics_process_delta_time distance_to angle").split())
# Devolvem o tipo do argumento: inteiras quando todos os argumentos sao inteiros.
SAME_CALLS = {"min", "max", "clamp", "abs", "snapped"}


def _scan(line, j, depth, stop=None):
    """Percorrer line[j:] contando parenteses fora de textos e comentarios.
    Devolve o indice do primeiro caractere que nao e do trecho e a profundidade
    contando o que vem antes dele. stop(indice, profundidade) marca esse ponto."""
    quote = None
    while j < len(line):
        c = line[j]
        if quote:
            if c == "\\":
                j += 2
                continue
            if c == quote:
                quote = None
        elif c in "\"'":
            quote = c
        elif c == "#":
            break
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            if stop and stop(j, depth - 1):
                break
            depth -= 1
        elif stop and stop(j, depth):
            break
        j += 1
    return j, depth


def hoist_lambdas(source, found):
    """Tirar do texto as lambdas com corpo de instrucoes e guarda-las em found
    como (argumentos, corpo). O corpo fica numa linha, depois dos dois-pontos, ou
    nas linhas seguintes, mais indentado; dentro de uma expressao, ele termina
    onde a profundidade de parenteses cai abaixo da que havia antes do func."""
    lines, out, depth, i = source.splitlines(), [], 0, 0
    while i < len(lines):
        line, j, text = lines[i], 0, ""
        while j < len(line):
            start = j
            end, depth = _scan(line, j, depth, lambda k, d: k > start and LAMBDA_HEAD.match(line, k))
            text += line[start:end]
            j = end
            if j >= len(line):
                break
            if line[j] == "#":
                text += line[j:]
                break
            head = LAMBDA_HEAD.match(line, j)
            if j and (line[j - 1].isalnum() or line[j - 1] == "_"):
                text += line[j]
                j += 1
                continue
            # A lista de argumentos fecha na mesma linha, seguida de dois-pontos.
            args = head.end() - 1
            close, _ = _scan(line, args, depth, lambda k, d: line[k] == ")" and d == depth)
            colon = close + 1
            while colon < len(line) and line[colon] == " ":
                colon += 1
            if not (close < len(line) and colon < len(line) and line[colon] == ":"):
                # Argumentos em varias linhas: fica como estava e o parser reclama.
                text += line[j:head.end()]
                j, depth = head.end(), depth + 1
                continue
            after = line[colon + 1:]
            if re.match(r"return(\s|$)", after.lstrip()):
                # Corpo de expressao: o normalize transforma em lambda do parser.
                text += line[j:colon + 1]
                j = colon + 1
                continue
            base, rest = depth, after if "#" in after else ""
            if after.split("#", 1)[0].strip():
                first = colon + 1
                end, depth = _scan(line, first, depth, lambda k, d: d < base or (line[k] == "," and d == base and base > 0))
                raw, rest = line[first:end].strip(), line[end:]
            else:
                indent = len(line) - len(line.lstrip())
                body = []
                while i + 1 < len(lines):
                    nxt = lines[i + 1]
                    if nxt.strip() and len(nxt) - len(nxt.lstrip()) <= indent:
                        break
                    i += 1
                    cut, depth = _scan(nxt, 0, depth,
                                       (lambda k, d: d < base or (nxt[k] == "," and d == base)) if base else None)
                    body.append(nxt[:cut])
                    if cut < len(nxt):
                        rest = nxt[cut:] + rest
                        break
                raw = "\n".join(body)
            found.append((line[args + 1:close], raw))
            text += f"{LAMBDA}{len(found) - 1}__"
            line, j = text + rest, len(text)
        out.append(line)
        i += 1
    return "\n".join(out)


def position_axis(target):
    """`no.position.x` ou `no.position[1]`: a expressão do nó cuja posição muda, ou None.
    Sem o `self.`, `position.x` é a posição do próprio nó do script."""
    if not isinstance(target, (ast.Attribute, ast.Subscript)):
        return None
    inner = target.value
    if isinstance(inner, ast.Attribute) and inner.attr == "position":
        base = inner.value
    elif isinstance(inner, ast.Name) and inner.id == "position":
        base = ast.Name(id="self", ctx=ast.Load())
    else:
        return None
    if isinstance(target, ast.Attribute) and target.attr in ("x", "y"):
        return base
    if isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant) and target.slice.value in (0, 1):
        return base
    return None


def continue_lines(lines):
    """Uma declaracao que abre (, [ ou { continua nas linhas seguintes: so assim
    um array ou dicionario literal em varias linhas e uma declaracao so."""
    out, depth, i = [], 0, 0
    while i < len(lines):
        line = lines[i]
        _, depth = _scan(line, 0, depth)
        while depth > 0 and i + 1 < len(lines):
            i += 1
            line += " " + lines[i].strip()
            _, depth = _scan(lines[i], 0, depth)
        out.append(line)
        i += 1
    return out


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
    lambdas = []
    # Primeiro as linhas de uma declaracao se juntam, depois cada declaracao e
    # normalizada inteira: a chave de um dicionario pode estar na linha seguinte.
    lines = [normalize(line) for line in continue_lines(logical_lines(hoist_lambdas(source, lambdas)))]
    variables, methods, signals = {}, {}, set()
    number_fields, enums, int_fields, float_fields = set(), set(), set(), set()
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
                (int_fields if kind == "int" else float_fields).add(name)
            elif not kind and value and re.fullmatch(r"-?\d+(\.\d+)?", value):
                # var n = 5 guarda um inteiro: no Godot a divisao por ele e inteira.
                (int_fields if "." not in value else float_fields).add(name)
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
    gen.int_fields, gen.float_fields = int_fields, float_fields
    gen.enums = enums
    gen.lambdas = lambdas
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
