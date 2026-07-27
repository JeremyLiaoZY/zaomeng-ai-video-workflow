---
name: scene-design
description: Use when creating location assets, scene reference prompts, nine-grid scene boards, spatial continuity anchors, lighting states, entrances, exits, and reusable set references.
---

# scene-design

Use this skill when the user needs location assets, scene reference prompts, spatial continuity, a reusable set, or when a shot cannot be staged because the room, street, court, battlefield, studio, vehicle, or fantasy space is unclear.

## Purpose

Create scene assets that give later shots stable space, entrances, exits, light direction, scale, and camera anchors.

## Asset Types

- clean master location image
- wide spatial master / full-set panorama
- camera coverage board with named camera stations
- location nine-grid board
- scene state variant
- entrance/exit view
- reverse angle view
- key prop corner
- project-level overhead blocking map in readable text plus structured relative coordinates
- lighting and color state
- mood/styleframe version when needed

## Scene Asset Principles

- A scene asset is a reusable set reference, not a final dramatic frame.
- Keep base scene clean enough for later actions to happen inside it.
- Put heavy atmosphere, rain, smoke, battle chaos, explosion, or glamour bloom into a separate styleframe when it would obscure spatial information.
- A reusable scene should normally ship as a pair: one standalone master scene image and one nine-grid scene board. The master image locks the mother frame and overall space. The nine-grid locks entrances, reverses, action zones, light logic, and camera-safe continuity.
- The standalone master must be story-serving, not a generic architecture survey or mood image. Before prompting it, extract the approved entry path, exit/retreat path, confrontation or action zone, reveal direction, important prop/state-change area, and the spatial relation the audience must understand. Compose the wide master so those duties are visible and usable.
- Keep the base master's imaging optically clean: transparent air, readable blacks, controlled highlights, neutral material separation, and no unexplained full-frame gray/yellow/green cast. Age, rain, dirt, mold, grain, haze, bloom, or grease may appear only where the story and material state justify them; do not make the whole image dirty to signal genre.
- When a scene will support multiple shot sizes or angle changes, the production-stable package must separate spatial coverage from camera coverage:
  - a wide spatial master locks the whole set, scale, entrance, action path, and left/right relationships
  - a camera coverage board locks genuinely different camera stations, heights, directions, focal feels, and intended shot uses
- Grid count is not the goal. Four, six, or nine cells are valid only when each cell has a distinct camera responsibility. Repeated crops from one mother angle do not count as camera coverage.

## Required Scene Anchors

Capture:

- place name
- time of day
- weather or air state
- main entrance
- exit direction
- foreground / midground / background
- main action zone
- important furniture, windows, doors, stairs, vehicles, weapons, screens, altars, beds, desks, or counters
- light source direction
- camera-safe axis
- left/right relationship for continuing shots

## Outputs

Write prompts or cards into:

- `01_assets/locations/`
- `01_assets/locations/loc_XXX_master.md`
- `01_assets/locations/loc_XXX_nine_grid.md`
- `01_assets/locations/loc_XXX_blocking_map.json` when recurring character, crowd, entrance, aisle, axis, or movement geography must remain stable
- `01_assets/styleframes/` when atmosphere is separate
- `01_assets/reference-index.md`
- `01_assets/asset_library_manifest.json`

## Rules

- From the second shot onward, do not rebuild the scene from scratch unless the story actually changes location.
- If the scene includes mirrors, screens, water, glass, fire, smoke, crowd, vehicles, or fight geography, write their physical behavior clearly.
- If a scene is used for many shots, make one master asset and several angle assets rather than re-describing the room each time.
- Assign stable camera IDs such as `CAM-A` through `CAM-F`. Storyboards and composition keyframes must cite a camera ID instead of saying only "reference the scene".
- Treat the spatial master and camera coverage board as image-composition controls for standalone images, storyboards, composition keyframes, and first/last frames. Do not turn them into invented `@图片N` references in the formal Seedance body.
- Every image-composition task using a scene must bind four fields explicitly: scene asset ID, camera ID, shot size or focal feel, and intended narrative use. Do not ask the image model to infer the camera cell from a generic scene reference.
- The spatial master must record `story_function`, `entry_path`, `exit_or_retreat_path`, `primary_action_zone`, `reveal_direction`, and `state_change_areas`. If a field is irrelevant, state why; do not leave the image's dramatic job implicit.
- Camera coverage and blocking references must derive from the approved spatial master. A blocking board with people cannot replace the unobstructed master, and a set of inconsistent beautiful angles cannot replace one stable space.
- A reusable blocking map must contain both a human-readable top-down `text_diagram` and machine-readable zones, anchors, subjects, paths, no-cross zones, axis notes, revision, and approval evidence. Relative coordinates express layout relationships; they do not claim measured physical accuracy.
- Keep world direction separate from screen direction. The blocking map may say north/south or entrance/platform, but every shot must separately declare the resulting screen-left/screen-right mapping after the camera station is chosen.
- Use stable subject, zone, anchor, and path IDs. Group formations must record count and arrangement rather than expanding a crowd into invented named people.
- Put the blocking map at the start of `【AI导演分析｜导演讲戏】` for scenes where spatial relations materially affect the shot. Ask for human confirmation before treating a draft or revised map as authoritative.
- `draft` and `review` maps are discussion artifacts only. Do not compile them into approved keyframes or final video prompts. An `approved` or `locked` map must point to human approval of the same revision.
- Do not paste internal JSON or the ASCII diagram into the formal Seedance prompt by default. Compile only the current shot's visible natural-language positions, facing, paths, occlusion, and end state.
- For every camera cell, state camera position, facing direction, height, shot size or focal feel, visible spatial anchors, and intended narrative use.
- A camera coverage board must visibly change at least camera position and facing direction between adjacent cells. Changing only crop, subject scale, or lens while keeping the same station is insufficient.
- Do not force every reference cell into the final delivery aspect ratio. Use a wide 16:9 spatial master when it reveals the set better, then design 9:16-safe crops inside the camera coverage board.
- Before approving a scene board, compare the cells for real parallax: foreground/background overlap, wall visibility, door/window relationship, and axis direction must change as specified.
- If story events remove, break, open, close, stain, flood, burn, or rearrange objects in the set, create a scene state variant instead of pretending the original room stayed unchanged.
- For vertical video, specify which background details should survive in 9:16 center framing.

Use these local references when needed:

- `references/image-prompt-principles.md`
- `references/cinematic-language-table.md`
- `templates/scene-reference-template.md`
- `templates/asset_library/location_camera_coverage.template.md`
- `examples/scene-gold.md`

## Handoff

Register each location as `@scene-001`, `@scene-002`, etc.
For reusable scenes, create both a `master` card and a `nine_grid` card before claiming the scene is production-stable.
When blocking is materially important, also register the matching approved
`blocking_map_id` and revision in the location manifest and downstream `SHOT_IR`.
Add important angle variants when needed, such as `@scene-001-a_reverse` or `@scene-001-b_doorway`.
