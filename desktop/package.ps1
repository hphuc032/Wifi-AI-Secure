param([Parameter(Mandatory=$true)][string]$Stage)
$ErrorActionPreference='Stop'
$Stage=(Resolve-Path -LiteralPath $Stage).Path
Copy-Item -LiteralPath "$PSScriptRoot\README.md" -Destination "$Stage\README.txt"
foreach ($asset in '.streamlit/config.toml','src/app/dashboard.css','src/app/design.py','src/app/offline_csv.py','src/app/pcap_review.py') {
    if (!(Test-Path -LiteralPath (Join-Path $Stage $asset) -PathType Leaf)) {throw "Missing dashboard asset $asset"}
}
$items=Get-ChildItem -LiteralPath "$Stage\runtime","$Stage\scripts","$Stage\src" -Recurse -Force
$paths=[Collections.Generic.List[string]]::new()
foreach($entry in $items) {
    $relative=$entry.FullName.Substring($Stage.Length+1)
    if ($relative -match '\\tests?(\\|$)|\.(pkl|csv|whl)$') {continue}
    if ($relative -match '["$]|\\__pycache__\\|\.(ubj|csv|pkl|sqlite3|pcap|pcapng)$') {throw "Review staged path $relative"}
    if (!$entry.PSIsContainer) { $paths.Add('Delete "$INSTDIR\'+$relative+'"') }
}
foreach ($name in 'WiFi-AI Secure P2D.exe','p2d.py','README.txt','.streamlit\config.toml') {
    $paths.Add('Delete "$INSTDIR\'+$name+'"')
}
foreach ($dir in ($items | Where-Object PSIsContainer | Sort-Object FullName -Descending)) {
    $paths.Add('RMDir "$INSTDIR\'+$dir.FullName.Substring($Stage.Length+1)+'"')
}
foreach ($name in 'runtime','src','scripts','.streamlit') { $paths.Add('RMDir "$INSTDIR\'+$name+'"') }
[IO.File]::WriteAllLines("$Stage\installed.nsh",$paths,[Text.Encoding]::UTF8)
& "$Stage\nsis\makensis.exe" /V2 /INPUTCHARSET UTF8 "/DSTAGE=$Stage" "$PSScriptRoot\P2D.nsi"
if ($LASTEXITCODE) {throw 'Installer build failed'}
Get-FileHash "$Stage\WiFi-AI Secure P2D 0.3.0 Setup.exe" -Algorithm SHA256
