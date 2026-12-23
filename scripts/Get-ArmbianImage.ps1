# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
$ErrorActionPreference = 'Stop'
$dir = Join-Path $PSScriptRoot '../downloads/armbian'
New-Item -ItemType Directory -Force $dir | Out-Null
$name = 'Armbian_community_26.11.0-trunk.137_Orangepizero3_trixie_current_6.18.64_minimal.img.xz'
$url = "https://github.com/armbian/community/releases/download/26.11.0-trunk.137/$name"
$archive = Join-Path $dir $name
$image = $archive.Substring(0, $archive.Length - 3)
function Assert-ImageHash($Path, $Expected) {
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ne $Expected) {
        throw "Unexpected SHA256 for $Path"
    }
}
if (!(Test-Path -LiteralPath $archive)) {
    curl.exe -fsSL --proto '=https' --retry 3 $url -o "$archive.part"
    if ($LASTEXITCODE) { throw 'Download failed' }
    Assert-ImageHash "$archive.part" '814ec9036dc5e42eb054ff4a89d628e49782119c383bb38605005285222cf7dc'
    Move-Item -LiteralPath "$archive.part" -Destination $archive
}
Assert-ImageHash $archive '814ec9036dc5e42eb054ff4a89d628e49782119c383bb38605005285222cf7dc'
if (!(Test-Path -LiteralPath $image)) {
    7z.exe x -aos "-o$dir" $archive
    if ($LASTEXITCODE) { throw 'Extraction failed' }
}
Assert-ImageHash $image '2F97D45C4D535167589EA335B0889B730A17CB016ECFB9A822D2F668975AD461'
Write-Output "Verified $image"
