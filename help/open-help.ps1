# Opens claude://code/new for this folder. -Show prints the address instead.
# Source: https://support.claude.com/en/articles/14729294-open-claude-desktop-with-a-link
param([Parameter(Mandatory)][string]$Folder, [switch]$Show)
$ErrorActionPreference = 'Stop'
$Folder = [IO.Path]::GetFullPath($Folder)
if ($Folder.Length -gt 3) { $Folder = $Folder.TrimEnd('\') }  # D:\ stays D:\
# The question in Hebrew when Windows works in Hebrew; written as codes so that the file stays plain ASCII.
$hebrew = (Get-Culture).TwoLetterISOLanguageName -eq 'he' -or (Get-UICulture).TwoLetterISOLanguageName -eq 'he'
$question = if ($hebrew) { -join [char[]](0x5D1,0x5D3,0x5D5,0x5E7,0x20,0x5D0,0x5DD,0x20,0x4D,0x41,0x49,0x20,0x5E2,0x5D5,0x5D1,0x5D3,0x20,0x5D1,0x5DE,0x5D7,0x5E9,0x5D1,0x20,0x5E9,0x5DC,0x5D9) }
            else { 'Check whether MAI works on my computer' }
$address = 'claude://code/new?folder=' + [uri]::EscapeDataString($Folder) + '&q=' + [uri]::EscapeDataString($question)
if ($Show) { $address; exit 0 }
if (-not (Test-Path 'Registry::HKEY_CLASSES_ROOT\claude')) { Write-Host 'The Claude app was not found on this computer.'; exit 1 }
try { Start-Process $address } catch { Write-Host $_.Exception.Message; exit 1 }
