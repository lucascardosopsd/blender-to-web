r"""Load project parts into a separate collection in the open Blender scene.

Run this through MCP's execute_blender_code tool after setting ARGS, for example:

  ARGS = {"project": r"C:\work\object", "parts": "10,20", "mode": "build", "blend": r"C:\work\object\out\model.blend"}
  exec(open(r"C:\work\object\tools\live_load.py").read())

This script never saves the open .blend. Parts use build.py's context and kit.py's
helpers, but the command-line build entry point is not called because it resets the scene.
"""
import importlib
import json
import os
import re
import sys

import bpy


def _path(path):
    return os.path.normcase(os.path.abspath(os.path.normpath(path)))


def _load_kit(project):
    path = os.path.join(project, "kit.py")
    current = sys.modules.get("kit")
    if current is not None and _path(getattr(current, "__file__", "")) != _path(path):
        del sys.modules["kit"]
        current = None
    sys.path[:] = [entry for entry in sys.path if not entry or _path(entry) != _path(project)]
    sys.path.insert(0, project)
    if current is None:
        return importlib.import_module("kit")
    return importlib.reload(current)


def _load_build(project):
    path = os.path.join(project, "build.py")
    for finder in list(sys.meta_path):
        if getattr(finder, "_live_build_finder", False):
            sys.meta_path.remove(finder)
    current = sys.modules.get("build")
    if current is not None and _path(getattr(current, "__file__", "")) != _path(path):
        del sys.modules["build"]
        current = None
    if current is None:
        return importlib.import_module("build")
    return importlib.reload(current)


def _part_files(project, requested):
    folder = os.path.join(project, "parts")
    if not os.path.isdir(folder):
        raise RuntimeError("Project has no parts folder: " + folder)
    files = []
    prefixes = [] if requested.strip().lower() in ("", "all") else [
        item.strip() for item in requested.split(",") if item.strip()
    ]
    for filename in sorted(os.listdir(folder)):
        if not (filename[:2].isdigit() and filename.endswith(".py")):
            continue
        number = int(filename[:2])
        if prefixes:
            if any(filename.startswith(prefix) for prefix in prefixes):
                files.append(filename)
        elif 10 <= number < 80:
            files.append(filename)
    if not files:
        raise RuntimeError("No part files matched: " + (requested or "all (10-79)"))
    return files


def _parents_of(collection):
    parents = []
    for parent in list(bpy.data.collections) + [scene.collection for scene in bpy.data.scenes]:
        if any(child == collection for child in parent.children):
            parents.append(parent)
    return parents


def _remove_old_collection(name, scene):
    old = bpy.data.collections.get(name)
    if old is None:
        return
    subtree = set()

    def walk(collection):
        if collection in subtree:
            return
        subtree.add(collection)
        for child in collection.children:
            walk(child)

    walk(old)
    external = [parent for parent in _parents_of(old) if parent not in subtree and parent != scene.collection]
    if external:
        raise RuntimeError("Cannot replace " + name + ": it is linked into another collection or scene")
    protected = set()
    for collection in subtree:
        if collection is old:
            continue
        if any(parent not in subtree for parent in _parents_of(collection)):
            protected.add(collection)
    objects = set()
    for collection in subtree:
        objects.update(collection.objects)
    for obj in objects:
        if all(user in subtree and user not in protected for user in obj.users_collection):
            bpy.data.objects.remove(obj, do_unlink=True)
    for collection in sorted((c for c in subtree if c is not old), key=lambda c: len(c.name), reverse=True):
        if not any(parent not in subtree for parent in _parents_of(collection)):
            bpy.data.collections.remove(collection, do_unlink=True)
    bpy.data.collections.remove(old, do_unlink=True)


def _simple_value(value):
    if isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (tuple, list)) and all(isinstance(x, (bool, int, float, str)) for x in value):
        return tuple(value)
    return None


def _capture_rna(block):
    saved = {}
    if block is None or not hasattr(block, "bl_rna"):
        return saved
    for prop in block.bl_rna.properties:
        key = prop.identifier
        if key == "rna_type" or prop.is_readonly:
            continue
        try:
            value = _simple_value(getattr(block, key))
        except Exception:
            continue
        if value is not None:
            saved[key] = value
    return saved


def _restore_rna(block, saved):
    for key, value in saved.items():
        try:
            setattr(block, key, value)
        except Exception:
            pass


def _scene_snapshot(scene):
    nested = {}
    for key in ("image_settings", "ffmpeg"):
        try:
            nested[key] = _capture_rna(getattr(scene.render, key))
        except Exception:
            pass
    for key in ("view_settings", "display_settings", "sequencer_colorspace_settings"):
        try:
            nested["scene:" + key] = _capture_rna(getattr(scene, key))
        except Exception:
            pass
    cycles = _capture_rna(getattr(scene, "cycles", None))
    return {
        "render": _capture_rna(scene.render),
        "nested": nested,
        "cycles": cycles,
        "camera": scene.camera,
        "world": scene.world,
        "frame": scene.frame_current,
        "frame_start": scene.frame_start,
        "frame_end": scene.frame_end,
    }


def _restore_scene(scene, saved):
    _restore_rna(scene.render, saved["render"])
    for key, values in saved["nested"].items():
        try:
            if key.startswith("scene:"):
                _restore_rna(getattr(scene, key[len("scene:"):]), values)
            else:
                _restore_rna(getattr(scene.render, key), values)
        except Exception:
            pass
    _restore_rna(getattr(scene, "cycles", None), saved["cycles"])
    scene.camera = saved["camera"]
    scene.world = saved["world"]
    scene.frame_start = saved["frame_start"]
    scene.frame_end = saved["frame_end"]
    scene.frame_set(saved["frame"])


def _summary(label, objects, kit):
    objects = list(set(objects))
    measured = kit.extent(objects)
    tris = kit.tris(objects)
    bounds = {"min": measured["min"], "max": measured["max"]}
    print("[live] {}: objects={} tris={} bounds={}".format(
        label, len(objects), tris, json.dumps(bounds, separators=(",", ":"))
    ))
    return {"objects": len(objects), "tris": tris, "bounds": bounds}


def _run_build(build, scene, files, sections, current):
    names = [filename[:-3] for filename in files]
    for name in names:
        sections[name] = _live_collection(name, current, sections)
    current["section"] = ""
    return build.build_parts_into(scene, names, mode="preview")


def _live_collection(name, current, sections):
    collection = sections.get(name)
    if collection is None:
        collection = bpy.data.collections.new(name)
        current["live"].children.link(collection)
        sections[name] = collection
    return collection


def _append_blend(path, live, kit):
    if not os.path.isfile(path):
        raise RuntimeError("Blend file not found: " + path)
    with bpy.data.libraries.load(path, link=False) as (source, target):
        object_names = list(source.objects)
        section_names = [name for name in source.collections if re.match(r"^\d{2}_", name)]
        target.objects = object_names
        target.collections = section_names
    imported_objects = [obj for obj in target.objects if obj is not None]
    imported_collections = [coll for coll in target.collections if coll is not None]
    for collection in imported_collections:
        if collection.name not in [child.name for child in live.children]:
            live.children.link(collection)
    for obj in imported_objects:
        if not any(collection == live for collection in obj.users_collection):
            live.objects.link(obj)
    sections = {}
    for collection in imported_collections:
        if re.match(r"^\d{2}_", collection.name):
            sections[collection.name] = collection
    if not sections:
        sections["model"] = live
    return imported_objects, sections


def _main(args):
    project_value = str(args.get("project", "")).strip()
    if not project_value:
        raise RuntimeError("Set ARGS['project'] to an existing project folder")
    project = _path(project_value)
    if not os.path.isdir(project):
        raise RuntimeError("Set ARGS['project'] to an existing project folder")
    mode = str(args.get("mode", "build")).strip().lower()
    if mode not in ("build", "append"):
        raise RuntimeError("mode must be 'build' or 'append'")
    requested = str(args.get("parts", "all")).strip() or "all"
    label = "all" if requested.lower() == "all" else ",".join(
        part.strip() for part in requested.split(",") if part.strip()
    )
    live_name = "LIVE_" + re.sub(r"[^A-Za-z0-9_,.-]+", "_", label).strip("_,.-")
    scene = bpy.context.scene
    saved_scene = _scene_snapshot(scene)
    saved_path = list(sys.path)
    saved_meta_path = [finder for finder in sys.meta_path if not getattr(finder, "_live_build_finder", False)]
    kit = None
    original_helpers = {}
    original_root = None
    had_root = False
    live = None
    try:
        kit = _load_kit(project)
        original_helpers = {name: getattr(kit, name) for name in ("col", "root", "_finish", "pipe", "report")}
        had_root = "root" in kit.P
        original_root = kit.P.get("root")
        build = _load_build(project)
        files = _part_files(project, requested) if mode == "build" else []
        blend = None
        if mode == "append":
            blend = _path(args.get("blend") or os.path.join(project, "out", "model.blend"))
            if not os.path.isfile(blend):
                raise RuntimeError("Blend file not found: " + blend)
        _remove_old_collection(live_name, scene)
        live = bpy.data.collections.new(live_name)
        scene.collection.children.link(live)
        current = {"live": live, "section": ""}
        sections = {}

        def live_col(name=None):
            key = str(name or current.get("section") or "section")
            if key in (filename[:-3] for filename in files):
                current["section"] = key
            return _live_collection(key, current, sections)

        root_name = str(kit.P.get("root", "ROOT"))
        root_holder = {"object": None}

        def live_root():
            if root_holder["object"] is None:
                existing = bpy.data.objects.get(root_name)
                name = root_name if existing is None else live_name + "_" + root_name
                obj = bpy.data.objects.new(name, None)
                obj.empty_display_size = 0.1
                obj.location = (0.0, 0.0, float(kit.P.get("origin_height", 0.0)))
                live.objects.link(obj)
                root_holder["object"] = obj
                kit.P["root"] = obj.name
            return root_holder["object"]

        kit.col = live_col
        kit.root = live_root
        original_finish = kit._finish

        def live_finish(name, bm, collection=None, material=None, smooth=True):
            return original_finish(name, bm, collection or live_col(), material, smooth)

        kit._finish = live_finish
        original_pipe = kit.pipe

        def live_pipe(name, points, radius, collection=None, material=None, seg=12, smooth=True, cyclic=False):
            return original_pipe(name, points, radius, collection or live_col(), material, seg, smooth, cyclic)

        kit.pipe = live_pipe

        def live_report(section_name):
            collection = sections.get(section_name)
            if collection is None:
                return None
            objects = list(collection.all_objects)
            measured = kit.extent(objects)
            measured["objects"] = len(objects)
            measured["tris"] = kit.tris(objects)
            spec = (kit.P.get("parts", {}).get(section_name) or {}).get("envelope")
            print("[report] {}: {}".format(section_name, json.dumps(measured)))
            if spec:
                bad = kit.envelope_misses(measured, spec)
                print("[report] {}: envelope {} -> {}".format(
                    section_name, json.dumps(spec), "OK" if not bad else "OUT: " + "; ".join(bad)
                ))
            return measured

        kit.report = live_report
        live_root()
        if mode == "build":
            names = _run_build(build, scene, files, sections, current)
            for name in names:
                _summary(name, sections.get(name, live).all_objects, kit)
        else:
            objects, append_sections = _append_blend(blend, live, kit)
            sections.update(append_sections)
            for name, collection in append_sections.items():
                _summary(name, collection.all_objects, kit)
            if not append_sections or list(append_sections) == ["model"]:
                _summary("model", objects, kit)
        _summary(live_name, live.all_objects, kit)
        print("[live] ready: {}".format(live_name))
    finally:
        if kit is not None:
            for name, value in original_helpers.items():
                setattr(kit, name, value)
            if had_root:
                kit.P["root"] = original_root
            else:
                kit.P.pop("root", None)
        _restore_scene(scene, saved_scene)
        sys.path[:] = saved_path
        sys.meta_path[:] = saved_meta_path


try:
    _main(globals().get("ARGS", {}))
except Exception as exc:
    print("[live] ERROR: {}".format(exc))
    raise
