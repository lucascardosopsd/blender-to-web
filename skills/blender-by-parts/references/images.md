# Images

Image generation is optional. The gallery and flat views help with design and detail, but you can skip them and build from a written brief or your own drawings.

## Set the key

Set `OPENROUTER_API_KEY` in your shell. Do not put it in a project file.

PowerShell:

```powershell
$env:OPENROUTER_API_KEY = "your-key"
```

Bash:

```bash
export OPENROUTER_API_KEY="your-key"
```

## Choose a model

Any OpenRouter model that returns images can work. List models with `GET https://openrouter.ai/api/v1/models` and check `architecture.output_modalities` for `image`. Set the model with `OPENROUTER_IMAGE_MODEL` or `--model`. The default is `google/gemini-2.5-flash-image`.

## Generate the gallery

Put the eight prompts in `concepts/prompts.md`, one under each `## c1` through `## c8` heading. Then run:

```bash
python tools/gen_image.py --prompts-file concepts/prompts.md --out concepts --sheet
```

The script saves the images as `concepts/c1.png` through `concepts/c8.png` and makes `concepts/sheet.png` when Pillow is installed. A text file can also use one prompt per non-empty line.

## Generate flat views

Copy the picked concept to `views/hero.png`. Give it as a reference image for each view. For example:

```bash
python tools/gen_image.py --image views/hero.png --prompt "Make a flat-on orthographic front view of this object. Keep the whole object in frame, with a plain background and no perspective." --out views/front.png
```

Repeat with side, top, rear and close-up prompts, changing the output path for each image.

## Skip image generation

If you do not generate images, add your own concept images as `concepts/c1.png` through `concepts/c8.png` and your reference views under `views/`, or skip the gallery and continue from the written brief.

Image requests may cost money. Ask the owner before making them. The script prints usage or cost when OpenRouter returns it; the model's actual price may vary.
