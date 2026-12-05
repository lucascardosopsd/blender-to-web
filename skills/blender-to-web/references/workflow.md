# Workflow and decisions

## Choose the output before modelling

| Desired behaviour | Blender's job | The browser's job |
| --- | --- | --- |
| Cursor-facing object | Finished geometry and material roles | Pointer mapping and damped orientation |
| Repeated tiles, petals or plates | Shared mesh, stable part IDs, rest transforms | Instanced transforms and bounded springs |
| Robot arm or face | Separate rigid joints or skin, rig and constraints as needed | Joint limits, target tracking, optional IK; rebuild Blender constraints that do not export |
| Fur or soft surface | Groom or rest shape and reduced guide data | Guide solver and vertex deformation; collisions only if implemented |
| Fixed cinematic motion | Bake and export supported transforms, or render video | Playback or scrubbing; no claim of live physical response |
| **A heavy, detailed model that must look like its film** | Measure, cut what cannot be seen, bake the materials, name the sections ([heavy-model.md](heavy-model.md)) | Deliberate lighting, view modes, teardown; film for what cannot be live (fire, haze, bounce light) |

Choose a browser representation that matches the asset: shared geometry for repeated parts, a rig for articulated parts, and a purpose-built solver only when soft motion is required. Each route needs its own implementation and proof.

## Build sequence

1. Define a visible contract: what the page is for, silhouette, material roles, room for copy, camera, motion at rest, hover, click and drag behaviour, what phones get. Resolve composition early with mockups or a grey stand-in. Write it down as `web.json`.
2. Create a deterministic Blender scene. Refine silhouette first, then bevels, normals, surface detail and lighting. Keep the build script and the .blend together.
3. **If the model is heavy, measure it section by section before deciding anything** (`scripts/measure_sections.py`).
4. Export the data the runtime needs. Preserve mesh sharing and object identifiers; do not bake dense animated geometry when a smaller browser representation will do.
5. Fresh-import the GLB. Compare mesh, part, triangle and material counts and finite transforms; inspect several views. Export seam splits are not automatically bad topology: analyse welded geometry before concluding the source is broken.
6. Rebuild the rendering deliberately. Set colour space, tone mapping, exposure, environment and material overrides. Compare browser screenshots with Blender renders at the same camera and viewport.
7. Implement interactions in a separate layer, keeping rest poses immutable. Test gesture separation and return to rest before tuning dramatic motion. Add low-cost ambient movement only after interaction is stable.
8. Integrate the page. Set bounds and camera for the actual hero size. Use one scene and one canvas through the scroll where practical. Text should visibly progress with the scroll.
9. Verify at representative viewports, graphics failure, reduced motion and pause. Record the measured environment, not just a claim that it is smooth. Keep a small before and after capture set for corrections.

## Tool choice

Deterministic Blender Python is the source of truth. Background command-line runs give reproducible builds, exports and renders. The lead can inspect an open scene through MCP for Blender; builds remain headless. Discover available tools rather than claiming a capability that has not been checked.

Scripts support Blender 3.6 LTS and 5.x and pick an available GPU backend or fall back to the CPU. Node runs the glTF tools; Three.js and fonts should be bundled locally with their licence notices, with no CDN at runtime.

## Lessons that hold across projects

- An image warped by cursor position does not become a turning 3D head. Use geometry or a frame sequence on purpose, and describe the difference.
- glTF moves supported scene data; it does not ship Blender hair dynamics, node graphs, drivers or all constraints.
- Preserve repeated mesh sharing. The source object count is not the draw-call count you want.
- Shared geometry and instancing can reduce repeated browser work without changing the authored parts.
- Click, drag and brushing are different gestures. Avoid accidental toggles after dragging.
- The high-quality still and the real-time material differ; inspect the browser rather than trusting the Blender render.
- A pinned object works better when text travels upward with native scroll instead of only crossfading.
- Saved scripts and asset contracts are more reproducible than a chat transcript.
- Triangles alone do not carry a look. Baked materials plus enough triangles to keep the small hardware do.
- To make a section look exactly like Blender, show Blender frames. Keep live 3D for the part people drag and click.
- Ask what the page is for before choosing a technique.
