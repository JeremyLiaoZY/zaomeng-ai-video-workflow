# Zaomeng Workbench Design Contract

## Contents

1. Product character
2. Surface responsibilities
3. Visual and interaction language
4. Three-dial starting points
5. Anti-patterns
6. Verification checklist

## Product Character

The workbench is a Chinese-first audiovisual production cockpit. It should feel
focused, cinematic, and technically trustworthy without becoming a dark generic
admin dashboard. Teal is the primary action/state accent; amber communicates
attention or pending review; restrained red communicates rejection or danger.
Atmospheric backgrounds may establish tone, but operational text and media remain
clear.

The interface serves users who may not know filmmaking, prompting, or provider
terminology. The system should expose the next useful decision, not demand that the
user understand packet names or internal schemas.

## Surface Responsibilities

### Creation Page

The Jimeng-style creation page is a fast, non-canvas entry point. Keep the central
composer visually quiet and let these controls remain immediately understandable:

- creation type: Agent, image, video, and only genuinely configured extensions;
- model: GPT Image 2 for images and Seedance 2.0 for video by default;
- real references with visible order and `@` binding;
- ratio, duration, resolution, and reference mode;
- project context and the destination of the resulting prompt/task;
- truthful action state: compile, ready to submit, manually exported, or really
  submitted.

Do not expose unsupported music, voice, digital-human, or motion-copy actions as
working features. Disabled entries may explain the missing configuration.

### Production Canvas

The canvas is a spatial map of real project stages, assets, shots, references, and
video tasks. It is not the primary generation composer and must not invent nodes to
make the graph look full. Preserve the existing single-click in-workbench view and
double-click standalone `/canvas` behavior unless the user changes that decision.

### Core Workbench

The overview, script, characters, asset tasks, asset library, candidate generation,
keyframes, video tasks, media library, and review views remain the authoritative
project surfaces. The creation page and canvas link into these sources rather than
maintaining duplicate data.

## Visual And Interaction Language

- Prefer one dominant work area with contextual side panels. Do not show an
  inspector when it has nothing actionable to inspect.
- Keep navigation narrow but readable. Long labels and IDs wrap or truncate with a
  discoverable full value; they must not collapse into one-character columns.
- Use borders, tonal layers, and alignment before heavy shadows or excessive cards.
- Maintain a clear primary action, secondary actions, state, and cost boundary.
- Use purposeful entry motion and state transitions only. Respect
  `prefers-reduced-motion` whenever animation is introduced.
- Preserve visible keyboard focus and logical tab order.
- Use `object-fit: contain` for video thumbnails, fullscreen viewers, and vertical
  source inspection. Image cover crops require an intentional thumbnail role.
- Test Chinese labels, filenames, project names, prompts, and asset IDs at realistic
  lengths.

## Three-Dial Starting Points

These are starting points, not global defaults:

| Surface | VARIANCE | MOTION | DENSITY | Reason |
| --- | ---: | ---: | ---: | --- |
| Jimeng-style creation page | 2 | 1 | 2 | Familiar entry, low friction, quiet composer |
| Production canvas | 3 | 2 | 4 | Spatial exploration with dense real relations |
| Overview | 2 | 1 | 3 | Clear next actions without dashboard clutter |
| Script and shot table | 1 | 1 | 5 | Reading, comparison, and production precision |
| Asset library | 2 | 1 | 4 | Visual browsing plus exact identity/status data |
| Review | 1 | 2 | 4 | Evidence, failure location, decision, and repair |

Raise or lower a dial only when the user job justifies it. A higher value is not a
higher quality score.

## Anti-Patterns

- Rebuilding every view as nested cards.
- Using a decorative hero area where the user needs an immediate production action.
- Copying reference-product branding or proprietary layout details.
- Changing the visual language on one route without token or hierarchy consistency.
- Hiding project, episode, asset, cost, review, or provider state to make a cleaner
  screenshot.
- Filling empty areas with fake jobs, fake media, fake performance data, or invented
  provider results.
- Cropping vertical video to fill a horizontal viewer.
- Adding many small hover animations while omitting loading, failure, focus, and
  reduced-motion states.
- Using ambiguous labels such as “生成” when the actual action only compiles a
  prompt or prepares a manual handoff.
- Treating desktop width as unlimited or solving overflow by making sidebars wider.

## Verification Checklist

### Behavior

- The requested click, double-click, keyboard, drag, zoom, upload, and selection
  behavior works in the browser.
- The interface reads and writes the existing project truth source.
- Unsupported provider actions do not claim success.
- Project switches clear temporary selection and do not leak another project's data.

### Visual

- Attention reaches the primary task before chrome and decoration.
- Typography and spacing show hierarchy at normal laptop viewing distance.
- The interface does not look like a generic AI-generated SaaS template.
- Empty, loading, pending, rejected, approved, and error states remain distinct.

### Responsive And Media

- Check at approximately 1440, 1100, 820, and 390 CSS pixels when relevant.
- Long Chinese text and asset IDs remain usable.
- Vertical videos remain fully visible in thumbnails and fullscreen viewers.
- Image crops, safe areas, and zoom behavior match the asset's purpose.

### Accessibility And Motion

- All actionable controls are keyboard reachable and show focus.
- Text and state colors remain legible against the actual background.
- Motion has a functional reason and offers reduced-motion behavior.
- Buttons and status text describe the real action and result.
