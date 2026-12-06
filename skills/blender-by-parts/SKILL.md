---
name: blender-by-parts
description: Build a detailed 3D object in headless Blender from a file of numbers, with a team of agents - a lead that never models, one builder per section each owning one Python file, fresh inspectors who check the numbers, and fresh blind judges who compare the result with a reference. Covers design images, flat views, the parts file, the look pass, the build, the assembly check, blind judging and optional local or RunPod final renders. Use for a substantial Blender object, film or turntable. Not for a quick single object or for taking a finished model to a web page (that is blender-to-web).
---

# Blender by parts

Nobody models anything by hand. You write down what the object is, in numbers, and a team of agents builds it in Blender from that file. Every step is a checkpoint where a mistake is cheap: first in a picture, then in a file of numbers, long before a render.

Three rules carry the whole method:

1. **The parts file is the source of truth.** Where a picture or a brief disagrees with `parts.json`, the file wins.
2. **The lead never models.** It writes the file, the rules and the briefs, runs the checks and reads the numbers.
3. **Nobody marks their own work.** Builders report facts. Fresh agents who built nothing check and judge.

You are the lead when you run this skill.

## What you need

- Blender 3.6 LTS or 5.x, run headless for builds. Blender 3.6 is tested. Python 3.10 or newer; Pillow is optional for image sheets. ffmpeg if the reference is a video.
- MCP for Blender addon, connected to the owner's open Blender on `localhost:9876`. The lead uses MCP for live inspection; builders stay headless through `tools/bl.py`.
- Optional image generation through OpenRouter with `OPENROUTER_API_KEY` and `tools/gen_image.py`. The owner can provide images instead or continue from a written brief.
- Subagents: one per section builder, and fresh ones for every inspection. Run the lead and every subagent (builders, inspectors, judges) on Opus 5.5 at high effort (`model: "opus"`, `effort: "high"`). Do not use Haiku or other small models: they follow the numbers but miss the look.
- Blender know-how for the installed version, if you have a skill pack for it: point builders at it. This skill is the method, not a Blender manual.
- Final renders are optional. Render locally or use RunPod after reviewing `references/farm.md` and getting the owner's approval.

## Ask the owner first

What is the object, and what is it for (a still, a turntable, a film of how many seconds, a web model)? Is there a reference for the **level of finish**: an image or clip of the quality they want? It is used for finish and mood only, its design is never copied, and if it is someone else's work it never leaves this machine. Ask whether OpenRouter image generation or rented rendering is allowed and set a dollar limit, or use owner-supplied images and local renders. Then show the checkpoints in `prompts/lead.md`.

## The project folder

```
python <skill>/scripts/new_project.py <project folder> [--blender PATH]
```

| Path | What |
|---|---|
| `parts.json`, `shot.json` | the numbers; the shot's size, length and timing curves |
| `kit.py`, `build.py` | shared helpers and the build runner. Read both docstrings. Builders never edit them |
| `parts/NN_name.py` | one file per section, `build(ctx)` inside. 00-09 stand-ins, 10-79 the object, 80-99 set and shot |
| `tools/bl.py` | runs Blender, one render at a time (a lock), log to a file |
| `tools/envelope_check.py`, `tools/assembly_check.py` | the checks by numbers, before and after the build |
| `tools/blind_sheet.py` | the blind A/B sheets |
| `tools/live_load.py` | load project parts or a saved blend into a separate collection in the open Blender through MCP |
| `tools/gen_image.py` | optional OpenRouter image generation |
| `farm/` | local dry-run tools and optional RunPod render workflow |
| `RULES.md`, `SCORE.md` | the builders' rules; how a pass is decided. Fill both in |
| `concepts/ views/ refs/ briefs/ previews/ renders/ review/ logs/ out/` | what their names say |
| `BUILD-LOG.md` | you keep it: every step, prompt, score and spend, with clock times from `date` |

**Pin Blender first.** Pass `--blender PATH` when creating the project, or write the full path in `blender_path.txt`, so every builder uses the same one. `tools/bl.py` prints the Blender version it is using. The lead connects to the open Blender through the MCP addon for live inspection; builders never use that session to build.

## The steps

### 1. Concept direction
If images help, make eight concept images of the same idea, camera, light and level of detail, **one big idea changed per image**. Use OpenRouter through `tools/gen_image.py` only when the owner approves; otherwise use images they provide or continue from the brief. Save generated images as `concepts/c1.png` through `c8.png` and show a contact sheet. Recommend the direction that is **easiest to build from measurable parts** (beams, tubes, plates and rings measure well; flowing organic skin does not) and say why. The owner picks.

> Make 8 photoreal concept images of [an original, fictional object] [in its setting]. Keep the camera, light and level of detail the same in all eight. Change one big idea per image. No text, no logos. Then tell me which one is easiest to build from measurable parts, and why.

**Live Blender via MCP:** confirm `get_addon_status` before the first scene checkpoint. This step is judged from the concept images or supplied references.

### 2. Flat views
Use owner-supplied drawings or generate front, side, top and rear views plus close-ups of busy areas. Ask for orthographic, flat-on views with no perspective, the whole object in frame, a plain background and the same scale. Save them under `views/`. They guide design and detail; they will not agree exactly, which is why step 3 exists. The owner reviews the views and the parts-file summary before builders start.

**Live Blender via MCP:** at this checkpoint call `get_addon_status`, `get_scene_info` and `look`. When a project build exists, use `tools/live_load.py` first.

### 3. The parts file
Write `parts.json`: overall size, stations along the main axis, one entry per section with an **envelope** it must stay inside, its items with positions, sizes, counts and angles, what it attaches to, and an **interfaces** block giving the numbers where sections meet and who builds what. Format and how to turn pictures into numbers: `references/parts-file.md`. Then run `python tools/envelope_check.py`.

### 4. The parts inspector (before any building)
Start one fresh agent with `prompts/parts-inspector.md`. It checks the file by arithmetic: fit, clashes, contact, whether each shape can exist, moving parts at their extremes. Copy the file to `review/parts-v1.json` first, then fix it with the inspector's numbers and add a `"version"` line saying what changed. If the fixes were large, a second fresh inspector checks the new file. **Do not start a builder on an unchecked file.**

### 5. Rules and the pass rule
Fill in `RULES.md` (the object, how close the camera gets, the names parts rely on) and `SCORE.md` (the bar, the feel paragraph, Check A, the blind check and its pass rule). The pass rule is written now and not adjusted to fit a result. Add project materials and close-up views in `parts.json` if needed.

### 6. The look pass, on a stand-in (if there is a shot)
Before any detail: one builder gets the stand-in (`parts/05_standin.py` builds every section as a plain solid from its envelope), the set, the light and the camera standing, and renders two or three moments at draft quality. You and one fresh inspector agree the mood is there. Light and colour are fixed first; everything else is judged under them. Brief: end of `prompts/builder.md`.

```
python tools/bl.py --log logs/look1.log -- --mode shot --parts 05,80,90 --frames 1,24,48 --quality draft --out renders/look1
```
(05 is the stand-in, 80 the set if there is one, 90 the shot. A prefix that matches no file is skipped.)

**Live Blender via MCP:** load the stand-in or saved scene with `tools/live_load.py`, then call `get_scene_info` and `look` before asking the owner to judge the mood.

### 7. Build: one builder per section, all at once
Write one brief per section (`prompts/builder.md`: must-haves with numbers, what to keep clear of, what to report) and start every section builder in the same message, each a fresh agent with the fixed builder prompt. Each owns exactly one file, previews through `tools/bl.py` (close-ups with `--focus x,y,z --zoom N`), looks at every preview, gets three fix rounds, and reports facts. While they work, look at previews as they land and send the owner the first real ones.

**Live Blender via MCP:** use `tools/live_load.py` to load the current parts into a separate collection, then call `get_scene_info` and `look` before showing the owner the first real previews.

### 8. Assembly check by numbers
```
python tools/bl.py --log logs/assembly.log --extra tools/assembly_check.py -- --views none
```
Read every line: sections outside their envelope, overlaps between sections that do not attach, open attachments, floating objects. Send each problem to the builder who owns that file, with the number. For rigs add `POSES="t1,t2"`. Then a fresh **build inspector** runs Check A from `SCORE.md` (end of `prompts/blind-judge.md`). Useful passes for the owner and the record: `--clay`, `--wire`, `--colors object`, `--turntable 96`, `--save out/model.blend`.

### 9. Blind rounds
Render draft frames of the whole shot, make the sheets, start two fresh judges with `prompts/blind-judge.md`, apply the pass rule exactly as written.
```
python tools/blind_sheet.py --ours renders/round1 --theirs refs/reference.mp4 --name round1 --times 2,5,8 --strip 4.0:5.5:2 --whole 4
```
A fail gives you each judge's three most damaging things: those are the next briefs, to the builders who own those files, then a new round with new judges. **With no reference**, run `blind_sheet.py` without `--theirs` (sheets of your frames alone, no A or B). The judges are still fresh and still get only those files; drop the "which is the professional's" lines from the prompt, keep the overall score, the three weakest things, the criteria, the second-by-second read and the mistakes, and make the pass rule a score floor you wrote in `SCORE.md` before round 1 (such as both judges scoring 7 or more overall and no criterion under 6). If scores stall for two rounds, change the approach, not the bar.

**Live Blender via MCP:** after each round, load the current built model with `tools/live_load.py` and inspect it with `get_scene_info` and `look` before showing the owner the sheets.

### 10. Final frames
Time one frame at final quality and run `farm/estimate.py`. Show the owner the estimate before spending. Render locally (`--frames 1-N --quality final --skip-done`) or, optionally, use RunPod after approval: pack the code, render the assigned frames, verify each box's frames, then stop that box. Details and the local dry run are in `references/farm.md`. After the final render, run Check A and the blind check once more on the result.

**Live Blender via MCP:** load `out/model.blend` with `tools/live_load.py`, call `get_scene_info` and `look`, and show the owner the render estimate before any rented render.

### 11. Hand over
Write the owner a short note: what passed and what did not, with the numbers; the flaws you know about; what only they can judge (how it plays, how it sounds); what was spent; what you would do next. A pass means "ready to show you". Their eyes are the last word.

**Live Blender via MCP:** leave the final scene available for the owner to inspect with `get_scene_info` and `look`.

## Rules that hold throughout

- Builders write one file. You do not fix their files; you send the number back.
- Every agent that checks or judges is fresh, and is never told what an earlier one said.
- Nothing is spent without the owner's yes for that spend. Nothing is published, posted or pushed.
- The reference sets the level of finish. The design is your own. If the reference is someone else's work it stays on this machine and out of every package and output; name the artist when you show the result.
- Every frame is a function of the frame number, so any frame renders on any machine.
- Log as you go. Report failures as plainly as passes.

## Where to read more

- `references/parts-file.md`: the file format, interfaces, and arithmetic checks
- `references/mcp.md`: connecting and inspecting a live Blender scene
- `references/images.md`: optional OpenRouter generation or owner-supplied images
- `references/farm.md`: optional RunPod rendering and local dry run
- `references/lessons.md`: lessons from earlier build runs
- `prompts/`: the lead, a builder and a section brief, the parts inspector, the blind judge and the build inspector
