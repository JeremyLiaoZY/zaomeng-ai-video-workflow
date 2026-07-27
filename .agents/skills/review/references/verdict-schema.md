# Verdict Schema

Use this note when shaping review output into a form the workflow can route.

## Three Lines

Every review must answer:

- `stage_1`
- `stage_2`
- `compliance`

## Meaning

### Stage 1

Was it done correctly?

Check:

- completeness
- premise preservation
- dialogue preservation
- continuity
- real references

### Stage 2

Was it done well enough to follow and produce from?

Check:

- craft quality
- followability
- controllability
- production usefulness

### Compliance

Did it cross any hard line?

Check:

- text leakage
- fake media claims
- platform mismatch
- prohibited content

## Routing Rule

- if `stage_1` fails: stop and rework
- if `stage_2` fails: default to rework
- if `compliance` fails: hard stop
- even after AI review passes, wait for human approval before unlocking the next critical stage

