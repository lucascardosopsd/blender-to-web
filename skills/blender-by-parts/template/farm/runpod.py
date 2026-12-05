"""Manage one-GPU RunPod Pods for a render job.

  python farm/runpod.py gpus
  python farm/runpod.py create --job final --count 8 --gpu-type "NVIDIA GeForce RTX 4090" --rate 0.69
  python farm/runpod.py create --job final --count 8 --gpu-type "NVIDIA GeForce RTX 4090" --rate 0.69 --yes
  python farm/runpod.py list [--job final]
  python farm/runpod.py ssh-info --job final
  python farm/runpod.py stop <pod-id>|--job final
  python farm/runpod.py terminate <pod-id>|--job final [--force]

RUNPOD_API_KEY is read from the environment. REST calls use RUNPOD_BASE_URL, which defaults to
https://api.runpod.io/v2. The v2 GPU catalog supplies GPU IDs and hourly prices.
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

BASE = os.environ.get("RUNPOD_BASE_URL", "https://api.runpod.io/v2").rstrip("/")
DEFAULT_IMAGE = "runpod/pytorch:2.1.0-py3.10-cuda11.8.0-devel-ubuntu22.04"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)


def request(method, path, payload=None):
    """Make one authenticated REST request and decode its JSON response."""
    key = os.environ.get("RUNPOD_API_KEY", "")
    if not key:
        raise RuntimeError("RUNPOD_API_KEY is not set")
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = Request(BASE + path, data=data, method=method,
                  headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=60) as response:
            body = response.read()
    except HTTPError as e:
        detail = e.read().decode("utf-8", "replace").strip().replace(key, "[redacted]")
        reason = str(e.reason).replace(key, "[redacted]")
        raise RuntimeError(f"RunPod API HTTP {e.code}: {detail or reason}") from None
    except URLError as e:
        reason = str(e.reason).replace(key, "[redacted]")
        raise RuntimeError(f"RunPod API connection failed: {reason}") from None
    if not body:
        return None
    try:
        return json.loads(body.decode("utf-8"))
    except ValueError:
        return body.decode("utf-8", "replace")


def valid_job(job):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,80}", job):
        raise RuntimeError("job names may contain letters, numbers, dot, underscore, and hyphen")
    return job


def all_pods():
    pods, cursor, seen = [], None, set()
    while True:
        path = "/pods?limit=1000"
        if cursor:
            path += "&cursor=" + quote(cursor, safe="")
        page = request("GET", path)
        if not isinstance(page, dict) or not isinstance(page.get("pods"), list):
            raise RuntimeError("RunPod GET /pods did not return a v2 pod list")
        pods.extend(page["pods"])
        pagination = page.get("pagination") or {}
        if not pagination.get("hasNextPage"):
            return pods
        cursor = pagination.get("nextCursor")
        if not cursor or cursor in seen:
            raise RuntimeError("RunPod GET /pods returned an invalid pagination cursor")
        seen.add(cursor)


def job_box(job, name):
    match = re.fullmatch(re.escape(job) + r"-box(\d+)", name or "")
    return match.group(1) if match else None


def job_pods(job):
    return [p for p in all_pods() if job_box(job, p.get("name")) is not None]


def ssh_public_key():
    home = Path.home() / ".ssh"
    for name in ("id_ed25519.pub", "id_rsa.pub"):
        path = home / name
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
    return ""


def pod_id(pod):
    value = pod.get("id") or pod.get("podId")
    if not value:
        raise RuntimeError("RunPod response did not include a Pod ID")
    return str(value)


def hourly(pod):
    value = pod.get("cost")
    try:
        return f"${float(value):.2f}/h"
    except (TypeError, ValueError):
        return "price pending"


def create(args):
    valid_job(args.job)
    if args.count < 1:
        raise RuntimeError("--count must be at least 1")
    if args.disk < 1:
        raise RuntimeError("--disk must be at least 1 GB")
    if args.rate is not None and args.rate < 0:
        raise RuntimeError("--rate cannot be negative")
    if args.yes and args.rate is None:
        raise RuntimeError("--yes requires --rate so the hourly total is shown before pods are created")
    if args.yes and not os.environ.get("RUNPOD_API_KEY"):
        raise RuntimeError("RUNPOD_API_KEY is not set")
    total = args.rate * args.count if args.rate is not None else None
    action = "Creating" if args.yes else "Would create"
    print(f"{action} {args.count} one-GPU {args.cloud} pod(s) named {args.job}-box1 through {args.job}-box{args.count}.")
    print(f"GPU: {args.gpu_type}; image: {args.image}; container disk: {args.disk} GB; SSH port: 22/tcp")
    if total is None:
        print("Hourly GPU total: unknown; run `gpus` and pass its cloud price with --rate.")
    else:
        print(f"Hourly GPU total: ${total:.2f}/h ({args.count} x ${args.rate:.2f}/box-hour)")
    if not args.yes:
        print("Dry plan only. Review estimate.py and this hourly total, then add --yes to create pods.")
        return

    public_key = ssh_public_key()
    if public_key:
        print("Using the local SSH public key from ~/.ssh for PUBLIC_KEY.")
    else:
        print("No ~/.ssh/id_ed25519.pub or id_rsa.pub found; pods will rely on keys saved in RunPod settings.")
    made = []
    for i in range(1, args.count + 1):
        body = {
            "name": f"{args.job}-box{i}",
            "image": args.image,
            "gpu": {"id": args.gpu_type, "count": 1},
            "cloud": args.cloud,
            "disk": args.disk,
            "ports": ["22/tcp"],
            "startSsh": True,
            "env": {},
        }
        if public_key:
            body["env"]["PUBLIC_KEY"] = public_key
        pod = request("POST", "/pods", body)
        if not isinstance(pod, dict):
            raise RuntimeError(f"RunPod did not return a Pod object for {args.job}-box{i}")
        made.append(pod)
        print(f"Created {pod.get('name', args.job + '-box' + str(i))}: {pod_id(pod)} ({hourly(pod)})")
    print(f"[farm] created {len(made)} pod(s); run ssh-info --job {args.job} when they are ready")


def list_pods(args):
    pods = all_pods()
    if args.job:
        valid_job(args.job)
        pods = [p for p in pods if job_box(args.job, p.get("name")) is not None]
    if not pods:
        print("No matching pods.")
        return
    for p in sorted(pods, key=lambda item: item.get("name", "")):
        status = p.get("status", "unknown")
        print(f"{p.get('name', '?')}  {pod_id(p)}  {status}  {hourly(p)}")


def ssh_info(args):
    job = valid_job(args.job)
    pods = job_pods(job)
    rows = []
    for p in sorted(pods, key=lambda item: int(job_box(job, item.get("name")) or 0)):
        box = job_box(job, p.get("name"))
        ssh = p.get("ssh") or {}
        direct = ssh.get("direct") or {}
        proxy = ssh.get("proxy") or {}
        runtime_ports = (p.get("runtime") or {}).get("ports") or []
        mapped_ssh = next((entry for entry in runtime_ports
                           if entry.get("private") == 22 and entry.get("type", "").lower() == "tcp"), {})
        host = direct.get("host") or mapped_ssh.get("ip") or proxy.get("host")
        port = direct.get("port") or mapped_ssh.get("public") or proxy.get("port")
        has_direct = bool((direct.get("host") and direct.get("port"))
                          or (mapped_ssh.get("ip") and mapped_ssh.get("public")))
        user = (direct.get("username") or "root") if has_direct else (proxy.get("username") or "root")
        connection = "direct" if has_direct else "proxy"
        row = {"box": box, "id": pod_id(p), "name": p.get("name"), "host": host,
               "port": port, "user": user, "status": p.get("status", "unknown")}
        rows.append(row)
        if host and port:
            print(f"box {box}: {user}@{host} -p {port} ({connection})")
        else:
            print(f"box {box}: SSH address is not ready ({row['status']})")
    path = f"farm/pods_{job}.json"
    json.dump({"job": job, "pods": rows}, open(path, "w", encoding="utf-8"), indent=2)
    print(f"[farm] wrote {path}")


def target_pods(target, job):
    if job:
        valid_job(job)
        return job_pods(job)
    if not target:
        raise RuntimeError("give a Pod ID or --job NAME")
    pod = request("GET", "/pods/" + quote(target, safe=""))
    if isinstance(pod, dict):
        return [pod]
    raise RuntimeError("RunPod GET /pods/{id} did not return a Pod object")


def stop(args):
    if bool(args.target) == bool(args.job):
        raise RuntimeError("give exactly one Pod ID or --job NAME")
    pods = target_pods(args.target, args.job) if args.job else [{"id": args.target}]
    live = [p for p in pods if p.get("status") not in ("EXITED", "TERMINATED")]
    if not live:
        print("No matching live pods.")
        return
    for p in live:
        pid = pod_id(p)
        request("POST", "/pods/" + quote(pid, safe="") + "/action", {"action": "stop"})
        print(f"Stopped {p.get('name', pid)}: {pid}")


def terminate(args):
    if bool(args.target) == bool(args.job):
        raise RuntimeError("give exactly one Pod ID or --job NAME")
    if args.job:
        job = valid_job(args.job)
        pods = job_pods(job)
        if not pods:
            print("No matching pods.")
            return
        if not args.force:
            try:
                safe = json.load(open(f"farm/safe_{job}.json", encoding="utf-8")).get("safe", {})
            except (OSError, ValueError):
                safe = {}
            unsafe = [p.get("name", pod_id(p)) for p in pods
                      if safe.get(job_box(job, p.get("name")), {}).get("pod_id") != pod_id(p)]
            if unsafe:
                raise RuntimeError("refusing --job terminate; fetch has not marked these pods SAFE: " + ", ".join(unsafe) + ". Use --force only if their data is disposable.")
    else:
        pods = [{"id": args.target}]
    for p in pods:
        pid = pod_id(p)
        request("DELETE", "/pods/" + quote(pid, safe=""))
        print(f"Terminated {p.get('name', pid)}: {pid}")


def main():
    ap = argparse.ArgumentParser(description="Manage RunPod render pods. RUNPOD_API_KEY is read from the environment.")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("gpus", help="list GPU IDs and v2 hourly prices")
    c = sub.add_parser("create", help="plan or create one-GPU pods")
    c.add_argument("--job", required=True)
    c.add_argument("--count", type=int, required=True)
    c.add_argument("--gpu-type", required=True)
    c.add_argument("--image", default=DEFAULT_IMAGE)
    c.add_argument("--cloud", choices=("SECURE", "COMMUNITY"), default="SECURE")
    c.add_argument("--disk", type=int, default=50)
    c.add_argument("--rate", type=float, help="USD per box per hour from `gpus` for the selected cloud")
    c.add_argument("--yes", action="store_true", help="create pods after reviewing estimate.py and the hourly total")
    l = sub.add_parser("list", help="list pods")
    l.add_argument("--job", default="")
    s = sub.add_parser("ssh-info", help="print SSH endpoints and save them for fetch.py")
    s.add_argument("--job", required=True)
    for name in ("stop", "terminate"):
        p = sub.add_parser(name, help=f"{name} one pod or every pod in a job")
        p.add_argument("target", nargs="?")
        p.add_argument("--job", default="")
        if name == "terminate":
            p.add_argument("--force", action="store_true")
    args = ap.parse_args()
    try:
        if args.command == "gpus":
            catalog = request("GET", "/catalog/gpus")
            if not isinstance(catalog, dict) or not isinstance(catalog.get("gpus"), list):
                raise RuntimeError("RunPod GET /catalog/gpus did not return a v2 GPU catalog")
            print("GPU ID | SECURE ($/h) | COMMUNITY ($/h)")
            for gpu in sorted(catalog["gpus"], key=lambda item: item.get("id", "")):
                prices = gpu.get("price") or {}
                secure = f"{float(prices['secure']):.2f}" if prices.get("secure") is not None else "n/a"
                community = f"{float(prices['community']):.2f}" if prices.get("community") is not None else "n/a"
                name = gpu.get("name")
                label = f"{gpu.get('id', '?')} ({name})" if name and name != gpu.get("id") else gpu.get("id", "?")
                print(f"{label} | {secure} | {community}")
        elif args.command == "create":
            create(args)
        elif args.command == "list":
            list_pods(args)
        elif args.command == "ssh-info":
            ssh_info(args)
        elif args.command == "stop":
            stop(args)
        elif args.command == "terminate":
            terminate(args)
    except (RuntimeError, OSError, ValueError) as e:
        sys.exit(f"[runpod] {e}")


if __name__ == "__main__":
    main()
