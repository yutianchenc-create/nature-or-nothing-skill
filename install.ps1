param(
    [ValidateSet("gemini", "codex", "claude", "all")]
    [string]$Target = "gemini"
)

$ErrorActionPreference = "Stop"
$RepoUrl = "https://github.com/yutianchenc-create/nature-or-nothing-skill.git"
$SkillName = "nature-or-nothing-skill"

$TargetDirs = @()
switch ($Target) {
    "gemini" { $TargetDirs += (Join-Path $env:USERPROFILE ".gemini\config\skills\$SkillName") }
    "codex"  { $TargetDirs += (Join-Path $env:USERPROFILE ".codex\skills\$SkillName") }
    "claude" { $TargetDirs += (Join-Path $env:USERPROFILE ".claude\skills\$SkillName") }
    "all"    {
        $TargetDirs += (Join-Path $env:USERPROFILE ".gemini\config\skills\$SkillName")
        $TargetDirs += (Join-Path $env:USERPROFILE ".codex\skills\$SkillName")
        $TargetDirs += (Join-Path $env:USERPROFILE ".claude\skills\$SkillName")
    }
}

foreach ($Dir in $TargetDirs) {
    $Parent = Split-Path -Parent $Dir
    if (-not (Test-Path -LiteralPath $Parent)) {
        New-Item -ItemType Directory -Path $Parent -Force | Out-Null
    }
    if (Test-Path -LiteralPath (Join-Path $Dir ".git")) {
        Write-Host "[Updating] $Dir"
        git -C $Dir pull --ff-only
    } elseif (Test-Path -LiteralPath $Dir) {
        Write-Host "[Skipping] Directory already exists (not a git clone): $Dir"
    } else {
        Write-Host "[Installing] $Dir"
        git clone $RepoUrl $Dir
    }
}

Write-Host ""
Write-Host "Done! Install Python dependencies inside the skill directory:"
Write-Host "  pip install -r $($TargetDirs[0])\requirements.txt"
