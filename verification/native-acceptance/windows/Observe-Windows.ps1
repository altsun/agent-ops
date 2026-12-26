# Internal read-only observer. Invoke through Collect-Windows.ps1, not directly.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$WarningPreference = 'SilentlyContinue'
try {
    $r = [Console]::In.ReadToEnd() | ConvertFrom-Json
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $allowed = @($identity.User.Value, 'S-1-5-18', 'S-1-5-32-544')
    foreach ($path in @($r.private_paths)) {
        $acl = Get-Acl -LiteralPath $path
        $owner = $acl.GetOwner([Security.Principal.SecurityIdentifier]).Value
        if ($owner -notin $allowed) { throw 'private_owner' }
        foreach ($rule in $acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])) {
            if ($rule.AccessControlType -eq 'Allow' -and $rule.IdentityReference.Value -notin $allowed) {
                throw 'private_acl'
            }
        }
    }
    $boot = (Get-CimInstance -ClassName Win32_OperatingSystem).LastBootUpTime.ToUniversalTime().Ticks.ToString()
    $who = & "$env:SystemRoot\System32\whoami.exe" /logonid 2>$null
    if ($LASTEXITCODE -ne 0) { throw 'logon_identity' }
    $match = [regex]::Matches(($who -join "`n"), 'S-1-5-5-\d+-\d+')
    if ($match.Count -ne 1) { throw 'logon_identity' }
    $logon = $match[0].Value
    if (-not [Environment]::UserInteractive) { throw 'interactive_owner_required' }
    $name = [string]$r.task
    if ($name -notmatch '^agent-ops-sync-[0-9a-f-]{36}$') { throw 'task_name' }
    $tasks = @(Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue)
    if ($tasks.Count -gt 1) { throw 'ambiguous_task' }
    $task = if ($tasks.Count -eq 1) { $tasks[0] } else { $null }
    $taskMatches = $false; $run = $null; $ok = $false; $history = $false
    if ($null -ne $task) {
        if ($task.TaskPath -ne '\' -or $task.Description -ne ('agent-ops managed sync ' + $name.Substring(15))) {
            throw 'task_ownership'
        }
        $xml = [xml](Export-ScheduledTask -TaskName $name -TaskPath '\')
        $ns = New-Object System.Xml.XmlNamespaceManager($xml.NameTable)
        $ns.AddNamespace('t', 'http://schemas.microsoft.com/windows/2004/02/mit/task')
        function Read-Node([string]$XPath) {
            $node = $xml.SelectSingleNode($XPath, $ns)
            if ($null -eq $node) { return '' }
            return $node.InnerText
        }
        $user = Read-Node '/t:Task/t:Principals/t:Principal/t:UserId'
        try {
            if ($user.StartsWith('S-1-')) { $sid = $user }
            else { $sid = ([Security.Principal.NTAccount]$user).Translate([Security.Principal.SecurityIdentifier]).Value }
        } catch { $sid = '' }
        $taskMatches = ($sid -eq $identity.User.Value) -and
            ($xml.SelectNodes('/t:Task/t:Actions/*', $ns).Count -eq 1) -and
            ($xml.SelectNodes('/t:Task/t:Triggers/*', $ns).Count -eq 1) -and
            ((Read-Node '/t:Task/t:Actions/t:Exec/t:Command') -ceq $r.command) -and
            ((Read-Node '/t:Task/t:Actions/t:Exec/t:Arguments') -ceq $r.arguments) -and
            ((Read-Node '/t:Task/t:Principals/t:Principal/t:LogonType') -eq 'InteractiveToken') -and
            ((Read-Node '/t:Task/t:Principals/t:Principal/t:RunLevel') -eq 'LeastPrivilege') -and
            ((Read-Node '/t:Task/t:Settings/t:MultipleInstancesPolicy') -eq 'IgnoreNew') -and
            ((Read-Node '/t:Task/t:Settings/t:StartWhenAvailable') -eq 'true') -and
            ((Read-Node '/t:Task/t:Settings/t:ExecutionTimeLimit') -eq 'PT2M') -and
            ((Read-Node '/t:Task/t:Triggers/t:TimeTrigger/t:Repetition/t:Interval') -eq 'PT5M') -and
            ((Read-Node '/t:Task/t:Triggers/t:TimeTrigger/t:Enabled') -eq 'true')
        $info = Get-ScheduledTaskInfo -TaskName $name -TaskPath '\'
        $last = [DateTimeOffset]$info.LastRunTime
        $run = $last.ToUnixTimeSeconds()
        $ok = ($info.LastTaskResult -eq 0)
        # Do not turn on logging or run a task. Require a time-trigger event,
        # start, successful action, and completion for the same instance.
        if ($r.history_since -and $ok) {
            try {
                $start = [DateTimeOffset]::FromUnixTimeSeconds([long]$r.history_since).LocalDateTime
                $events = @(Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-TaskScheduler/Operational'; Id=100,102,107,110,201; StartTime=$start} -MaxEvents 5000 -ErrorAction Stop)
                $groups = @{}
                foreach ($taskEvent in $events) {
                    $e = [xml]$taskEvent.ToXml(); $fields = @{}
                    foreach ($field in $e.Event.EventData.Data) { $fields[[string]$field.Name] = [string]$field.'#text' }
                    if ($fields['TaskName'] -cne ('\' + $name)) { continue }
                    $instance = if ($fields['InstanceId']) { $fields['InstanceId'] } else { $fields['TaskInstanceId'] }
                    if (-not $instance) { continue }
                    if (-not $groups.ContainsKey($instance)) { $groups[$instance] = @{} }
                    $groups[$instance][[int]$taskEvent.Id] = @{
                        time=([DateTimeOffset]$taskEvent.TimeCreated).ToUnixTimeSeconds(); result=$fields['ResultCode']
                    }
                }
                foreach ($g in $groups.Values) {
                    if ($g.ContainsKey(100) -and $g.ContainsKey(102) -and $g.ContainsKey(107) -and
                        $g.ContainsKey(201) -and -not $g.ContainsKey(110) -and
                        $g[201].result -match '^(0|0x0+)$' -and
                        [Math]::Abs($g[100].time - $run) -le 5 -and
                        $g[107].time -ge [long]$r.history_since -and $g[102].time -ge $g[100].time) {
                        $history = $true
                    }
                }
            } catch { $history = $false }
        }
    }
    $hostVersion = $null
    if ($r.code_exe) { $hostVersion = (Get-Item -LiteralPath $r.code_exe).VersionInfo.ProductVersion }
    # Private transient pipe only. Caller HMACs logon/boot and discards this object.
    [Console]::Out.Write((@{boot=$boot; logon=$logon; owner=$identity.User.Value;
        task_matches=[bool]$taskMatches; task_run=$run; task_ok=[bool]$ok;
        history_ok=[bool]$history; vscode_host_version=$hostVersion;
        task_present=($null -ne $task)} | ConvertTo-Json -Compress))
} catch { [Console]::Error.Write('windows_observation_failed'); exit 1 }
