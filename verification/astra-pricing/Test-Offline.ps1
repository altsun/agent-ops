# Fixture-only. No credentials, API, hooks or global config changes.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Push-Location $root
try {
    $env:PYTHONPATH = Join-Path $root 'src'
    python -m pytest -q tests/test_preview_model_billing.py
    if ($LASTEXITCODE -ne 0) { throw 'PRICING_FIXTURE_FAILED' }
    python verification/astra-pricing/check_fixture_metadata.py
    if ($LASTEXITCODE -ne 0) { throw 'FIXTURE_METADATA_FAILED' }
    python verification/astra-pricing/check_formal.py
    if ($LASTEXITCODE -ne 0) { throw 'FORMAL_FIXTURE_FAILED' }
    python verification/astra-pricing/mutation_controls.py
    if ($LASTEXITCODE -ne 0) { throw 'BILLING_NEGATIVE_CASE_FAILED' }
    Write-Output 'FIXTURE_PASS_NOT_NATIVE'
} finally {
    Pop-Location
}
