# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
[CmdletBinding()]
param([Parameter(Mandatory)][ValidateRange(0,999)][int]$DiskNumber,[switch]$Write)
$ErrorActionPreference='Stop'
$dir=Join-Path $PSScriptRoot '../downloads/armbian'
$log=Join-Path $dir 'write-result.txt'
try {
 $img=@(Get-ChildItem "$dir\*.img")
 if($img.Count -ne 1 -or $img[0].Length -ne 1669332992){throw 'Image size'}
 $src=[IO.File]::OpenRead($img[0].FullName)
 $sha=[Security.Cryptography.SHA256]::Create()
 if([BitConverter]::ToString($sha.ComputeHash($src)).Replace('-','') -ne '2F97D45C4D535167589EA335B0889B730A17CB016ECFB9A822D2F668975AD461'){throw 'Image hash'}
 $src.Position=0
 if(!("CardIO" -as [type])){Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; using Microsoft.Win32.SafeHandles;
 public class CardIO {
 [DllImport("kernel32.dll",SetLastError=true,CharSet=CharSet.Unicode)] public static extern SafeFileHandle CreateFile(string p,uint access,uint share,IntPtr sa,uint mode,uint flags,IntPtr template);
 [DllImport("kernel32.dll",SetLastError=true)] public static extern bool DeviceIoControl(SafeFileHandle h,uint cmd,IntPtr a,int b,IntPtr c,int d,out int count,IntPtr ov);
 }'}
 function Open-CardHandle($name){
 $h=[CardIO]::CreateFile($name,3221225472,3,[IntPtr]::Zero,3,0,[IntPtr]::Zero)
 if($h.IsInvalid){throw "Open $name failed $([Runtime.InteropServices.Marshal]::GetLastWin32Error())"}
 return $h
 }
 $d=Get-Disk -Number $DiskNumber
 $v=Get-Partition -DiskNumber $DiskNumber -PartitionNumber 1 | Get-Volume
 if($d.FriendlyName.Trim() -ne 'SD Card Reader' -or $d.BusType -ne 'USB' -or $d.Size -ne 31457280000 -or $d.IsBoot -or $d.IsSystem -or $d.NumberOfPartitions -ne 1 -or !$v.Path -or $v.FileSystem -ne 'FAT32' -or [IO.Directory]::GetFileSystemEntries($v.Path).Count -ne 0){throw 'Card identity or contents changed'}
 $d | Format-List Number,FriendlyName,BusType,Size,IsBoot,IsSystem
 Write-Host "Empty FAT32 volume $($v.Path), image SHA256 OK"
 if(!$Write){return}
 if((Read-Host "Erase all data? Type ERASE $DiskNumber") -cne "ERASE $DiskNumber"){throw 'Cancelled'}
 $vol=Open-CardHandle $v.Path.TrimEnd('\')
 $disk=Open-CardHandle "\\.\PhysicalDrive$DiskNumber"
 # Recheck the disk after confirmation, with both handles open.
 $current=Get-Disk -Number $DiskNumber
 $check=Get-Partition -DiskNumber $DiskNumber -PartitionNumber 1 | Get-Volume
 if($current.Path -ne $d.Path -or $current.Size -ne $d.Size -or $current.IsBoot -or $current.IsSystem -or $current.NumberOfPartitions -ne 1 -or $check.Path -ne $v.Path -or [IO.Directory]::GetFileSystemEntries($check.Path).Count){throw 'Card changed'}
 # FSCTL_LOCK_VOLUME and FSCTL_DISMOUNT_VOLUME
 $n=0
 foreach($code in 0x90018,0x90020){if(![CardIO]::DeviceIoControl($vol,$code,[IntPtr]::Zero,0,[IntPtr]::Zero,0,[ref]$n,[IntPtr]::Zero)){throw "Lock/dismount failed $code"}}
 $io=[IO.FileStream]::new($disk,[IO.FileAccess]::ReadWrite,1048576,$false)
 'Writing' | Set-Content $log
 $src.CopyTo($io,1048576)
 $io.Flush($true)
 'Verifying'|Set-Content $log
 $io.Position=0
 $buf=New-Object byte[] 1048576
 $left=$src.Length
 while($left -gt 0){$got=$io.Read($buf,0,[int][Math]::Min([long]$buf.Length,$left));if(!$got){throw 'Short read'};$null=$sha.TransformBlock($buf,0,$got,$buf,0);$left-=$got}
 $null=$sha.TransformFinalBlock($buf,0,0)
 $actual=[BitConverter]::ToString($sha.Hash).Replace('-','')
 if($actual -ne '2F97D45C4D535167589EA335B0889B730A17CB016ECFB9A822D2F668975AD461'){throw "Mismatch $actual"}
 "Verified $actual"|Tee-Object -FilePath $log
} finally {foreach($obj in $io,$disk,$vol,$src,$sha){if($obj){$obj.Dispose()}}}
