# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
$ErrorActionPreference = 'Stop'
$base = 'http://192.168.37.21'
$html = curl.exe --noproxy '*' -fsS "$base/" | Out-String
if ($html -notmatch 'src="([^"]+\.js)"') { throw 'Missing JS bundle' }
$asset = [uri]::new([uri]$base,$Matches[1])
if ($asset.Host -ne '192.168.37.21') { throw 'Unexpected asset host' }
curl.exe --noproxy '*' -fsS -o NUL -w '%{http_code} %{content_type} %{size_download}' $asset.AbsoluteUri
if ($LASTEXITCODE) { throw 'JS request failed' }
$info = (curl.exe --noproxy '*' -fsS "$base/server/info" | ConvertFrom-Json).result
$info | Select-Object klippy_connected,klippy_state,failed_components,warnings | Format-List
$ws = [Net.WebSockets.ClientWebSocket]::new()
$cts = [Threading.CancellationTokenSource]::new(7000)
try {
    $ws.Options.Proxy = $null
    $ws.Options.SetRequestHeader('Origin',$base)
    $ws.ConnectAsync([uri]'ws://192.168.37.21/websocket',$cts.Token).GetAwaiter().GetResult() | Out-Null
    $data = [Text.Encoding]::UTF8.GetBytes('{"jsonrpc":"2.0","method":"server.info","id":17}')
    $ws.SendAsync([ArraySegment[byte]]::new($data),'Text',$true,$cts.Token).GetAwaiter().GetResult() | Out-Null
    $buf = [byte[]]::new(65536)
    $n = 0
    do {
        $r = $ws.ReceiveAsync([ArraySegment[byte]]::new($buf,$n,$buf.Length-$n),$cts.Token).GetAwaiter().GetResult()
        $n += $r.Count
    } until ($r.EndOfMessage)
    $reply = [Text.Encoding]::UTF8.GetString($buf,0,$n) | ConvertFrom-Json
    if ($reply.id -ne 17 -or !$reply.result.moonraker_version) { throw 'Unexpected RPC response' }
    "WebSocket OK $($reply.result.moonraker_version)"
} finally {
    $ws.Dispose()
    $cts.Dispose()
}
