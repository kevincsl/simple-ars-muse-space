# simple-ars add-in for PowerPoint on Windows: adds it to PowerPoint, or removes it, without the console.
#
#   Add:     powershell -ExecutionPolicy Bypass -File install-windows.ps1
#   Remove:  powershell -ExecutionPolicy Bypass -File install-windows.ps1 -Remove
#
# Add downloads the add-in's manifest, saves it as %LOCALAPPDATA%\simple-ars-powerpoint\manifest.xml and
# registers that file for the current user under HKCU\Software\Microsoft\Office\16.0\WEF\Developer, the place
# PowerPoint reads add-ins from. No administrator rights are needed. Quit PowerPoint first. Afterwards the
# add-in is under Add-ins > My Add-ins > Developer Add-ins.
#
# Any other registration of the same add-in (found by the manifest's Id, for example an old test copy) is
# removed first. Values whose file is missing or unreadable are left alone. The simple-ars console follows
# the same rule.
#
# -ManifestUrl is only for testing: point it at a copy of the manifest served somewhere else.

param(
  [switch]$Remove,
  [string]$ManifestUrl = "https://samsonchen.github.io/simple-ars/powerpoint/manifest.xml"
)

$ErrorActionPreference = "Stop"
$addinId = "120D805B-FBC6-47AD-A2C9-394B2A3F5971"
$dir = Join-Path $env:LOCALAPPDATA "simple-ars-powerpoint"
$manifest = Join-Path $dir "manifest.xml"
$regKey = "HKCU:\Software\Microsoft\Office\16.0\WEF\Developer"

# True when the file exists, can be read and holds this add-in's Id.
function Test-OurManifest([string]$path) {
  try {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return $false }
    $text = [System.IO.File]::ReadAllText($path)
    return ($text.IndexOf($addinId, [System.StringComparison]::OrdinalIgnoreCase) -ge 0)
  } catch {
    return $false
  }
}

# Opens the Developer key for writing (made if missing). Exact names only: no wildcards.
function Open-DeveloperKey {
  return [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey("Software\Microsoft\Office\16.0\WEF\Developer")
}

# Removes every registry value whose file is this add-in's manifest. Returns how many it removed.
function Remove-OurRegistrations {
  $removed = 0
  if (-not (Test-Path $regKey)) { return 0 }
  $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("Software\Microsoft\Office\16.0\WEF\Developer", $true)
  if ($key -eq $null) { return 0 }
  try {
    foreach ($name in $key.GetValueNames()) {
      if ($name -eq "") { continue }
      $value = [string]$key.GetValue($name)
      if ((Test-OurManifest $name) -or (Test-OurManifest $value)) {
        try {
          $key.DeleteValue($name, $false)
          $removed = $removed + 1
        } catch {
          Write-Host "Could not remove the registration for $name : $($_.Exception.Message)" -ForegroundColor Yellow
        }
      }
    }
  } finally {
    $key.Close()
  }
  return $removed
}

if (Get-Process -Name POWERPNT -ErrorAction SilentlyContinue) {
  Write-Host "PowerPoint is running. Quit it first, then run this again." -ForegroundColor Yellow
  exit 1
}

if ($Remove) {
  $count = Remove-OurRegistrations
  if (Test-Path -LiteralPath $manifest) { Remove-Item -LiteralPath $manifest -Force }
  Write-Host "Removed simple-ars from PowerPoint ($count registration(s) taken out)."
  exit 0
}

# Download and check the manifest before anything is changed.
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
try {
  $response = Invoke-WebRequest -Uri $ManifestUrl -UseBasicParsing
} catch {
  Write-Host "Could not download the add-in's manifest from $ManifestUrl" -ForegroundColor Red
  Write-Host "Check the network connection and try again. Nothing was changed."
  exit 1
}
# Read the raw bytes: Windows PowerShell 5.1 would decode a page sent without a charset as ISO-8859-1.
$bytes = $response.RawContentStream.ToArray()
$content = [System.Text.Encoding]::UTF8.GetString($bytes).TrimStart([char]0xFEFF)

try {
  $doc = New-Object System.Xml.XmlDocument
  $doc.LoadXml($content)
} catch {
  Write-Host "The downloaded file is not a valid manifest. Nothing was changed." -ForegroundColor Red
  exit 1
}
if ($content.IndexOf($addinId, [System.StringComparison]::OrdinalIgnoreCase) -lt 0) {
  Write-Host "The downloaded manifest is not the simple-ars add-in's. Nothing was changed." -ForegroundColor Red
  exit 1
}

[void](Remove-OurRegistrations)

New-Item -ItemType Directory -Force -Path $dir | Out-Null
[System.IO.File]::WriteAllText($manifest, $content, (New-Object System.Text.UTF8Encoding($false)))

$key = Open-DeveloperKey
try {
  $key.SetValue($manifest, $manifest, [Microsoft.Win32.RegistryValueKind]::String)
} finally {
  $key.Close()
}

Write-Host "Added simple-ars to PowerPoint."
Write-Host "  manifest: $manifest"
Write-Host "Start PowerPoint, then Home (or Insert) > Add-ins > My Add-ins > Developer Add-ins > simple-ars."
