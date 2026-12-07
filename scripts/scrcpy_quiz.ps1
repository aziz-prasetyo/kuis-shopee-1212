param(
    [ValidateSet("both", "hp", "pc")]
    [string]$Audio = "both",
    [switch]$Snap,
    [switch]$Borderless,
    [int]$MaxSize = 1600
)

$scrcpyArgs = @()
if ($MaxSize -gt 0) {
    $scrcpyArgs += @("-m", "$MaxSize")
}
$scrcpyArgs += @("--max-fps=30", "-b", "8M", "-w", "--always-on-top", "--window-title=Kuis Shopee 12.12")

switch ($Audio) {
    "both" { $scrcpyArgs += "--audio-dup" }
    "hp"   { $scrcpyArgs += "--no-audio" }
    "pc"   { }
}

if ($Borderless) {
    $scrcpyArgs += "--window-borderless"
}

if ($Snap) {
    $scrcpyArgs += @("--window-height=980", "--window-x=1480", "--window-y=80")
}

$displayArgs = $scrcpyArgs | ForEach-Object {
    if ($_ -eq "--window-title=Kuis Shopee 12.12") { '--window-title="Kuis Shopee 12.12"' } else { $_ }
}
Write-Host ("scrcpy " + ($displayArgs -join " ")) -ForegroundColor Cyan

if (-not (Get-Command scrcpy -ErrorAction SilentlyContinue)) {
    Write-Error "scrcpy tidak ditemukan di PATH. Install scrcpy lalu coba lagi."
    exit 1
}

& scrcpy @scrcpyArgs
exit $LASTEXITCODE
