// Control and Rect2 methods dispatched by builtin().
case M_get_position:
    return nodes[idOf(base)].v[P_position];
case M_get_size:
    return nodes[idOf(base)].v[P_size];
#if WITH_TEXTURE_RECTS
case M_get_stretch_mode:
    return read(base, P_stretch_mode);
case M_set_stretch_mode:
    write(base, P_stretch_mode, a);
    break;
case M_get_expand_mode:
    return read(base, P_expand_mode);
case M_set_expand_mode:
    write(base, P_expand_mode, a);
    break;
case M_is_flipped_h:
    return read(base, P_flip_h);
case M_set_flip_h:
    write(base, P_flip_h, a);
    break;
case M_is_flipped_v:
    return read(base, P_flip_v);
case M_set_flip_v:
    write(base, P_flip_v, a);
    break;
#endif
#if WITH_PATCH_CALLS
case M_get_patch_margin:
case M_set_patch_margin:
    if (unsigned(a.num()) >= 4) {
        fail(89);
        break;
    }
    if (method == M_get_patch_margin)
        return read(base, P_patch_margin_left + a.num());
    write(base, P_patch_margin_left + a.num(), b);
    break;
case M_get_texture: return read(base, P_texture);
case M_set_texture: write(base, P_texture, a); break;
case M_get_region_rect: return read(base, P_region_rect);
case M_set_region_rect: write(base, P_region_rect, a); break;
case M_is_draw_center_enabled: return read(base, P_draw_center);
case M_set_draw_center: write(base, P_draw_center, a); break;
case M_get_h_axis_stretch_mode: return read(base, P_axis_stretch_horizontal);
case M_set_h_axis_stretch_mode: write(base, P_axis_stretch_horizontal, a); break;
case M_get_v_axis_stretch_mode: return read(base, P_axis_stretch_vertical);
case M_set_v_axis_stretch_mode: write(base, P_axis_stretch_vertical, a); break;
#endif
case M_get_rect:
case M_get_global_rect:
case M_get_global_position: {
    int id = idOf(base);
#if WITH_SPACE
    if (method == M_get_global_position && def(id).kind >= K_Node3D)
        return read(base, P_global_position);
#endif
    V pos = nodes[id].v[P_position];
    if (method != M_get_rect)
        for (int parent = nodes[id].parent; parent; parent = nodes[parent].parent) {
            V offset = nodes[parent].v[P_position];
            if (offset.vector()) {
                pos.x += offset.x;
                pos.y += offset.y;
            }
        }
    if (method == M_get_global_position)
        return pos;
    return rectangle(pos, nodes[id].v[P_size]);
}
case M_has_point:
case M_get_center:
case M_get_area: {
    if (base.t != RECTANGLE) {
        fail(89);
        return {};
    }
    V pos = at(base, 0), size = at(base, 1);
    if (method == M_get_center)
        return vec(pos.x + size.x * .5f, pos.y + size.y * .5f);
    if (method == M_get_area)
        return number(size.x * size.y);
    return boolean(a.x >= pos.x && a.y >= pos.y && a.x < pos.x + size.x && a.y < pos.y + size.y);
}
case M_queue_sort:
    needsSort = true;
    break;
case M_remove_child: {
    int child = idOf(a);
    if (nodes[child].parent != idOf(base)) {
        fail(27);
        break;
    }
#if WITH_COMPOSITION
    if (nodes[child].inside) unmountBranch(child);
#endif
    unlink(child);
    setOutside(child);
    changed = true;
    break;
}
case M_get_combined_minimum_size:
    return minimumSize(idOf(base));
case M_set_custom_minimum_size:
    write(base, P_custom_minimum_size, a);
    break;
case M_get_columns:
    return read(base, P_columns);
case M_set_columns:
    write(base, P_columns, a);
    break;
case M_is_visible:
    return read(base, P_visible);
case M_get_text:
    return read(base, P_text);
#if WITH_FLOW
case M_get_line_count:
    return integer(labelLines(idOf(base)));
case M_get_autowrap_mode:
    return read(base, P_autowrap_mode);
case M_set_autowrap_mode:
    write(base, P_autowrap_mode, a);
    break;
#endif
case M_set_text:
    write(base, P_text, a);
    break;
case M_is_disabled:
    return read(base, P_disabled);
case M_set_disabled:
    write(base, P_disabled, a);
    break;
#if !WITH_TOUCH_BUTTONS
case M_is_pressed:
    return read(base, P_button_pressed);
#endif
case M_is_hovered:
    // A S31 só informa a posição com o dedo pousado: sem mouse, nunca há hover,
    // como um BaseButton sob InputEventScreenTouch no Godot.
    return boolean(false);
case M_get_draw_mode:
    return integer(drawMode(idOf(base)));
case M_set_pressed:
case M_set_pressed_no_signal:
    write(base, P_button_pressed, a, method == M_set_pressed);
    break;
case M_get_value:
    return read(base, P_value);
#if WITH_PROGRESS_BAR
case M_get_fill_mode:
    return read(base, P_fill_mode);
case M_is_percentage_shown:
    return read(base, P_show_percentage);
case M_get_as_ratio:
    return read(base, P_ratio);
case M_set_fill_mode:
    write(base, P_fill_mode, a);
    break;
case M_set_show_percentage:
    write(base, P_show_percentage, a);
    break;
case M_set_as_ratio:
    write(base, P_ratio, a);
    break;
#endif
case M_set_value:
case M_set_value_no_signal:
    write(base, P_value, a, method == M_set_value);
    break;
