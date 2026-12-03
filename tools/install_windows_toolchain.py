"""Install the pinned M1 tools for the current Windows user. No services are started."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import tempfile
import urllib.request
import zipfile


def install(root, name, pin):
    target = root / name
    marker = ".legasee-archive-sha256"
    if target.exists():
        if ((target / marker).is_file()
                and (target / marker).read_text().strip() == pin["sha256"]
                and (target / pin["binary"]).is_file()):
            print(f"{name}: already installed", flush=True)
            return
        raise RuntimeError(f"Existing directory requires inspection: {target}")

    print(f"{name}: downloading", flush=True)
    with tempfile.TemporaryDirectory(dir=root, prefix="install-") as scratch:
        work = Path(scratch).resolve()
        if work.parent != root or target.resolve().parent != root:
            raise RuntimeError("Unexpected installation path")
        archive = work / "download.zip"
        with urllib.request.urlopen(pin["url"], timeout=120) as src, archive.open("xb") as dst:
            shutil.copyfileobj(src, dst, length=1024 * 1024)
        with archive.open("rb") as src:
            if hashlib.file_digest(src, "sha256").hexdigest() != pin["sha256"]:
                raise ValueError(f"{name}: archive checksum mismatch")
        content = work / "payload"
        content.mkdir()
        with zipfile.ZipFile(archive) as package:
            for entry in package.infolist():
                member = Path(entry.filename)
                if (member.anchor or ".." in member.parts or ":" in entry.filename
                        or not (content / member).resolve().is_relative_to(content)):
                    raise ValueError(f"{name}: unsafe archive path")
            package.extractall(content)
        if not (content / pin["binary"]).is_file():
            raise ValueError(f"{name}: expected binary missing")
        (content / marker).write_text(pin["sha256"] + "\n", encoding="ascii")
        content.rename(target)
    print(f"{name}: installed", flush=True)


if __name__ == "__main__":
    if os.name != "nt" or platform.machine().lower() not in ("amd64", "x86_64"):
        raise SystemExit("These archives require x64 Windows.")
    root = (Path(os.environ["LOCALAPPDATA"]) / "legasee-art" / "toolchains").resolve()
    root.mkdir(parents=True, exist_ok=True)
    pins = json.loads(Path(__file__).with_name("windows-toolchain.json").read_text())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scanner-only", action="store_true", help="Install only the optional local malware scanner")
    args = parser.parse_args()
    for name, pin in pins.items():
        if bool(pin.get("optional")) == args.scanner_only:
            install(root, name, pin)
