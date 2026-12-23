# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
[CmdletBinding(DefaultParameterSetName='Disk')]
param(
    [Parameter(Mandatory,ParameterSetName='Disk')][ValidateRange(0,999)][int]$DiskNumber,
    [Parameter(Mandatory,ParameterSetName='File')][string]$TestFile
)
$ErrorActionPreference = 'Stop'
# Verify only the pinned image prefix. The remaining card capacity is unrelated.
$length = 1669332992L
$expected = '2F97D45C4D535167589EA335B0889B730A17CB016ECFB9A822D2F668975AD461'
if ($PSCmdlet.ParameterSetName -eq 'Disk') {
    $d = Get-Disk -Number $DiskNumber
    if ($d.IsBoot -or $d.IsSystem -or $d.Size -lt $length -or $d.BusType -notin 'USB','SD','MMC') {
        throw 'Expected a non-system USB/SD/MMC disk large enough for the image'
    }
    $path = "\\.\PhysicalDrive$DiskNumber"
} else {
    $path = (Get-Item -LiteralPath $TestFile).FullName
}
$hash = [Security.Cryptography.SHA256]::Create()
try {
    $inputStream = [IO.File]::Open($path,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::ReadWrite)
    $buffer = New-Object byte[] 1048576
    $left = $length
    while ($left -gt 0) {
        $count = $inputStream.Read($buffer,0,[int][Math]::Min([long]$buffer.Length,$left))
        if ($count -eq 0) { throw 'Unexpected end of image' }
        $null = $hash.TransformBlock($buffer,0,$count,$buffer,0)
        $left -= $count
    }
    $null = $hash.TransformFinalBlock($buffer,0,0)
    $actual = [BitConverter]::ToString($hash.Hash).Replace('-','')
    if ($actual -ne $expected) { throw "Image mismatch. Actual SHA256 $actual" }
    "Verified $length bytes SHA256 $actual"
} finally {
    if ($inputStream) { $inputStream.Dispose() }
    $hash.Dispose()
}
