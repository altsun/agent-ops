param([Parameter(Mandatory=$true)][string]$LiteralFile)
$ErrorActionPreference = 'Stop'
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$acl = Get-Acl -LiteralPath $LiteralFile
$owner = $acl.GetOwner([System.Security.Principal.SecurityIdentifier]).Value
$rules = @($acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier]))
if ($owner -ne $user -or -not $acl.AreAccessRulesProtected -or $rules.Count -ne 1) {
    throw 'Private owner/protected DACL invariant failed'
}
$r = $rules[0]
if ($r.IdentityReference.Value -ne $user -or $r.IsInherited -or
    $r.AccessControlType -ne [System.Security.AccessControl.AccessControlType]::Allow -or
    $r.FileSystemRights -ne [System.Security.AccessControl.FileSystemRights]::FullControl -or
    $r.InheritanceFlags -ne [System.Security.AccessControl.InheritanceFlags]::None -or
    $r.PropagationFlags -ne [System.Security.AccessControl.PropagationFlags]::None) {
    throw 'Private owner-only ACE invariant failed'
}
Write-Output 'ACL_OK'
