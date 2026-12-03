"""Trusted Windows build and per-attempt launcher for the isolated structural check."""
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import subprocess
import sys

from windows_media_sandbox import profile, run_probe

ROOT = Path(__file__).resolve().parents[1]
SYSTEM = Path(os.environ["SystemRoot"]) / "System32"


def acl(path, *rules):
    subprocess.run([SYSTEM/"icacls.exe", path, *rules], check=True, capture_output=True, timeout=15)


def compile_worker(work, source, output):
    go = Path(os.environ["ProgramFiles"]) / "Go/bin/go.exe"
    env = {**os.environ, "GOENV": "off", "GOFLAGS": "", "GOTOOLCHAIN": "local", "GOWORK": "off",
           "GOOS": "windows", "GOARCH": "amd64", "CGO_ENABLED": "0", "GOPROXY": "off",
           "GOCACHE": str(work/"cache"), "GOTMPDIR": str(work)}
    version = subprocess.check_output([go, "version"], env=env, text=True).strip()
    if version != "go version go1.26.4 windows/amd64":
        raise RuntimeError("The synthetic probe requires Go 1.26.4 for Windows x64")
    executable = work/output
    subprocess.run([go, "build", "-trimpath", "-buildvcs=false", "-o", executable,
                    ROOT/source], cwd=work, env=env, check=True, timeout=180)
    return executable


@contextmanager
def worker_scope(work, executable):
    with profile() as (name, sid, sid_text):
        packages = (Path(os.environ["LOCALAPPDATA"])/"Packages").resolve(strict=True)
        folder = (packages/name).resolve(strict=True)
        if folder.parent != packages or folder.name != name:
            raise RuntimeError("Unexpected temporary profile location")
        # This probe needs zero disk scratch. Restrict its newly created profile
        # before launch. The package SID is unique and never reused.
        # A child with a protected DACL may ignore the parent's inherited deny.
        # Address only this new profile and refuse to traverse reparse points.
        def inspection_failed(err):
            raise err
        for parent, directories, files in os.walk(folder, onerror=inspection_failed):
            for entry in [Path(parent), *(Path(parent)/s for s in directories+files)]:
                if entry.lstat().st_file_attributes & 0x400 or not entry.resolve().is_relative_to(folder):
                    raise RuntimeError("Unexpected link in new probe profile")
            acl(Path(parent), "/deny", f"*{sid_text}:(OI)(CI)(WD,AD,WEA,WA,DC,D,WDAC,WO)")
            for file in files:
                acl(Path(parent)/file, "/deny", f"*{sid_text}:(WD,AD,WEA,WA,DC,D,WDAC,WO)")
        acl(work, "/grant:r", f"*{sid_text}:(RX)")
        acl(executable, "/grant:r", f"*{sid_text}:(RX)")
        acl(work/"input.bin", "/grant:r", f"*{sid_text}:(R)")
        yield sid, folder

def validate_sample(stage, data):
    if not 1 <= len(data) <= (1 << 20):
        raise ValueError("Invalid input size")
    exe = stage/"validate.exe"
    shutil.copyfile(stage.parent/"validate.exe", exe)
    with (stage/"input.bin").open("xb") as staged:
        staged.write(data)
    with worker_scope(stage, exe) as (sid, folder):
        return run_probe(exe, [], sid, folder, 5000)


if __name__ == "__main__":
    try:
        stage = Path(sys.argv[1]).resolve(strict=True)
        status = validate_sample(stage, sys.stdin.buffer.read((1 << 20)+1))
        sys.exit(status if status in (0, 40) else 41)
    except Exception:
        sys.exit(41)
