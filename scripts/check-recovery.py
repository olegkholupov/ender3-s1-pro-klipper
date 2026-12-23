# Author: Oleg Kholupov
# Copyright: Oleg Kholupov
# Trademark: Oleg Kholupov
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1] / "backup/sonic-pad/2026-12-22"
ZIP_HASH = "e21f2a08e0b9c55d58caec9a29f6e3800c4a8b1875e1f32c98942febb2ffc516"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, label):
    if not ok:
        raise SystemExit("FAIL: " + label)


def restore(archive):
    require(digest(archive.read_bytes()) == ZIP_HASH, "archive SHA-256")
    with TemporaryDirectory() as tmp, ZipFile(archive) as z:
        require(z.testzip() is None, "CRC")
        z.extractall(tmp)
        base = Path(tmp)
        manifest = "SHA256SUMS.txt"
        require((base / manifest).read_bytes() == (ROOT / manifest).read_bytes(), manifest)
        files = {}
        for line in (base / manifest).read_text(encoding="utf-8-sig").splitlines():
            sha, name = line.split("  ", 1)
            files[name] = sha.lower()
            for folder in (base, ROOT):
                require(digest((folder / name).read_bytes()) == files[name], name)
        require(len(files) == 21 and set(z.namelist()) == set(files) | {manifest}, "inventory")
        print("PASS ZIP, CRC, manifest, restored and original files: 21/21")
        return files


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def live(files):
    client = build_opener(ProxyHandler({}), NoRedirect())

    def get(path):
        with client.open("http://192.168.37.13" + path, timeout=6) as response:
            return response.read()

    info = json.loads(get("/printer/info"))["result"]
    status = json.loads(get("/printer/objects/query?mcu&extruder&heater_bed&print_stats&bed_mesh"))["result"]["status"]
    original = json.loads((ROOT / "api/printer-objects-query.json").read_bytes())["result"]["status"]
    require(info["state"] == "ready", "Klipper state")
    require(status["print_stats"]["state"] == "standby", "print state")
    for heater in ("extruder", "heater_bed"):
        print(heater, status[heater]["temperature"], "target", status[heater]["target"])
        require(status[heater]["target"] == 0, heater)
    for key in ("mcu_version", "mcu_constants"):
        require(status["mcu"][key] == original["mcu"][key], key)
    require(status["bed_mesh"]["profile_name"] == original["bed_mesh"]["profile_name"], "mesh")
    print("PASS ready, standby, MCU, mesh profile")
    names = [name for name in files if name.startswith("config/")]
    require(len(names) == 12, "config inventory")
    for name in names:
        require(digest(get("/server/files/" + name)) == files[name], name)
    print("PASS archived config files: 12/12")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--archive", type=Path, default=ROOT / "SonicPad-S1Pro.zip")
    args = parser.parse_args()
    entries = restore(args.archive)
    if args.live:
        live(entries)
