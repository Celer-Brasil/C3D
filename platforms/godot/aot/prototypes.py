"""Read-only scene defaults. Keep node creation and script callbacks in tree order."""

from .ir import quote


class Prototypes:
    def __init__(self):
        self.values = {}
        self.strings = {}
        self.string_bytes = 0
        self.entries = []
        self.ranges = {}
        self.nodes = ["{}"]

    def intern(self, value):
        if value not in self.strings:
            self.strings[value] = self.string_bytes
            self.string_bytes += len(value.encode("utf-8")) + 1
        return self.strings[value]

    def add(self, project, index, parent, script, node):
        assert index == len(self.nodes)
        fields = []
        for field in project.fields:
            # processModes stores the byte separately from Variant properties.
            if field == "process_mode" or field not in node:
                continue
            key = project.prop(field)
            value = node[field]
            # Godot serializes all 32 layers unsigned. APP1 stores signed int32.
            if field == "collision_mask" and isinstance(value, int) and 0x80000000 <= value <= 0xFFFFFFFF:
                value -= 1 << 32
            if isinstance(value, str):
                key |= 0x8000
                ref = self.intern(value)
            else:
                if field in ("modulate", "self_modulate"):
                    literal = f"rgba8({int(value) & 0xffffffff}u)"
                else:
                    literal = project.literal(value)
                ref = self.values.setdefault(literal, len(self.values))
            fields.append(f"{{{key},{ref}}}")
        # A repeated PackedScene may have hundreds of identical children.
        # Share only the immutable template. createTree still copies each
        # field into the individual node before running scene callbacks.
        key = tuple(fields)
        if key not in self.ranges:
            self.ranges[key] = len(self.entries)
            self.entries.extend(fields)
        start = self.ranges[key]
        self.nodes.append(f"{{{parent},{script},{start},{start + len(fields)}}}")

    def source(self):
        if self.string_bytes > 65535 or len(self.entries) > 65535:
            raise ValueError("APP1: tabela de propriedades de cena maior que 64 Ki")
        strings = "".join(quote(s) + r'"\0"' for s in self.strings)
        return "\n".join(
            [
                'static constexpr char initialText[] = ""' + strings + ";",
                "static constexpr V initialValues[]={"
                + (",".join(self.values) or "{}")
                + "};",
                "static constexpr struct FieldInit { uint16_t key, ref; } initialFields[]={"
                + (",".join(self.entries) or "{}")
                + "};",
                "static constexpr struct Prototype { uint16_t parent, script, start, end; } prototypes[]={"
                + ",".join(self.nodes)
                + "};",
                '#include "instantiate.h"',
            ]
        )
