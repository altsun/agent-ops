# Fixture-only harness. No network, hook installation, registry or task changes.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Push-Location $root
try {
    $env:PYTHONPATH = Join-Path $root 'src'
    python -m pytest -q tests/test_otlp_preview.py tests/test_codex_plugin_preview.py
    if ($LASTEXITCODE -ne 0) { throw 'OFFLINE_FIXTURE_FAILED' }
    python verification/codex-plugin-otel/check_formal.py
    if ($LASTEXITCODE -ne 0) { throw 'FORMAL_FIXTURE_FAILED' }
    python verification/codex-plugin-otel/mutation_controls.py
    if ($LASTEXITCODE -ne 0) { throw 'MUTANTS_NOT_REJECTED' }
    python verification/codex-plugin-otel/check_native_mapping.py
    if ($LASTEXITCODE -ne 0) { throw 'NATIVE_MAPPING_FIXTURE_FAILED' }
    python verification/codex-plugin-otel/check_authoritative_source.py
    if ($LASTEXITCODE -ne 0) { throw 'AUTHORITATIVE_SOURCE_FIXTURE_FAILED' }
    Write-Output 'FIXTURE_PASS_NOT_NATIVE'
} finally {
    Pop-Location
}
