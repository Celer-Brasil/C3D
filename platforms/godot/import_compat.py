"""Compatibility repairs on a disposable export tree, only after Godot rejects it."""

import json
import re
import subprocess

_NAMED = re.compile(
    r'''SCRIPT ERROR: Parse Error: "class_name" isn't allowed in built-in scripts\.\s+'''
    r'at: GDScript::reload \(res://([^()\n]+\.tscn)::([\w-]+):\d+\)'
)
_SCRIPT = re.compile(
    r'^\[sub_resource type="GDScript" id="([\w-]+)"\]\s*'
    r'script/source = ("(?:[^"\\]|\\.)*")\s*(?=^\[|\Z)', re.M
)
# Ignore quoted strings and comments when resolving scene resource references.
_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|;[^\n]*|SubResource\("([\w-]+)"\)')


def externalize(work, log):
    """Keep the source beside its scene, including relative preload paths."""
    rejected = {}
    for path, resource in _NAMED.findall(log):
        scene = (work / path).resolve()
        if scene.is_relative_to(work.resolve()) and scene.is_file():
            rejected.setdefault(scene, set()).add(resource)
    count = 0
    for scene, ids in rejected.items():
        text = scene.read_text()
        replacements, declarations = {}, []

        def extract(m):
            key = m[1]
            if key not in ids:
                return m[0]
            try:
                source = json.loads(m[2], strict=False)
            except ValueError:
                return m[0]
            if not re.search(r"^class_name\s+\w+", source, re.M):
                return m[0]
            script = scene.with_name(f"{scene.stem}_{key}.gd")
            if script.exists():
                raise ValueError(f"Conflito ao externalizar script embutido em {scene.name}: {script.name}")
            script.write_text(source)
            path = script.relative_to(work.resolve()).as_posix()
            ext = "c3d_" + key
            while f'id="{ext}"' in text:
                ext += "_"
            replacements[key] = f'ExtResource("{ext}")'
            declarations.append(f'[ext_resource type="Script" path="res://{path}" id="{ext}"]')
            print(f"C3D: class_name em script embutido, extraído na cópia temporária para res://{path}")
            return ""

        body = _SCRIPT.sub(extract, text)
        if declarations:
            body = _TOKEN.sub(lambda m: replacements.get(m[1], m[0]), body)
            header, _, rest = body.partition("\n")
            scene.write_text("\n".join([header, "", *declarations, rest]))
            count += len(declarations)
    return count


def import_project(cmd, env, timeout=300):
    def run():
        return subprocess.run([*cmd, "--import"], env=env, timeout=timeout, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    imported = run()
    if not imported.returncode and externalize(cmd[-1], imported.stdout):
        imported = run()
    # A global theme can reference textures that were not yet imported.
    if (not imported.returncode and "ERROR:" in imported.stdout
            and "res://.godot/imported/" in imported.stdout):
        imported = run()
    return imported
