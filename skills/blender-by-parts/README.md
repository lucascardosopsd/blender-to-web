# Blender by parts

Build a detailed Blender model from a measured `parts.json` file. The lead plans the work and checks results but does not model. Builders own one part file each and run headless Blender builds.

## Requirements

- Blender 3.6 LTS or 5.x. Blender 3.6 is tested.
- Python 3.10 or newer. Pillow is optional for contact sheets; ffmpeg is useful for video references.
- MCP for Blender addon connected to the lead's open Blender at `localhost:9876`.
- OpenRouter is optional for images. Set `OPENROUTER_API_KEY`, or provide your own images.
- Final renders are local by default. RunPod is optional; set `RUNPOD_API_KEY` and review `references/farm.md` before using it.

## Start a project

Install both skills from the repository root with `python install.py`. Create a project from the repository root with:

```sh
python skills/blender-by-parts/scripts/new_project.py ./espresso --blender "C:/Program Files/Blender Foundation/Blender 3.6/blender.exe"
```

The command writes the selected executable to `blender_path.txt`. You can also create the project without `--blender` and write that file yourself.

## How it works

The lead turns owner-approved references into `parts.json`, checks the numbers and briefs one builder per section. Fresh inspectors check the fit and assembly. Builders run through `tools/bl.py`; the lead loads the current build into the open Blender with `tools/live_load.py`, then uses MCP's `get_scene_info` and `look` tools at review points.

Image generation is optional through `tools/gen_image.py`. It uses OpenRouter and reads the key from the environment. The owner can supply the images or continue from a written brief.

Final frames can render locally. For optional RunPod renders, review the estimate and `references/farm.md` before any rented GPU is used. The guide includes a local dry run.

Read [SKILL.md](SKILL.md) for the workflow, [references/mcp.md](references/mcp.md) for live inspection, [references/images.md](references/images.md) for optional image generation, and [references/parts-file.md](references/parts-file.md) for the data format.
