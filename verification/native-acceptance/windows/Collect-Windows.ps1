# Read-only native acceptance collector. No hook/task registration, sync or reboot.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$SuiteRoot,
    [Parameter(Mandatory)][ValidateSet('cli','vscode')][string]$Surface,
    [Parameter(Mandatory)][ValidateSet('reboot','logon')][string]$Recovery,
    [Parameter(Mandatory)][ValidateSet('plan','baseline','attempt1','attempt2','backlog','offline_after','committed_unacked','recovered','settled','cleanup')][string]$Phase,
    [Parameter(Mandatory)][string]$CodexExe,
    [string]$CodeExe,
    [string]$ExtensionManifest,
    [Parameter(Mandatory)][string]$Database,
    [Parameter(Mandatory)][string]$PgUser,
    [ValidateRange(1,65535)][int]$PgPort = 5432,
    [string]$Observation,
    [string]$OperatorReview,
    [Parameter(Mandatory)][switch]$ConfirmIsolated
)
$ErrorActionPreference = 'Stop'
try {
    if (-not $ConfirmIsolated -or $env:OS -ne 'Windows_NT') { throw 'isolation_required' }
    $repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
    $python = Join-Path $repo '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw 'preinstalled_python_required' }
    $argv = @((Join-Path $PSScriptRoot 'collect.py'), '--repo', $repo, '--suite-root', $SuiteRoot,
        '--surface', $Surface, '--recovery', $Recovery, '--phase', $Phase, '--codex-exe', $CodexExe,
        '--database', $Database, '--pg-user', $PgUser, '--pg-port', "$PgPort", '--confirm-isolated')
    if ($CodeExe) { $argv += @('--code-exe', $CodeExe) }
    if ($ExtensionManifest) { $argv += @('--extension-manifest', $ExtensionManifest) }
    if ($Observation) { $argv += @('--observation', $Observation) }
    if ($OperatorReview) { $argv += @('--operator-review', $OperatorReview) }
    & $python @argv
    exit $LASTEXITCODE
} catch { [Console]::Error.WriteLine('BLOCKED: isolated collector prerequisites not met'); exit 1 }
