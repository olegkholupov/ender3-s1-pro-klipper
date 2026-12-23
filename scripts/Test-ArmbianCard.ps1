# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
[CmdletBinding()]
param([Parameter(Mandatory)][ValidateRange(0,999)][int]$DiskNumber)
$dir=Join-Path $PSScriptRoot '../downloads/armbian'
$ErrorActionPreference='Stop'
$log=Join-Path $dir 'compare-result.txt'
try {
 $img=@(Get-ChildItem "$dir\*.img")
 if($img.Count -ne 1 -or $img[0].Length -ne 1669332992){throw 'Image size'}
 $src=[IO.File]::OpenRead($img[0].FullName)
 $sha=[Security.Cryptography.SHA256]::Create()
 if([BitConverter]::ToString($sha.ComputeHash($src)).Replace('-','') -ne '2F97D45C4D535167589EA335B0889B730A17CB016ECFB9A822D2F668975AD461'){throw 'Image hash'}
 $src.Position=0
 $d=Get-Disk -Number $DiskNumber
 if($d.Size -ne 31457280000 -or $d.BusType -notin 'USB','SD','MMC' -or $d.IsBoot -or $d.IsSystem){throw 'disk'}
 $io=[IO.File]::Open("\\.\PhysicalDrive$DiskNumber",[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::ReadWrite)
 $a=New-Object byte[] 1048576
 $b=New-Object byte[] 1048576
 $count=0
 'Reading'|Set-Content $log
 while($src.Position -lt $src.Length){
 $pos=$src.Position
 $n=$src.Read($a,0,$a.Length)
 if($io.Read($b,0,$n) -ne $n){throw 'short'}
 $null=$sha.TransformBlock($b,0,$n,$b,0)
 if([Convert]::ToBase64String($a,0,$n) -cne [Convert]::ToBase64String($b,0,$n)){
 $count++
 if($count -le 3){$i=0;while($a[$i] -eq $b[$i]){$i++};"diff $($pos+$i) $($a[$i]) $($b[$i])"|Add-Content $log}
 }}
 $null=$sha.TransformFinalBlock($b,0,0)
 $actual=[BitConverter]::ToString($sha.Hash).Replace('-','')
 $summary = "Mismatched blocks: $count SHA256: $actual"
 Add-Content -Path $log -Value $summary
 Write-Output $summary
 if($count -or $actual -ne '2F97D45C4D535167589EA335B0889B730A17CB016ECFB9A822D2F668975AD461'){throw 'Card verification failed'}
} finally {if($io){$io.Dispose()};$src.Dispose()}
