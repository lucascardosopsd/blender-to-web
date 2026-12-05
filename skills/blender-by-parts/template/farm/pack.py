"""Package a render job for rented GPU boxes: the CODE that builds the scene, not the scene.

  python farm/pack.py <job> --frames 1-528 --workers 8 [--quality final] [--skip 12,13] [--frames-file list.txt]
                             [--build-args "--mode shot"] [--include extra_file_or_folder ...]

Writes farm/pkg_<job>.zip and farm/job_<job>.json. The zip holds kit.py, build.py, parts.json, shot.json, parts/*.py,
farm/box_run.sh and the job file: a few hundred kilobytes, where a saved .blend of a detailed model is hundreds of
megabytes. Every box unpacks it and rebuilds the scene from the same Python, so every box renders the same picture.
That only holds if every frame is a function of the frame number alone (no simulations, no caches, no image files).

Frames are dealt round-robin to the workers, so every box gets cheap and expensive frames alike and they finish
together. Keep each box's share small enough to redo: boxes can die mid-run.

Refuses any file over 5 MB and any .blend unless --allow-large: if the package is big, it is carrying a model.
"""
import argparse
import glob
import json
import os
import re
import shutil
import sys
import zipfile
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)


def blender_version():
    candidates = [os.environ.get("BLENDER")]
    note = os.path.join(ROOT, "blender_path.txt")
    if os.path.exists(note):
        candidates.append(open(note, encoding="utf-8").read().strip().strip('"'))
    candidates.append(shutil.which("blender"))
    found = []
    for pattern in (r"C:\Program Files\Blender Foundation\*\blender.exe",
                    os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Blender Foundation", "*", "blender.exe"),
                    "/Applications/Blender*.app/Contents/MacOS/Blender", "/usr/bin/blender", "/snap/bin/blender",
                    os.path.expanduser("~/blender*/blender")):
        found += glob.glob(pattern)

    def path_version(path):
        matches = re.findall(r"(\d+)\.(\d+)(?:\.(\d+))?", path)
        return tuple(int(x or 0) for x in matches[-1]) if matches else (0, 0, 0)

    candidates += sorted(found, key=path_version, reverse=True)
    for path in candidates:
        if not path or not os.path.exists(path):
            continue
        try:
            result = subprocess.run([path, "--background", "--factory-startup", "--version"],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=20)
            match = re.search(r"Blender\s+(\d+\.\d+\.\d+)", result.stdout)
            if match:
                return match.group(1)
        except (OSError, subprocess.SubprocessError):
            pass
    return "3.6.23"


def parse_frames(text):
    out = []
    for tok in [t for t in text.replace("\n", ",").split(",") if t.strip()]:
        if "-" in tok:
            lo, hi = tok.split("-")
            out += list(range(int(lo), int(hi) + 1))
        else:
            out.append(int(tok))
    return out


ap = argparse.ArgumentParser()
ap.add_argument("job")
ap.add_argument("--frames", default="")
ap.add_argument("--frames-file", default="")
ap.add_argument("--skip", default="")
ap.add_argument("--workers", type=int, default=8)
ap.add_argument("--quality", default="final")
ap.add_argument("--build-args", default="--mode shot", help="passed to build.py on every box, before --frames/--quality/--out")
ap.add_argument("--include", nargs="*", default=[])
ap.add_argument("--allow-large", action="store_true")
a = ap.parse_args()

if a.workers < 1:
    sys.exit("--workers must be at least 1")

frames = parse_frames(open(a.frames_file).read()) if a.frames_file else parse_frames(a.frames)
skip = set(parse_frames(a.skip))
frames = [f for f in frames if f not in skip]
if not frames:
    sys.exit("no frames: give --frames 1-48 or --frames-file")
deal = {str(w): ",".join(str(f) for i, f in enumerate(frames) if i % a.workers == w - 1) for w in range(1, a.workers + 1)}
deal = {k: v for k, v in deal.items() if v}

job = {"job": a.job, "frames": deal, "quality": a.quality, "build_args": a.build_args,
       "blender_version": blender_version()}
json.dump(job, open(f"farm/job_{a.job}.json", "w"), indent=1)

files = [f for f in ("kit.py", "build.py", "parts.json", "shot.json") if os.path.exists(f)] + sorted(glob.glob("parts/[0-9]*.py"))
for inc in a.include:
    files += [os.path.join(d, n) for d, _, ns in os.walk(inc) for n in ns] if os.path.isdir(inc) else [inc]
pkg = f"farm/pkg_{a.job}.zip"
with zipfile.ZipFile(pkg, "w", zipfile.ZIP_DEFLATED) as z:
    for f in files:
        big = os.path.getsize(f) > 5 * 1024 * 1024 or f.lower().endswith((".blend", ".blend1"))
        if big and not a.allow_large:
            sys.exit(f"{f} is a model or over 5 MB. Zip code, not models. (--allow-large if you are sure)")
        z.write(f, f.replace("\\", "/"))
    z.write(f"farm/job_{a.job}.json", "farm_job.json")
    z.write("farm/box_run.sh", "box_run.sh")
print(f"[farm] packed {pkg}: {os.path.getsize(pkg)} bytes, {len(files)} files; frames per worker: " + json.dumps({k: len(v.split(',')) for k, v in deal.items()}))
print(f"[farm] Blender version: {job['blender_version']}")
