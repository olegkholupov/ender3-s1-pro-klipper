# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
[CmdletBinding()]
param([switch]$WriteNineBlocks)
$ErrorActionPreference='Stop'
$dir=Join-Path $PSScriptRoot '../downloads/armbian'
$out=Join-Path $dir ('probe9-'+(Get-Date -Format yyyyMMdd-HHmmss-fff))
New-Item -ItemType Directory -Path $out | Out-Null
$log=Join-Path $out 'status.txt'
$ErrorActionPreference='Stop'
$failed=$false
try {
 $img=@(Get-ChildItem "$dir\*.img")
 if($img.Count -ne 1 -or $img[0].Length -ne 1669332992){throw 'Image size'}
 $src=[IO.File]::OpenRead($img[0].FullName)
 $sha=[Security.Cryptography.SHA256]::Create()
 if([BitConverter]::ToString($sha.ComputeHash($src)).Replace('-','') -ne '2F97D45C4D535167589EA335B0889B730A17CB016ECFB9A822D2F668975AD461'){throw 'Image hash'}
 $src.Position=0
 Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; using Microsoft.Win32.SafeHandles;
 public class CardIO {
 [DllImport("kernel32.dll",SetLastError=true,CharSet=CharSet.Unicode)] public static extern SafeFileHandle CreateFile(string p,uint access,uint share,IntPtr sa,uint mode,uint flags,IntPtr template);
 [DllImport("kernel32.dll",SetLastError=true)] public static extern bool DeviceIoControl(SafeFileHandle h,uint cmd,IntPtr a,int b,IntPtr c,int d,out int count,IntPtr ov);
 }'
 function Open-CardHandle($name,$share=3){
 $h=[CardIO]::CreateFile($name,3221225472,$share,[IntPtr]::Zero,3,0,[IntPtr]::Zero)
 if($h.IsInvalid){throw "Open $name failed $([Runtime.InteropServices.Marshal]::GetLastWin32Error())"}
 return $h
 }
 $d=Get-Disk -Number 2
 $p=Get-Partition -DiskNumber 2 -PartitionNumber 1
 $id=[BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($d.Path))).Replace('-','')
 if($id -ne '6D583CF6E23702E8B6F518912D1D8E41AEA255BA79DC5636DAC6181B5CF7BB15' -or $d.BusType -ne 'USB' -or $d.Size -ne 31457280000 -or $d.IsBoot -or $d.IsSystem -or $d.NumberOfPartitions -ne 1 -or $p.Offset -ne 4194304 -or $p.Size -ne 1665138688 -or $p.MbrType -ne 131 -or [int]$p.DriveLetter -ne 0 -or $p.AccessPaths -notcontains '\\?\Volume{a463d83b-fdfb-11f1-80a1-3c846acc6034}\'){throw 'Card changed'}
 if(!$WriteNineBlocks){Write-Output 'Identity and image verified. No writes requested.';return}
 $vol=Open-CardHandle $p.AccessPaths[0].TrimEnd('\')
 $n=0
 if(![CardIO]::DeviceIoControl($vol,0x90018,[IntPtr]::Zero,0,[IntPtr]::Zero,0,[ref]$n,[IntPtr]::Zero)){throw 'Volume busy'}
 $path='\\.\PhysicalDrive2'
 $disk=Open-CardHandle $path 1
 $io=[IO.FileStream]::new($disk,[IO.FileAccess]::ReadWrite,4096,$false)
 function Hash-Block($bytes){[BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-','')}
 function Read-Block($stream,$offset,$b){
 $stream.Position=$offset
 if($stream.Read($b,0,$b.Length) -ne $b.Length){throw 'Short read'}
 }
 $a=New-Object byte[] 1048576
 $b=New-Object byte[] 1048576
 $points=132,256,512,1024,2048,4096,8192,16384,28672
 $original=@{}
 $results=@()
 # Force 64-bit multiplication above 2 GiB and snapshot every target first.
 foreach($m in (@(0,131)+$points)){
    $offset=[long]$m*1048576
    Read-Block $io $offset $b
    $original[$m]=Hash-Block $b
    if($m -lt 132){
        Read-Block $src $offset $a
        if((Hash-Block $a) -ne $original[$m]){throw 'Wrong image prefix'}
    }
    $file=Join-Path $out "$m.bin"
    [IO.File]::WriteAllBytes($file,$b)
    if((Get-FileHash $file).Hash -ne $original[$m]){throw 'Backup mismatch'}
 }
 function Get-FreshHash([long]$offset){
    $reader=[IO.File]::Open($path,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::ReadWrite)
    try {Read-Block $reader $offset $b; Hash-Block $b} finally {$reader.Dispose()}
 }
 function Write-Block([long]$offset,$data){
    $io.Position=$offset
    $io.Write($data,0,$data.Length)
    $io.Flush($true)
 }
 foreach($m in $points){
    $offset=[long]$m*1048576
    if((Get-FreshHash $offset) -ne $original[$m]){throw "Target changed at $m"}
    $saved=[IO.File]::ReadAllBytes((Join-Path $out "$m.bin"))
    if((Hash-Block $saved) -ne $original[$m]){throw 'Backup changed'}
    [Random]::new($m).NextBytes($a)
    $expected=Hash-Block $a
    if($expected -eq $original[$m]){throw 'Pattern collision'}
    "Testing $m" | Add-Content $log
    try {
        Write-Block $offset $a
        Read-Block $io $offset $b
        $immediate=Hash-Block $b
        $fresh=Get-FreshHash $offset
    } finally {
        # Avoid rewriting a block that still has its original contents.
        if((Get-FreshHash $offset) -ne $original[$m]){Write-Block $offset $saved}
        $final=Get-FreshHash $offset
    }
    $ok=($immediate -eq $expected -and $fresh -eq $expected)
    $restored=$final -eq $original[$m]
    $results += [pscustomobject]@{MiB=$m;Match=$ok;Restored=$restored;Before=$original[$m];Pattern=$expected;Immediate=$immediate;Fresh=$fresh;Final=$final}
    $results | Export-Csv (Join-Path $out 'results.csv') -NoTypeInformation
    if(!$restored){throw "Restore failed at $m"}
    if(!$ok){$failed=$true}
    foreach($check in $original.Keys){
        if((Get-FreshHash ([long]$check*1048576)) -ne $original[$check]){throw "Unexpected change at $check"}
    }
 }
 'All original samples verified'|Add-Content $log
 if($failed){exit 1}
} catch { "$($_.InvocationInfo.ScriptLineNumber) $($_.Exception.Message)"|Add-Content $log;exit 2 }
finally {foreach($obj in $io,$disk,$vol,$src,$sha){if($obj){$obj.Dispose()}}}
