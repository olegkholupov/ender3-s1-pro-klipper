# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
param([ValidateRange(1,60)][int]$Minutes=20)
$ErrorActionPreference='Stop'
$dir=Join-Path $PSScriptRoot ("../backup/uart/"+(Get-Date -Format yyyyMMdd-HHmmss-fff))
New-Item -ItemType Directory -Path $dir -Force|Out-Null
$ports=@{}
$logs=@{}
$buf=New-Object byte[] 16384
try {
    $devices=Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like 'USB\VID_1A86&PID_55DA*' -and $_.Status -eq 'OK' }
    foreach($name in 'COM10','COM9'){
        if(!($devices | Where-Object {$_.FriendlyName -like "*CH347 ($name)"})){throw "CH347 missing on $name"}
        $p=[IO.Ports.SerialPort]::new($name,115200,[IO.Ports.Parity]::None,8,[IO.Ports.StopBits]::One)
        $ports[$name]=$p
        $p.Handshake='None'
        $p.DtrEnable=$false
        $p.RtsEnable=$false

        $logs[$name]=[IO.File]::Open("$dir/uart-$name.log",'CreateNew','Write','Read')
        for($attempt=0;$attempt -lt 6;$attempt++){try{$p.Open();break}catch{if($attempt -eq 5){throw};Start-Sleep -Milliseconds 500}}
        if(!$p.IsOpen){throw "Open failed $name"}
    }
    $end=[datetime]::Now.AddMinutes($Minutes)
    "READY COM9 COM10 $dir until $end"
    while([datetime]::Now -lt $end -and !(Test-Path "$dir/STOP")){
        foreach($name in $ports.Keys){
            $p=$ports[$name]
            $n=[Math]::Min($buf.Length,$p.BytesToRead)
            if($n -gt 0){
                $got=$p.Read($buf,0,$n)
                $logs[$name].Write($buf,0,$got)
                $logs[$name].Flush()
            }
        }
        Start-Sleep -Milliseconds 20
    }
} finally {
    foreach($item in @($ports.Values)+@($logs.Values)){$item.Dispose()}
}
