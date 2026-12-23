# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
[CmdletBinding()]
param([Parameter(Mandatory)][int]$DiskNumber,[switch]$Write)
$ErrorActionPreference = 'Stop'
$disk=Get-Disk -Number $DiskNumber
if ($disk.BusType -ne 'USB' -or $disk.Size -ne 7817134080 -or $disk.PartitionStyle -ne 'MBR' -or $disk.IsBoot -or $disk.IsSystem -or $disk.IsReadOnly -or $disk.FriendlyName.Trim() -ne 'SD Card Reader') {throw 'Unexpected disk'}
$parts=@(Get-Partition -DiskNumber $DiskNumber)
if ($parts.Count -ne 1) {throw 'Unexpected layout'}
$v=$parts[0] | Get-Volume
if (!$v.Path -or $v.FileSystem -ne 'FAT32' -or $v.AllocationUnitSize -ne 4096 -or $v.HealthStatus -ne 'Healthy' -or $v.DriveType -ne 'Removable') {throw 'Unexpected volume'}
$src=Join-Path $PSScriptRoot '../firmware/klipper/9ef7a5b-opi/klipper.bin'
$expected='01091865719F4A426937ACD463776FA78024D96A585EAE4C69BEACFF239AD443'
function Test-KlipperImage([byte[]]$Bytes) {
    if ($Bytes.Length -ne 43676 -or [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($Bytes)) -ne $expected) {throw 'Image mismatch'}
}
$data=[IO.File]::ReadAllBytes($src)
Test-KlipperImage $data
if ((Get-Content (Join-Path (Split-Path $src) 'SHA256SUMS.txt') -First 1) -ne "$expected  klipper.bin") {throw 'Manifest mismatch'}
$dir=[IO.Path]::Combine($v.Path,'STM32F4_UPDATE')
$dst=[IO.Path]::Combine($dir,'firmware.bin')
if ($Write) {
    if ([IO.Directory]::GetFileSystemEntries($v.Path).Length -ne 0) {throw 'Card not empty'}
    [void][IO.Directory]::CreateDirectory($dir)
    $stream=[IO.File]::Open($dst,'CreateNew','Write','None')
    try {$stream.Write($data,0,$data.Length); $stream.Flush($true)} finally {$stream.Dispose()}
}
Test-KlipperImage ([IO.File]::ReadAllBytes($dst))
$bins=[IO.Directory]::GetFiles($v.Path,'*.bin','AllDirectories')
if ($bins.Length -ne 1 -or $bins[0] -ne $dst) {throw 'Unexpected BIN layout'}
"Verified disk $DiskNumber partition offset $($parts[0].Offset) FAT32 STM32F4_UPDATE\firmware.bin 43676 SHA256 $expected"
