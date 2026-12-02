[CmdletBinding()]
param(
    [switch]$SyncConfigs,
    [switch]$DryRun,
    [switch]$Yes,
    [switch]$Help
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Show-Usage {
    @'
EAIP deploy secret generator

Usage:
  generate-secrets.bat [-SyncConfigs] [-DryRun] [-Yes] [-Help]

Generates cryptographically secure alphanumeric secrets for:
  deploy\docker\.env

Options:
  -SyncConfigs  Also update the SeaweedFS secretKey in deploy\docker\seaweedfs\s3.json
                so a fresh deployment matches the generated S3_SECRET_KEY. Backups are
                written first. s3.json is a tracked file: do not commit real secrets.
                Postgres role passwords are not synced — a fresh pg_data volume picks
                them up from .env via postgres/init-dbs.sh on first boot.
  -DryRun       Show the plan without writing any file.
  -Yes          Skip the confirmation prompt.
  -Help         Show this help.

Notes:
  - OPENAI_API_KEY, ANTHROPIC_API_KEY and usernames are left unchanged.
  - The repository-root .env used for host development is not modified.
  - Existing Docker volumes keep their old credentials. Reset the volumes
    for a fresh local stack, or rotate live database/S3 credentials manually.
'@ | Write-Host
}

if ($Help) {
    Show-Usage
    exit 0
}

$ScriptDir = $PSScriptRoot
if (-not $ScriptDir) {
    $ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
}
$RepoRoot = (Resolve-Path (Join-Path $ScriptDir '..\..')).Path
$DeployDir = Join-Path $RepoRoot 'deploy\docker'
$EnvPath = Join-Path $DeployDir '.env'
$EnvExamplePath = Join-Path $DeployDir '.env.example'
$S3JsonPath = Join-Path $DeployDir 'seaweedfs\s3.json'

if (-not (Test-Path -LiteralPath $DeployDir)) {
    throw "Deploy directory not found: $DeployDir"
}

function Read-Utf8Text {
    param([Parameter(Mandatory = $true)][string]$Path)
    return [System.IO.File]::ReadAllText($Path, (New-Object System.Text.UTF8Encoding($false)))
}

function Write-Utf8Text {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Text
    )
    [System.IO.File]::WriteAllText($Path, $Text, (New-Object System.Text.UTF8Encoding($false)))
}

function New-RandomSecret {
    param(
        [Parameter(Mandatory = $true)][int]$Chars,
        [string]$Prefix = ''
    )
    $alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789'
    $target = $Prefix.Length + $Chars
    $builder = New-Object System.Text.StringBuilder
    [void]$builder.Append($Prefix)
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $buffer = New-Object 'byte[]' 64
        while ($builder.Length -lt $target) {
            $rng.GetBytes($buffer)
            foreach ($b in $buffer) {
                # 62 * 4 = 248; reject 248..255 to avoid modulo bias.
                if ($b -lt 248) {
                    [void]$builder.Append($alphabet[$b % 62])
                    if ($builder.Length -ge $target) {
                        break
                    }
                }
            }
        }
    }
    finally {
        $rng.Dispose()
    }
    return $builder.ToString()
}

function Set-DotEnvValue {
    param(
        [Parameter(Mandatory = $true)][string]$Content,
        [Parameter(Mandatory = $true)][string]$Key,
        [Parameter(Mandatory = $true)][string]$Value
    )
    $pattern = '(?m)^' + [regex]::Escape($Key) + '=[^\r\n]*'
    if ([regex]::IsMatch($Content, $pattern)) {
        # Key names and generated values contain no '$', so a plain
        # replacement string is safe for the .NET regex engine.
        return [regex]::Replace($Content, $pattern, ($Key + '=' + $Value))
    }
    $newline = "`n"
    if ($Content.Contains("`r`n")) {
        $newline = "`r`n"
    }
    if ($Content.Length -gt 0 -and -not $Content.EndsWith("`n")) {
        $Content += $newline
    }
    return $Content + $Key + '=' + $Value
}

$secretSpecs = [ordered]@{
    'PG_ROOT_PASSWORD'      = @{ Chars = 40; Prefix = '' }
    'EAIP_APP_PASSWORD'     = @{ Chars = 40; Prefix = '' }
    'EAIP_RO_PASSWORD'      = @{ Chars = 40; Prefix = '' }
    'KC_DB_PASSWORD'        = @{ Chars = 40; Prefix = '' }
    'LITELLM_DB_PASSWORD'   = @{ Chars = 40; Prefix = '' }
    'SUPERSET_DB_PASSWORD'  = @{ Chars = 40; Prefix = '' }
    'TEMPORAL_DB_PASSWORD'  = @{ Chars = 40; Prefix = '' }
    'VALKEY_PASSWORD'       = @{ Chars = 40; Prefix = '' }
    'S3_SECRET_KEY'         = @{ Chars = 48; Prefix = '' }
    'KC_ADMIN_PASSWORD'     = @{ Chars = 32; Prefix = '' }
    'LITELLM_MASTER_KEY'    = @{ Chars = 48; Prefix = 'sk-' }
    'SUPERSET_SECRET_KEY'   = @{ Chars = 48; Prefix = '' }
    'SUPERSET_GUEST_SECRET' = @{ Chars = 48; Prefix = '' }
}

$values = [ordered]@{}
foreach ($key in $secretSpecs.Keys) {
    $values[$key] = New-RandomSecret -Chars $secretSpecs[$key].Chars -Prefix $secretSpecs[$key].Prefix
}

$envWillBeCreated = $false
if (Test-Path -LiteralPath $EnvPath) {
    $envSourcePath = $EnvPath
}
else {
    if (-not (Test-Path -LiteralPath $EnvExamplePath)) {
        throw "Missing both $EnvPath and $EnvExamplePath."
    }
    $envSourcePath = $EnvExamplePath
    $envWillBeCreated = $true
}

$envText = Read-Utf8Text -Path $envSourcePath
$appendedKeys = @()
foreach ($key in $values.Keys) {
    $pattern = '(?m)^' + [regex]::Escape($key) + '='
    if (-not [regex]::IsMatch($envText, $pattern)) {
        $appendedKeys += $key
    }
    $envText = Set-DotEnvValue -Content $envText -Key $key -Value $values[$key]
}

$s3Text = $null
$s3NeedsSync = $false
if (Test-Path -LiteralPath $S3JsonPath) {
    $s3Text = Read-Utf8Text -Path $S3JsonPath
    $s3Matches = [regex]::Matches($s3Text, '"secretKey"\s*:\s*"([^"]*)"')
    if ($s3Matches.Count -eq 0) {
        if ($SyncConfigs) {
            throw "Could not find a secretKey entry in $S3JsonPath."
        }
        Write-Host "[WARN] No secretKey entry found in $S3JsonPath"
    }
    else {
        foreach ($m in $s3Matches) {
            if ($m.Groups[1].Value -ne $values['S3_SECRET_KEY']) {
                $s3NeedsSync = $true
            }
        }
    }
}
elseif ($SyncConfigs) {
    throw "Missing SeaweedFS config: $S3JsonPath"
}

$existingVolumes = @()
try {
    $dockerCmd = Get-Command docker -ErrorAction SilentlyContinue
    if ($dockerCmd) {
        $names = & docker volume ls --format '{{.Name}}' 2>$null
        if ($LASTEXITCODE -eq 0) {
            $existingVolumes = @($names | Where-Object { $_ -match '^eaip-(stack|spike)_(pg_data|seaweed_data)$' })
        }
    }
}
catch {
    $existingVolumes = @()
}

if (-not $DryRun) {
    Write-Host ''
    Write-Host 'EAIP deploy secret generation'
    Write-Host "  Repository: $RepoRoot"
    if ($envWillBeCreated) {
        Write-Host "  Env file:   $EnvPath (will be created from .env.example)"
    }
    else {
        Write-Host "  Env file:   $EnvPath"
    }
    Write-Host '  New secrets (values are not printed):'
    foreach ($key in $secretSpecs.Keys) {
        Write-Host "    - $key"
    }
    if ($appendedKeys.Count -gt 0) {
        Write-Host ("  Appended missing keys: " + ($appendedKeys -join ', '))
    }
    if ($SyncConfigs) {
        Write-Host '  Sync configs: yes (s3.json secretKey only)'
        Write-Host '  [WARN] -SyncConfigs writes the generated S3 secret into a tracked file:'
        Write-Host "         $S3JsonPath"
        Write-Host '         Do not commit real secrets to a shared repository.'
    }
    else {
        Write-Host '  Sync configs: no'
    }
    if ($existingVolumes.Count -gt 0) {
        Write-Host '  [WARN] Existing Docker volumes detected:'
        foreach ($volume in $existingVolumes) {
            Write-Host "         - $volume"
        }
        Write-Host '         Those volumes keep the old credentials. Reset them for a fresh'
        Write-Host '         local stack, or rotate live DB/S3 credentials manually.'
        Write-Host '         A fresh pg_data volume picks up new role passwords from .env'
        Write-Host '         via postgres/init-dbs.sh on first boot.'
    }
    if (Test-Path -LiteralPath (Join-Path $RepoRoot '.env')) {
        Write-Host '  [WARN] Root .env for host development is not modified.'
    }
    Write-Host ''

    if (-not $Yes) {
        $answer = Read-Host 'Continue and rewrite the selected files? [y/N]'
        if ($answer -notmatch '^(y|yes)$') {
            Write-Host 'Cancelled.'
            exit 0
        }
    }

    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $backupDir = Join-Path (Join-Path $RepoRoot 'backups') ("secrets-$stamp")
    if (Test-Path -LiteralPath $backupDir) {
        $backupDir = "$backupDir-$PID"
    }
    New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
    if (Test-Path -LiteralPath $EnvPath) {
        Copy-Item -LiteralPath $EnvPath -Destination (Join-Path $backupDir '.env') -Force
    }
    if (Test-Path -LiteralPath $S3JsonPath) {
        Copy-Item -LiteralPath $S3JsonPath -Destination (Join-Path $backupDir 's3.json') -Force
    }

    Write-Utf8Text -Path $EnvPath -Text $envText

    if ($SyncConfigs -and $null -ne $s3Text) {
        $s3Updated = [regex]::Replace(
            $s3Text,
            '("secretKey"\s*:\s*")[^"]*(")',
            ('${1}' + $values['S3_SECRET_KEY'] + '${2}')
        )
        Write-Utf8Text -Path $S3JsonPath -Text $s3Updated
    }

    # Verify the generated values were written without printing them.
    $envAfter = Read-Utf8Text -Path $EnvPath
    foreach ($key in $values.Keys) {
        $pattern = '(?m)^' + [regex]::Escape($key) + '=([^\r\n]*)'
        $match = [regex]::Match($envAfter, $pattern)
        if (-not $match.Success -or $match.Groups[1].Value -ne $values[$key]) {
            throw "Verification failed for $key in $EnvPath."
        }
    }
    if ($SyncConfigs -and $null -ne $s3Text) {
        $s3After = Read-Utf8Text -Path $S3JsonPath
        $matches = [regex]::Matches($s3After, '"secretKey"\s*:\s*"([^"]*)"')
        if ($matches.Count -eq 0) {
            throw "Verification failed for S3 secretKey in $S3JsonPath."
        }
        foreach ($m in $matches) {
            if ($m.Groups[1].Value -ne $values['S3_SECRET_KEY']) {
                throw "Verification failed for S3 secretKey in $S3JsonPath."
            }
        }
    }

    Write-Host ''
    Write-Host "[OK] Updated $EnvPath with $($values.Count) generated secrets."
    if ($SyncConfigs) {
        Write-Host '[OK] Synchronized s3.json secretKey.'
    }
    else {
        if ($s3NeedsSync) {
            Write-Host '[WARN] deploy\docker\seaweedfs\s3.json secretKey still differs from the new .env.'
            Write-Host '         SeaweedFS auth will fail until they match.'
            Write-Host '         Re-run with -SyncConfigs for a fresh local deployment, or'
            Write-Host '         update s3.json manually.'
        }
        else {
            Write-Host '[INFO] Postgres role passwords updated in .env only.'
            Write-Host '         A fresh pg_data volume picks them up via postgres/init-dbs.sh on first boot.'
        }
    }
    if ($existingVolumes.Count -gt 0) {
        Write-Host '         Existing volumes unchanged: remove them or rotate live credentials.'
    }
    Write-Host "  Backup: $backupDir"
    Write-Host ''
    Write-Host 'Next steps for a fresh local stack:'
    if ($existingVolumes.Count -gt 0) {
        Write-Host '  1. scripts\windows\stop.bat --wipe'
        Write-Host '  2. scripts\windows\deploy.bat'
    }
    else {
        Write-Host '  scripts\windows\deploy.bat'
    }
    exit 0
}

Write-Host ''
Write-Host 'EAIP deploy secret generation (dry run)'
if ($envWillBeCreated) {
    Write-Host "  Env file: $EnvPath (would be created from .env.example)"
}
else {
    Write-Host "  Env file: $EnvPath"
}
Write-Host '  Secrets that would be generated:'
foreach ($key in $secretSpecs.Keys) {
    Write-Host "    - $key"
}
$syncLabel = 'no'
if ($SyncConfigs) {
    $syncLabel = 'yes (s3.json only)'
}
Write-Host "  Sync s3.json: $syncLabel"
if ($s3NeedsSync) {
    Write-Host '  [WARN] s3.json secretKey currently differs from the would-be generated value.'
}
if ($existingVolumes.Count -gt 0) {
    Write-Host '  [WARN] Existing Docker volumes detected; they keep their old credentials:'
    foreach ($volume in $existingVolumes) {
        Write-Host "         - $volume"
    }
}
Write-Host ''
Write-Host '[DRY RUN] No files were written.'
exit 0
