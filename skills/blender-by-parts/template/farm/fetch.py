"""Pull frames_<box>.zip from each pod, verify every owed frame, and say which pods are safe to stop.

  python farm/fetch.py <job> <render folder> [box numbers...] [--size 1920x1080]
  python farm/fetch.py dry renders/dry --local-dir farm/box_dry

Remote zips are copied with scp using farm/pods_<job>.json, written by runpod.py ssh-info. The local-dir option reads
frames_<box>.zip files from a folder for a dry run. Verified pods are recorded in farm/safe_<job>.json.
"""
import argparse
import binascii
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import zipfile
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

ap = argparse.ArgumentParser()
ap.add_argument("job")
ap.add_argument("dest")
ap.add_argument("boxes", nargs="*")
ap.add_argument("--size", default="")
ap.add_argument("--local-dir", default="")
ap.add_argument("--identity", default="")
a = ap.parse_args()

job, dest = a.job, a.dest
size = tuple(int(x) for x in a.size.lower().split("x")) if a.size else None
J = json.load(open(f"farm/job_{job}.json", encoding="utf-8"))
pods_path = f"farm/pods_{job}.json"
P = json.load(open(pods_path, encoding="utf-8")) if os.path.exists(pods_path) else {"pods": []}
pods_by_box = {str(p.get("box")): p for p in P.get("pods", []) if p.get("box") is not None}
try:
    old_safe = json.load(open(f"farm/safe_{job}.json", encoding="utf-8")).get("safe", {})
except (OSError, ValueError):
    old_safe = {}
safe = dict(old_safe)
os.makedirs(dest, exist_ok=True)
os.makedirs(f"farm/zips_{job}", exist_ok=True)


def frame_no(name):
    match = re.search(r"(\d+)", os.path.splitext(os.path.basename(name))[0])
    return int(match.group(1)) if match else None


def png_info(path):
    if not os.path.exists(path) or os.path.getsize(path) < 1024:
        return None
    try:
        with open(path, "rb") as fh:
            if fh.read(8) != b"\x89PNG\r\n\x1a\n":
                return None
            width = height = None
            saw_idat = False
            inflater = zlib.decompressobj()
            while True:
                header = fh.read(8)
                if len(header) != 8:
                    return None
                length, kind = struct.unpack(">I4s", header)
                if length > os.path.getsize(path):
                    return None
                data = fh.read(length)
                checksum = fh.read(4)
                if len(data) != length or len(checksum) != 4:
                    return None
                expected = struct.unpack(">I", checksum)[0]
                actual = binascii.crc32(data, binascii.crc32(kind)) & 0xFFFFFFFF
                if actual != expected:
                    return None
                if kind == b"IHDR":
                    if length != 13:
                        return None
                    width, height = struct.unpack(">II", data[:8])
                elif kind == b"IDAT":
                    saw_idat = True
                    inflater.decompress(data)
                elif kind == b"IEND":
                    return (width, height) if length == 0 and saw_idat and inflater.eof else None
    except (OSError, ValueError, struct.error, zlib.error):
        return None


def good(path):
    info = png_info(path)
    return info is not None and (size is None or info == size)


def identity_path():
    if a.identity:
        return os.path.expanduser(a.identity)
    for name in ("id_ed25519", "id_rsa"):
        candidate = os.path.expanduser(os.path.join("~", ".ssh", name))
        if os.path.isfile(candidate):
            return candidate
    return ""


def copy_zip(box, zpath):
    if a.local_dir:
        src = os.path.join(a.local_dir, f"frames_{box}.zip")
        if not os.path.isfile(src):
            raise OSError(f"not found: {src}")
        shutil.copyfile(src, zpath)
        return
    pod = pods_by_box.get(str(box))
    if not pod or not pod.get("host") or not pod.get("port"):
        raise OSError(f"no SSH host and port for box {box} in {pods_path}; run runpod.py ssh-info --job {job}")
    cmd = ["scp"]
    key = identity_path()
    if key:
        cmd += ["-i", key]
    cmd += ["-P", str(pod["port"]), f"{pod.get('user', 'root')}@{pod['host']}:/workspace/job/frames_{box}.zip", zpath]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode:
        raise OSError(result.stderr.strip() or f"scp exited {result.returncode}")


owed_all, missing_all = [], []
selected = a.boxes or sorted(J["frames"], key=int)
for b in selected:
    if b not in J["frames"]:
        print(f"box {b}: not in farm/job_{job}.json")
        missing_all.extend(int(x) for x in J["frames"].get(b, "").split(",") if x)
        safe.pop(str(b), None)
        continue
    owed = [int(x) for x in J["frames"][b].split(",") if x]
    owed_all += owed
    zpath = f"farm/zips_{job}/b{b}.zip"
    try:
        copy_zip(b, zpath)
        with zipfile.ZipFile(zpath) as z:
            for name in z.namelist():
                if name.lower().endswith(".png"):
                    target = os.path.join(dest, os.path.basename(name))
                    with open(target, "wb") as fh:
                        fh.write(z.read(name))
    except (OSError, zipfile.BadZipFile, subprocess.SubprocessError) as e:
        print(f"box {b}: scp or unzip failed: {e}")

    have = {frame_no(n): os.path.join(dest, n) for n in os.listdir(dest) if n.lower().endswith(".png")}
    ok = [f for f in owed if f in have and good(have[f])]
    miss = [f for f in owed if f not in ok]
    missing_all += miss
    mb = os.path.getsize(zpath) // 1048576 if os.path.exists(zpath) else 0
    if miss:
        safe.pop(str(b), None)
        print(f"box {b}: {len(ok)} of {len(owed)} frames verified; missing or bad {len(miss)} -> do NOT stop; re-render {','.join(map(str, miss[:40]))}{' ...' if len(miss) > 40 else ''}")
    else:
        pod = pods_by_box.get(str(b), {})
        safe[str(b)] = {"pod_id": pod.get("id")}
        print(f"box {b}: {len(ok)} of {len(owed)} frames verified, {mb} MB -> SAFE TO STOP box {b}")

open(f"farm/missing_{job}.txt", "w", encoding="utf-8").write(",".join(map(str, sorted(set(missing_all)))))
json.dump({"job": job, "safe": safe}, open(f"farm/safe_{job}.json", "w", encoding="utf-8"), indent=2)
print(f"[farm] frames verified: {len(owed_all) - len(missing_all)} of {len(owed_all)}; still owed: {len(missing_all)} (farm/missing_{job}.txt)")
sys.exit(1 if missing_all else 0)
