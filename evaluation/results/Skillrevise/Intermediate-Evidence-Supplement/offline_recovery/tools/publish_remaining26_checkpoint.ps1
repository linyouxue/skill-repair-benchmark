$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath 'D:\project\skillrevise-handoff-experiments'
$publicationRepo = 'D:\project\skill-repair-benchmark-results'
$evidencePrefix = 'evaluation/results/Skillrevise/Intermediate-Evidence-Supplement'
$currentBranch = (& git -C $publicationRepo branch --show-current).Trim()
if ($currentBranch -ne 'codex/skillrevise-intermediate-evidence-20261215') { throw 'Unexpected publication branch; stopped.' }
foreach ($stagedPath in (& git -C $publicationRepo diff --cached --name-only)) {
    if (-not $stagedPath.StartsWith($evidencePrefix + '/')) { throw 'Unrelated staged changes; stopped.' }
}
& python -B scripts/validate_notice_completion.py
if ($LASTEXITCODE -ne 0) { throw 'Historical outcome/provenance validation failed.' }
& python -B scripts/validate_notice110_recovery_publication.py
if ($LASTEXITCODE -ne 0) { throw 'Original evidence registry validation failed.' }
& python -B scripts/validate_remaining26_new_evidence.py
if ($LASTEXITCODE -ne 0) { throw 'New reexecution/split artifact verification failed.' }
& python -B scripts/verify_trace_supplement.py
if ($LASTEXITCODE -ne 0) { throw 'Evidence hash refresh failed.' }
& python -B scripts/copy_supplement_long_paths.py
if ($LASTEXITCODE -ne 0) { throw 'Publication copy validation failed.' }
Copy-Item -LiteralPath 'results/Intermediate-Evidence-Supplement/SHA256SUMS.csv' -Destination ($publicationRepo + '/' + $evidencePrefix + '/SHA256SUMS.csv')
& git -C $publicationRepo add -- $evidencePrefix
if ($LASTEXITCODE -ne 0) { throw 'Scoped git stage failed.' }
& python -B scripts/verify_and_stage_supplement_manifest.py
if ($LASTEXITCODE -ne 0) { throw 'Git blob validation failed.' }
& git -C $publicationRepo diff --cached --quiet
if ($LASTEXITCODE -eq 1) {
    & git -C $publicationRepo commit -q -m 'Add independently verified outputs and quarantine remaining26 replay attempts'
    if ($LASTEXITCODE -ne 0) { throw 'Commit failed.' }
} elseif ($LASTEXITCODE -ne 0) { throw 'Could not inspect staged delta.' }
$headCommit = (& git -C $publicationRepo rev-parse HEAD).Trim()
& wsl -d Ubuntu --cd /home/eraser/skillrevise-handoff-experiments -- .venv/bin/python -B /mnt/d/project/skillrevise-handoff-experiments/scripts/push_trace_supplement_delta.py $headCommit
if ($LASTEXITCODE -ne 0) { throw 'Remote push not verified; local commit preserved.' }
$headCommit
