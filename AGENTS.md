# Repository instructions

## Branch workflow

Work on the current development branch by default. Create a separate branch only
when there is a concrete reason, such as isolating concurrent work or a risky
experiment; do not create `codex/*` branches automatically.

## Local storage

Start Build Manager work with `build-manager start --project "Blue Hole" --preset "<preset>"`
or `build-manager run` without `--output`, so runs land in `tmp/build-manager/runs/`
where History finds them; an explicit `--output` must stay under that folder. Save
evidence from checks outside a Manager run in `tmp/evidence/<date>-<topic>/` and
throwaway files in `tmp/scratch/`. Prefer `tmp/evidence/` over new topic folders
in `test-results/` or `tmp/test-results/`; those stay declared so older evidence
remains listed.
Keep the `.keep` pins in `test-results/release/` and `tmp/test-results/checks/`.
