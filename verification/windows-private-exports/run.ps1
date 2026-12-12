param(
    [Parameter(Mandatory=$true)][string]$Python,
    [string]$Node = 'node',
    [string]$Parent = $env:LOCALAPPDATA
)
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'NATIVE_NOT_RUN: Windows required' }
$pythonExe = (Get-Item -LiteralPath $Python).FullName
$nodeExe = (Get-Command $Node -CommandType Application | Select-Object -First 1).Source
if ((Split-Path -Leaf $pythonExe) -ne 'python.exe') { throw 'Use a trusted python.exe' }
$root = Join-Path $Parent ('agentops-acl-fixture-' + [guid]::NewGuid().ToString('N'))
# Only a freshly created, uniquely named synthetic directory is modified.
New-Item -ItemType Directory -Path $root | Out-Null
try {
    $user = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
    $acl = [System.Security.AccessControl.DirectorySecurity]::new()
    $acl.SetOwner($user)
    $acl.SetAccessRuleProtection($true, $false)
    $inherit = [System.Security.AccessControl.InheritanceFlags]::ContainerInherit -bor [System.Security.AccessControl.InheritanceFlags]::ObjectInherit
    $rule = [System.Security.AccessControl.FileSystemAccessRule]::new(
        $user, 'FullControl', $inherit, 'None', 'Allow')
    $acl.AddAccessRule($rule)
    Set-Acl -LiteralPath $root -AclObject $acl
    $unsafe = Join-Path $root 'unsafe'
    New-Item -ItemType Directory -Path $unsafe | Out-Null
    $bad = Get-Acl -LiteralPath $unsafe
    $world = [System.Security.Principal.SecurityIdentifier]::new('S-1-1-0')
    $bad.AddAccessRule([System.Security.AccessControl.FileSystemAccessRule]::new(
        $world, 'ReadAndExecute', $inherit, 'None', 'Allow'))
    Set-Acl -LiteralPath $unsafe -AclObject $bad
    $unsafeAncestor = Join-Path $root 'unsafe-ancestor'
    New-Item -ItemType Directory -Path $unsafeAncestor | Out-Null
    $badAncestor = Get-Acl -LiteralPath $unsafeAncestor
    $badAncestor.AddAccessRule([System.Security.AccessControl.FileSystemAccessRule]::new(
        $world, 'DeleteSubdirectoriesAndFiles', 'None', 'None', 'Allow'))
    Set-Acl -LiteralPath $unsafeAncestor -AclObject $badAncestor
    New-Item -ItemType Directory -Path (Join-Path $unsafeAncestor 'child') | Out-Null
    Set-Acl -LiteralPath (Join-Path $unsafeAncestor 'child') -AclObject $acl
    $junctionTarget = Join-Path $root 'junction-target'
    New-Item -ItemType Directory -Path $junctionTarget | Out-Null
    $junction = Join-Path $root 'junction'
    New-Item -ItemType Junction -Path $junction -Target $junctionTarget | Out-Null
    $psExe = (Get-Process -Id $PID).Path
    & $pythonExe -B (Join-Path $PSScriptRoot 'exercise.py') --native $root $nodeExe $psExe
    if ($LASTEXITCODE -ne 0) { throw 'NATIVE_FILESYSTEM_ACCEPTANCE_FAILED' }
} finally {
    # Remove the junction itself first; do not recursively follow a reparse point.
    if (Test-Path -LiteralPath (Join-Path $root 'junction')) {
        [System.IO.Directory]::Delete((Join-Path $root 'junction'))
    }
    Remove-Item -LiteralPath $root -Force -Recurse
}
