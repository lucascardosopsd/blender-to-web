# Rendering final frames on RunPod

Rendering on rented GPUs is optional. Time the job and show the owner the estimate before creating any pods. The
owner must say yes to that estimate before `runpod.py create --yes` is used.

**API note:** `runpod.py` uses RunPod REST API v2 at `https://api.runpod.io/v2` by default. Set `RUNPOD_BASE_URL` to
override the base URL. REST API v1 was retired on November 15, 2026. See the [v1-to-v2 migration guide](https://docs.runpod.io/api-reference-v2/migrate-from-v1)
and [release notes](https://docs.runpod.io/release-notes).

## 1. Set up RunPod and choose a GPU

Create a RunPod account and save your SSH public key in the account's SSH settings. This is needed for SSH access,
especially for organization Pods. The script also sends `PUBLIC_KEY` from `~/.ssh/id_ed25519.pub` or
`~/.ssh/id_rsa.pub` when one is present.

Create an API key and set it in your shell as `RUNPOD_API_KEY`. The key is read from the environment only. Do not
put it in a project file or a command line. Give it the `catalog:read`, `pods:read`, and `pods:write` scopes.

Run `python farm/runpod.py gpus` to read the [v2 GPU catalog](https://docs.runpod.io/api-reference-v2/catalog/list-gpu-types).
It prints the exact GPU ID and secure and community hourly prices. Use the price for the selected cloud as `--rate`;
use one GPU per pod.

## 2. Time one frame and estimate the cost

Time one frame at the final quality. Pick an expensive frame. If frames differ a lot, time one of each kind and use
`--mix`.

```sh
python tools/bl.py --log logs/time_final.log -- --mode shot --frames 200 --quality final --out renders/time
python farm/estimate.py --mix 120:25,408:75 --boxes 8 --rate 0.69
```

`--rate` is USD per box per hour. The estimate includes a 25% margin. Show the number to the owner and wait for a
yes before creating any pods.

## 3. Pack the code

```sh
python farm/pack.py final --frames 1-528 --workers 8 --quality final
```

The zip holds the Python that builds the scene, the job file, and `box_run.sh`. It does not need the built model.
`pack.py` refuses `.blend` files and files over 5 MB unless `--allow-large` is used.

Each frame must depend on its frame number alone. Do not rely on simulations, caches, image files, or unseeded random
values. Frames are dealt round-robin, so each box receives a mix of fast and slow frames. Keep each share small
enough to rerender if a box dies.

The job file records the Blender version, quality, and each worker's frames. `box_run.sh` downloads the matching
official Linux Blender build the first time it runs. The first frame on a box takes longer because Blender builds
the scene and compiles GPU kernels.

## 4. Create and start pods

Review the plan and hourly total first. `--rate` is the per-box hourly price shown by `runpod.py gpus` for the
selected GPU and cloud.

```sh
python farm/runpod.py create --job final --count 8 --gpu-type "NVIDIA GeForce RTX 4090" --cloud SECURE --disk 50 --rate 0.69
```

This prints a plan and creates nothing. After the owner approves the estimate, run the same command with `--yes`:

```sh
python farm/runpod.py create --job final --count 8 --gpu-type "NVIDIA GeForce RTX 4090" --cloud SECURE --disk 50 --rate 0.69 --yes
python farm/runpod.py list --job final
python farm/runpod.py ssh-info --job final
```

`ssh-info` reads the v2 `ssh.direct` public host and mapped port, or the proxy endpoint when direct SSH is not ready.
It writes pod IDs and connection fields (`host`, `port`, `user`) to `farm/pods_final.json` for `fetch.py`. If a pod
is still starting, run it again after the port mapping is ready.

Copy the package to each pod. Replace `PORT`, `IP`, and `BOX` with the values from `ssh-info`:

```sh
ssh -i ~/.ssh/id_ed25519 -p PORT root@IP 'mkdir -p /workspace/job'
scp -i ~/.ssh/id_ed25519 -P PORT farm/pkg_final.zip root@IP:/workspace/job/pkg_final.zip
ssh -i ~/.ssh/id_ed25519 -p PORT root@IP 'cd /workspace/job && python3 -c "import zipfile; zipfile.ZipFile(\"pkg_final.zip\").extractall(\".\")"'
ssh -i ~/.ssh/id_ed25519 -p PORT root@IP 'cd /workspace/job && nohup bash box_run.sh BOX > box.log 2>&1 < /dev/null &'
```

The render runs in the background. Wait for `/workspace/job/DONE`, not a process name. A box can die while it is
working. Its missing frames can be repacked from `farm/missing_final.txt` after fetch.

If `scp` is unavailable, use `runpodctl send <file>` on the sending machine, then `runpodctl receive <code>` on the
other machine. Reverse the direction to bring a frames zip home.

## 5. Fetch, verify, and stop

```sh
python farm/fetch.py final renders/final --size 1920x1080
```

Fetch copies `frames_<box>.zip` over `scp`, checks every owed PNG and its dimensions, then records safe boxes in
`farm/safe_final.json`.

```text
box 3: 66 of 66 frames verified, 412 MB -> SAFE TO STOP box 3
box 5: 41 of 66 frames verified; missing or bad 25 -> do NOT stop
```

Stop a box as soon as fetch says `SAFE TO STOP`. The render zip is already local, and a running pod continues to bill.
Use the pod ID from `farm/pods_final.json` for a safe box:

```sh
python farm/runpod.py stop <pod-id>
```

Do not stop a box that still owes frames. Repack those frames and render them first. When all boxes are safe, you can
stop any remaining job pods with `python farm/runpod.py stop --job final`. List them afterward and confirm none is
running:

```sh
python farm/runpod.py list --job final
```

After confirming the files are safe locally, terminate the job to delete the pods and their disks:

```sh
python farm/runpod.py terminate --job final
```

`terminate --job` refuses unless fetch marked every pod safe. `--force` skips that check and can discard data.

## 6. Try the whole loop locally first

Create a throwaway project with one simple part and a minimal shot, then run:

```sh
python farm/pack.py dry --frames 1-4 --workers 2 --quality draft
mkdir -p farm/box_dry
python -c "import zipfile; zipfile.ZipFile('farm/pkg_dry.zip').extractall('farm/box_dry')"
cd farm/box_dry
WORK="$PWD" BLENDER="<path to Blender>" PY=python bash box_run.sh 1
WORK="$PWD" BLENDER="<path to Blender>" PY=python bash box_run.sh 2
cd ../..
python farm/fetch.py dry renders/dry --local-dir farm/box_dry
```

Set `BLENDER` to a local executable. That skips the Linux download. Fetch should verify all four frames and mark both
boxes safe. The same flow can run on the pods after the local dry run passes.

## Lessons that apply to every render farm

- Time one frame at the quality you will use.
- Zip code, not models.
- Make every frame depend on its frame number alone.
- Deal frames round-robin so each box gets a similar mix of work.
- Keep a dead box's share small enough to rerender.
- The first frame is slower because the scene builds and GPU kernels compile.
