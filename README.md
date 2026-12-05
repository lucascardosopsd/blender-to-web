# Blender workflows

This repository contains two skills:

- [blender-by-parts](skills/blender-by-parts/README.md) builds a Blender model from measured parts. Builders run Blender headless; the lead inspects the open scene through MCP.
- [blender-to-web](skills/blender-to-web/README.md) prepares a Blender model for an interactive web page and checks the exported model against the source.

## Install

From the repository root:

```sh
python install.py
```

Use `python install.py --codex` for Codex, or `python install.py --skills-dir PATH` for another skills folder. For the web tools, run `npm install` in `skills/blender-to-web/scripts`.
Python 3.10 or newer is needed for the scripts; the web tools also need Node.js 20 or newer.

## Setup

- Use Blender 3.6 LTS or 5.x. To pin Blender for a new project, run `python skills/blender-by-parts/scripts/new_project.py ./project --blender "C:/Program Files/Blender Foundation/Blender 3.6/blender.exe"`. You can also write the path into the project's `blender_path.txt`.
- Install and enable the MCP for Blender addon. Open Blender, connect from its sidebar, and check that the addon listens on `localhost:9876`. The lead uses MCP to inspect scenes; builders use headless scripts.
- Image generation is optional. Set `OPENROUTER_API_KEY` to use `tools/gen_image.py` in a blender-by-parts project, or provide your own images.
- Final renders can run locally. RunPod is optional; set `RUNPOD_API_KEY`, review the estimate, and get approval before renting GPUs.

## First prompts

Start with the model:

```text
Use the blender-by-parts skill.

Build: an original espresso machine in brushed steel, about 40 cm tall, on a workshop bench.
It is for: a 10-second turntable film.
Level of finish: product-photo quality, no reference.
Project folder: ./espresso
Blender: use the path in blender_path.txt

You are the lead. You do not model. Stop at the concept images, flat views and parts-file summary,
first real part previews, each blind round, and the final render estimate. Use OpenRouter only if I
approve; otherwise use images I supply. Render locally unless I approve optional RunPod rendering.
Inspect the open Blender through MCP at live checkpoints. Do not publish or spend without my approval.
```

Then prepare the model for a page:

```text
Use the blender-to-web skill.

Model: ./espresso/out/model.blend
Page: a launch page for a fictional coffee company. Visitors should watch the film, then explore the machine.

Measure the model by section, then show three page mockups and wait for my pick. Prepare the web model,
compare it with the Blender source from matching views, and tell me what is lost before building the page.
OpenRouter image generation is optional. Keep rendering local unless I approve optional RunPod use.
Do not publish or use paid services without my approval.
```

## Limits

On Windows, the build and web-export workflows were checked with Blender 3.6.9 and 5.3.0. The MCP addon connection was unavailable during those checks. OpenRouter was tested with mocked responses only; no live image request was made. The RunPod local dry run passed, and the helper (REST v2) was tested against a mocked API only; no pod was created. Browser performance depends on the target device and has not been established for every GPU or phone.

## MIT licence

The authored skills and scripts are under the [MIT licence](LICENSE). Keep the licence notice with copies and changes.
