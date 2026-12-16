param([Parameter(Mandatory=$true)][string]$Stage)
$ErrorActionPreference='Stop'
$Stage=(Resolve-Path -LiteralPath $Stage).Path
Add-Type -AssemblyName System.Drawing
$bmp=New-Object Drawing.Bitmap 128,128
$g=[Drawing.Graphics]::FromImage($bmp)
$g.SmoothingMode='AntiAlias'
$g.Clear([Drawing.Color]::FromArgb(17,43,66))
$pen=New-Object Drawing.Pen ([Drawing.Color]::FromArgb(91,231,205)),10
$pen.StartCap='Round'
$pen.EndCap='Round'
foreach ($size in 52,84,116) {
    $g.DrawArc($pen,[int](64-$size/2),[int](86-$size/2),$size,$size,224,92)
}
$g.FillEllipse([Drawing.Brushes]::White,56,82,16,16)
$g.Dispose()
$ico=[Drawing.Icon]::FromHandle($bmp.GetHicon())
$stream=[IO.File]::Create("$Stage\p2d.ico")
$ico.Save($stream)
$stream.Dispose()
$ico.Dispose()
$bmp.Dispose()
& "$env:windir\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /platform:x64 /codepage:65001 /reference:System.Windows.Forms.dll /reference:System.Drawing.dll "/win32icon:$Stage\p2d.ico" "/out:$Stage\WiFi-AI Secure P2D.exe" "$PSScriptRoot\Launcher.cs"
if ($LASTEXITCODE) {throw "Launcher compilation failed"}
Copy-Item -LiteralPath "$PSScriptRoot\p2d.py" -Destination $Stage
@("python311.zip",".","Lib\site-packages","..","import site") | Set-Content "$Stage\runtime\python311._pth" -Encoding ascii
git archive -o "$Stage\..\p2d-source.zip" HEAD src scripts/awid3_demo.py .streamlit/config.toml
if ($LASTEXITCODE) {throw "Source snapshot failed"}
Expand-Archive -LiteralPath "$Stage\..\p2d-source.zip" -DestinationPath $Stage -Force

# Only the packaged sidebar identifies the desktop release.
$design = Join-Path $Stage 'src/app/design.py'
$ui = [IO.File]::ReadAllText($design)
if (!$ui.Contains('WiFi-AI Secure  ·  v0.1.0')) {throw 'Check dashboard version label'}
[IO.File]::WriteAllText($design,$ui.Replace('WiFi-AI Secure  ·  v0.1.0','WiFi-AI Secure P2D  ·  v0.3.0'),[Text.UTF8Encoding]::new($false))
# Plotly clips multi-digit tick labels with the web chart's 8px left margin.
$metrics = Join-Path $Stage 'src/app/dashboard_metrics.py'
$chart = [IO.File]::ReadAllText($metrics)
if (!$chart.Contains('margin=dict(l=8,')) {throw 'Review Plotly layout before packaging'}
$chart = $chart.Replace('margin=dict(l=8,','margin=dict(l=48,').Replace('update_yaxes(rangemode=', 'update_yaxes(automargin=True, rangemode=')
[IO.File]::WriteAllText($metrics,$chart,[Text.UTF8Encoding]::new($false))
Copy-Item -LiteralPath "$PSScriptRoot/offline_csv.py" -Destination "$Stage/src/app/offline_csv.py"
$main = Join-Path $Stage 'src/app/main.py'
$entry = [IO.File]::ReadAllText($main)
$original = 'from src.app.csv_replay_view import render_csv_replay'
if (!$entry.Contains($original)) {throw 'Check CSV entry point'}
[IO.File]::WriteAllText($main,$entry.Replace($original,'from src.app.offline_csv import render_csv_replay'),[Text.UTF8Encoding]::new($false))
Copy-Item -LiteralPath "$PSScriptRoot/pcap_review.py" -Destination "$Stage/src/app/pcap_review.py"
$ui = [IO.File]::ReadAllText($design)
if (!$ui.Contains('"CSV Offline")')) {throw 'Check navigation'}
[IO.File]::WriteAllText($design,$ui.Replace('"CSV Offline")','"CSV Offline", "PCAP Offline")'),[Text.UTF8Encoding]::new($false))
$entry = [IO.File]::ReadAllText($main).Replace('"CSV Offline": "Offline"', '"CSV Offline": "Offline", "PCAP Offline": "Offline"')
$entry += @"

elif page == "PCAP Offline":
    from src.app.pcap_review import render
    render()
"@
[IO.File]::WriteAllText($main,$entry,[Text.UTF8Encoding]::new($false))
