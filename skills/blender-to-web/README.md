# Blender to Web

Prepare a Blender model for an interactive web page. The skill measures the source, reduces only what the page cannot show, bakes supported materials, exports section nodes, and checks a fresh import against the original.

## Requirements

- Blender 3.6 LTS or 5.x. Blender 3.6 is tested.
- Node.js 20 or newer for the glTF tools, and Python 3.10 or newer.
- ffmpeg when the page uses a rendered film.

Install the skills from the repository root:

```sh
python install.py
cd skills/blender-to-web/scripts
npm install
```

## Workflow

Start by defining the page's purpose, the model sections, device targets, and the interaction. Write `web.json` from the provided `web.example.json` config template before builders start. Measure the source with `scripts/measure_sections.py`, prepare the GLB with `scripts/build_web_glb.py`, then run `scripts/finish.py` to compress, create a manifest, and verify a fresh import.

Use a light, purpose-built asset when it suits the page, or follow the detailed-model path in [references/heavy-model.md](references/heavy-model.md). Browser behavior and lighting need their own implementation; Blender simulations, node materials and render lighting do not transfer automatically.

See [SKILL.md](SKILL.md) for the full checklist and [references/page-patterns.md](references/page-patterns.md) for page structure and interaction patterns. Publishing and paid services require separate owner approval.
