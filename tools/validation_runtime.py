"""Trusted Windows build and per-attempt launcher for the isolated structural check."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

from windows_media_sandbox import profile, run_digest, run_probe
from run_private_archive import PINS, binary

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
def worker_scope(work, executable, *, runtime_tree=None):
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
        acl(work/"input.bin", "/grant:r", f"*{sid_text}:(R)")
        if runtime_tree is None:
            acl(executable, "/grant:r", f"*{sid_text}:(RX)")
            yield sid, folder
        else:
            acl(runtime_tree, "/grant:r", f"*{sid_text}:(OI)(CI)RX")
            try:
                yield sid, folder
            finally:
                acl(runtime_tree, "/remove:g", f"*{sid_text}")

def validate_sample(stage, data):
    if not 1 <= len(data) <= (1 << 20):
        raise ValueError("Invalid input size")
    exe = stage/"validate.exe"
    shutil.copyfile(stage.parent/"validate.exe", exe)
    with (stage/"input.bin").open("xb") as staged:
        staged.write(data)
    with worker_scope(stage, exe) as (sid, folder):
        return run_probe(exe, [], sid, folder, 5000)


def decoded_samples_match(stage, data):
    if not 46 <= len(data) <= (1 << 20) or len(data) % 2:
        return False
    tool = "ffmpeg-9.0.2"
    exe = stage/"ffmpeg.exe"
    shutil.copyfile(binary(tool), exe)
    with exe.open("rb") as staged:
        if hashlib.file_digest(staged, "sha256").hexdigest() != PINS[tool]["binarySha256"]:
            raise RuntimeError("Decoder build mismatch")
    with (stage/"input.bin").open("xb") as staged:
        staged.write(data)
    # The structural worker already verified the canonical 44-byte header.
    # Compare all PCM samples against the independent, pre-decoder source.
    expected = b"SHA256="+hashlib.sha256(memoryview(data)[44:]).hexdigest().encode("ascii")
    arguments = ["-nostdin", "-hide_banner", "-loglevel", "error", "-xerror", "-abort_on", "empty_output",
                 "-filter_threads", "1", "-threads", "1", "-err_detect", "explode",
                 "-protocol_whitelist", "file", "-format_whitelist", "wav", "-codec_whitelist", "pcm_s16le",
                 "-f", "wav", "-c:a", "pcm_s16le", "-i", "input.bin",
                 "-map", "0:a:0", "-c:a", "pcm_s16le", "-threads", "1",
                 "-f", "hash", "-hash", "sha256", "-protocol_whitelist", "pipe", "pipe:1"]
    with worker_scope(stage, exe) as (sid, folder):
        status, line = run_digest(exe, arguments, sid, folder, 5000)
    return status == 0 and line in (expected+b"\n", expected+b"\r\n")


if __name__ == "__main__":
    try:
        stage = Path(sys.argv[1]).resolve(strict=True)
        data = sys.stdin.buffer.read((1 << 20)+1)
        operation = sys.argv[2] if len(sys.argv) > 2 else "structure"
        if operation == "decode":
            # A structure-only launcher returns 0. Only this receipt attests
            # to a completed comparison of the decoded samples.
            sys.exit(42 if decoded_samples_match(stage, data) else 41)
        if operation != "structure":
            sys.exit(41)
        status = validate_sample(stage, data)
        sys.exit(status if status in (0, 40) else 41)
    except Exception:
        sys.exit(41)
