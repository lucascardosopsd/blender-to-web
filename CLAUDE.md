# blender-to-web project rules

## Subagents

- In this project, always run subagents on Opus 5.5 at high effort (`model: "opus"`, `effort: "high"`). Never use Haiku: it cannot handle the modelling work (an ears builder followed the numbers but missed the look).
- This overrides the global rule that subagents run on Haiku. The other global subagent rules still apply (start each prompt asking for the `caveman:caveman` skill).
- It covers both skills (blender-by-parts and blender-to-web): builders, inspectors, judges and any other subagent.
