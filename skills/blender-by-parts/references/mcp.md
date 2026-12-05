# MCP for Blender

## Connect

Open Blender 3.6 and open the 3D View sidebar with **N**. In the MCP tab, click **Connect**. Use `get_addon_status` and check that the addon is connected at `localhost:9876` before sending code.

## At each checkpoint

1. Send `live_load.py` with `execute_blender_code`. Set `ARGS` to the project folder, the part numbers (or `all`), and `mode: "build"`. Use `mode: "append"` and the blend file path to inspect `out/model.blend`.
2. Read the loader's object, triangle and bounds summary for each section.
3. Call `get_scene_info` to check the open scene.
4. Call `look` to inspect the viewport or camera.

For example, send `ARGS = {"project": r"C:\work\object", "parts": "10,20", "mode": "build"}` followed by `exec(open(r"C:\work\object\tools\live_load.py").read())`.

Run this sequence again after a builder change. `live_load.py` replaces only the matching `LIVE_*` collection. It never saves the open file.

## Rules

- Look up shader nodes by `node.type`, never by their display name.
- Read an enum from Blender before setting it. Do not hardcode a version-specific enum value.
- Keep one live Blender open at a time.
- Use the live Blender for loading and inspection. Builders stay headless through `tools/bl.py`, which runs builds in parallel and locks final GPU renders. Keep final renders headless or on RunPod.
- Never save over the owner's open `.blend` file.

## Troubleshooting

- **Connection refused:** make sure Blender is open, the MCP addon is enabled, and **Connect** is active in the sidebar. Check `get_addon_status` again. The default server is `localhost:9876`.
- **Addon outdated:** update the MCP for Blender addon, restart Blender, click **Connect**, then confirm the status. If the addon still reports an error, use its reported version and message to choose a compatible addon release.
