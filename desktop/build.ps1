# Run from the repository root with PowerShell 7 on Windows x64.
param(
    [Parameter(Mandatory=$true)][string]$Stage,
    [Parameter(Mandatory=$true)][string]$BuilderPython,
    [string]$ApprovedArchive
)
$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$true
if ((Test-Path -LiteralPath $Stage) -or !(Test-Path .git)) { throw 'Use a new staging directory under .venv from repo root.' }
$Stage=[IO.Path]::GetFullPath($Stage, (Get-Location).Path)
$allowed=(Resolve-Path .venv).Path + '\'
if (!$Stage.StartsWith($allowed,[StringComparison]::OrdinalIgnoreCase)) {throw 'Stage outside .venv'}
New-Item -ItemType Directory -Path $Stage | Out-Null
function Get-PinnedBuildFile([string]$Url,[string]$File,[string]$Hash) {
    Invoke-WebRequest -Uri $Url -OutFile $File
    if ((Get-FileHash -LiteralPath $File).Hash -ne $Hash) {throw 'Download hash mismatch'}
}
Get-PinnedBuildFile 'https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip' "$Stage\python.zip" '009D6BF7E3B2DDCA3D784FA09F90FE54336D5B60F0E0F305C37F400BF83CFD3B'
Get-PinnedBuildFile 'https://github.com/electron-userland/electron-builder-binaries/releases/download/nsis-3.0.4.1/nsis-3.0.4.1.7z' "$Stage\nsis.7z" '9877DF902530F96357D13A7A31AE2B9DF67F48B11FFC9A1700A7C961574EC5FA'
Expand-Archive "$Stage\python.zip" "$Stage\runtime"
if ((Get-AuthenticodeSignature "$Stage\runtime\python.exe").Status -ne 'Valid') {throw 'Python signature'}
7z x "$Stage\nsis.7z" "-o$Stage\nsis" -y
& $BuilderPython -c "import sys; assert sys.version_info[:2]==(3,11) and sys.maxsize>2**32"
& $BuilderPython -m pip install --disable-pip-version-check --only-binary=:all: --no-compile --target "$Stage\runtime\Lib\site-packages" -r "$PSScriptRoot\runtime.lock"
& "$PSScriptRoot\compile.ps1" $Stage
& $BuilderPython "$PSScriptRoot\smoke.py" $Stage
& "$Stage\runtime\python.exe" -B "$PSScriptRoot\check_views.py"
$checks = @($Stage)
if ($ApprovedArchive) { $checks += @('--archive', $ApprovedArchive) }
& $BuilderPython "$PSScriptRoot\check_launcher.py" @checks
if ($LASTEXITCODE) {throw 'Launcher check failed'}
& "$PSScriptRoot\package.ps1" $Stage
