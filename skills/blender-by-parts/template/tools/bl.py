"""One Blender at a time on this machine's GPU.

  python tools/bl.py --log logs/base_r1.log -- --parts 10 --views q_front --out previews/10/r1
  python tools/bl.py --log logs/assembly.log --extra tools/assembly_check.py -- --views none
  python tools/bl.py --log logs/x.log --script other.py --blend out/thing.blend -- <that script's arguments>

Several builders render previews at the same time. Without a queue their renders fight over the GPU and every one of
them gets many times slower. This waits its turn (a lock folder in the project), runs headless Blender on build.py
with everything after "--", writes Blender's whole output to the log, and prints only the lines that matter.

Blender is found from, in order: --blender, the BLENDER environment variable, a `blender_path.txt` file in the
project folder (one line: the full path), `blender` on PATH, then the usual install folders. If no path is pinned,
the newest version found is used and the other installs are listed. The first line reports Blender's real version.
Write the one you want in blender_path.txt so every agent uses the same one.
"""
import argparse
import functools
import glob
import os
import re
import shutil
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(ROOT, ".render.lock")
BEAT = 15          # the running job touches the lock this often (seconds)
STALE = 120        # a lock nobody has touched for this long belongs to a job that died
SHOW = re.compile(r"^\[(report|build|preview|render|turntable|part|overlap|attach|float|check|envelope|farm|web)[^\]]*\]|^===|Error|Traceback|WARNING")
FOUND_ALTERNATIVES = []


@functools.lru_cache(maxsize=None)
def blender_version(path):
    """Read the version from Blender itself, once per executable during this run."""
    try:
        result = subprocess.run([path, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
        output = result.stdout + result.stderr
    except (OSError, subprocess.TimeoutExpired) as exc:
        return (0, 0, 0), f"unknown ({exc})"
    match = re.search(r"\bBlender\s+(\d+)\.(\d+)(?:\.(\d+))?", output)
    if not match:
        return (0, 0, 0), "unknown"
    version = tuple(int(x or 0) for x in match.groups())
    return version, ".".join(str(x) for x in version)


def find_blender(explicit=None):
    global FOUND_ALTERNATIVES
    cands = [explicit, os.environ.get("BLENDER")]
    note = os.path.join(ROOT, "blender_path.txt")
    if os.path.exists(note):
        cands.append(open(note, encoding="utf-8").read().strip().strip('"'))
    for c in cands:
        if c and os.path.exists(c):
            FOUND_ALTERNATIVES = []
            return c

    found = []
    path_blender = shutil.which("blender")
    if path_blender:
        found.append(path_blender)
    for pat in (r"C:\Program Files\Blender Foundation\*\blender.exe",
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Blender Foundation", "*", "blender.exe"),
                "/Applications/Blender*.app/Contents/MacOS/Blender", "/usr/bin/blender", "/snap/bin/blender",
                os.path.expanduser("~/blender*/blender")):
        found += glob.glob(pat)
    unique = {}
    for path in found:
        if path and os.path.exists(path):
            unique.setdefault(os.path.normcase(os.path.abspath(path)), path)
    found = list(unique.values())
    found.sort(key=lambda path: blender_version(path)[0], reverse=True)
    if found:
        FOUND_ALTERNATIVES = found[1:]
        return found[0]
    sys.exit("Blender not found. Set blender_path.txt or BLENDER, or pass --blender with the full path to Blender.")


def take_lock():
    t0 = time.time()
    while True:
        try:
            os.mkdir(LOCK)
            return time.time() - t0
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(LOCK) > STALE:
                    os.rmdir(LOCK)
                    continue
            except OSError:
                pass
            time.sleep(2)


def main():
    argv = sys.argv[1:]
    rest = argv[argv.index("--") + 1:] if "--" in argv else []
    mine = argv[:argv.index("--")] if "--" in argv else argv
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", required=True)
    ap.add_argument("--script", default="build.py")
    ap.add_argument("--extra", default="", help="more scripts to run in the same Blender after the first, comma separated")
    ap.add_argument("--blend", default="", help="open this .blend first (default: an empty factory scene)")
    ap.add_argument("--blender", default="")
    ap.add_argument("--no-lock", action="store_true")
    a = ap.parse_args(mine)

    blender = find_blender(a.blender)
    version, version_text = blender_version(blender)
    print(f"[bl] Blender {version_text} | {blender}", flush=True)
    if FOUND_ALTERNATIVES:
        others = ", ".join(f"Blender {blender_version(path)[1]} at {path}" for path in FOUND_ALTERNATIVES)
        print(f"[bl] found other installs: {others}; pin the one you want in blender_path.txt", flush=True)
    if version < (3, 6, 0):
        print(f"[bl] WARNING: Blender {version_text} is older than 3.6 LTS; this workflow targets Blender 3.6 and newer.", flush=True)
    log = a.log if os.path.isabs(a.log) else os.path.join(ROOT, a.log)
    os.makedirs(os.path.dirname(log) or ".", exist_ok=True)
    cmd = [blender, "-b"] + ([a.blend] if a.blend else []) + ["--factory-startup", "--python-exit-code", "1", "-P", a.script]
    for s in [x for x in a.extra.split(",") if x.strip()]:
        cmd += ["-P", s.strip()]
    cmd += ["--"] + rest

    waited = 0.0 if a.no_lock else take_lock()
    stop = threading.Event()

    def beat():
        while not stop.wait(BEAT):
            try:
                os.utime(LOCK, None)
            except OSError:
                pass
    if not a.no_lock:
        threading.Thread(target=beat, daemon=True).start()
    print(f"[bl] waited {waited:.0f}s for the GPU; running (nothing more prints until Blender exits; the log is {os.path.relpath(log, ROOT)})", flush=True)
    t1 = time.time()
    try:
        with open(log, "w", encoding="utf-8", errors="replace") as fh:
            code = subprocess.run(cmd, cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT).returncode
    finally:
        stop.set()
        if not a.no_lock:
            try:
                os.rmdir(LOCK)
            except OSError:
                pass
    print(f"[bl] exit {code} after {time.time() - t1:.0f}s; log: {os.path.relpath(log, ROOT)}")
    lines = [ln.rstrip() for ln in open(log, encoding="utf-8", errors="replace") if SHOW.search(ln) and "HIPEW" not in ln]
    print("\n".join(lines[-80:]))
    sys.exit(code)


main()
