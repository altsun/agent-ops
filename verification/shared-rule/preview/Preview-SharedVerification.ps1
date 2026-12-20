#requires -Version 7.0
[CmdletBinding(PositionalBinding = $false)]
param(
    [Parameter(Mandatory)][string]$CatalogPath,
    [Parameter(Mandatory)][ValidatePattern('^[a-f0-9]{40}$')][string]$ExpectedCommit,
    [Parameter(Mandatory)][string[]]$ProjectPath,
    [Parameter(Mandatory)][string]$PythonExe,
    [switch]$IncludeDiff
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if (-not [IO.Path]::IsPathFullyQualified($PythonExe) -or
    -not (Test-Path -LiteralPath $PythonExe -PathType Leaf)) {
    throw 'PythonExe must be an absolute path to an existing trusted Python 3.12+ executable with Agent-Ops dependencies installed.'
}
# No uv/pip, shell command evaluation, git mutation, adoption or apply flag.
$helper = Join-Path $PSScriptRoot 'preview_shared_verification.py'
$arguments = @('-I', '-B', $helper, '--catalog', $CatalogPath, '--expected-commit', $ExpectedCommit)
if ($IncludeDiff) { $arguments += '--include-diff' }
$arguments += '--'
$arguments += $ProjectPath
# Script scope only; reserve explicit propagation for the Python exit contract.
$PSNativeCommandUseErrorActionPreference = $false
& $PythonExe @arguments
exit $LASTEXITCODE
