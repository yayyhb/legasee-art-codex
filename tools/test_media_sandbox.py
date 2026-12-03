"""D-15 host acceptance, synthetic probe only. Windows x64, offline Go build."""
import csv
import io
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile
import wave
from unittest.mock import patch

from windows_media_sandbox import profile, run_probe
from validation_runtime import SYSTEM, acl, compile_worker, worker_scope


def pcm_fixture(data):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as stream:
        stream.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        stream.writeframes(data)
    return buffer.getvalue()


def verify_wave(work, validator):
    good = pcm_fixture(bytes(range(128)))
    wrong_rate = good[:24]+(48000).to_bytes(4, "little")+good[28:]
    cases = ((good, 0), (pcm_fixture(bytes((1 << 20)-44)), 0),
             (good[:-2], 40), (wrong_rate, 40), (b"text labelled as audio"*8, 40),
             (good+b"tail", 40), (pcm_fixture(b""), 40), (pcm_fixture(bytes((1 << 20)-42)), 40))
    for sample, expected in cases:
        with tempfile.TemporaryDirectory(dir=work, prefix="attempt-") as tmp:
            stage = Path(tmp)
            exe = stage/"validate.exe"
            shutil.copyfile(validator, exe)
            staged = stage/"input.bin"
            staged.write_bytes(sample)
            with worker_scope(stage, exe) as (sid, folder):
                status = run_probe(exe, [], sid, folder, 5000)
            if status != expected or staged.read_bytes() != sample:
                raise RuntimeError(f"Unexpected PCM verdict or changed input (exit {status})")
    print("PASS two accepted PCM fixtures, six rejections and byte-exact inputs", flush=True)


def verify():
    with tempfile.TemporaryDirectory(prefix="legasee-lpac-") as tmp:
        work = Path(tmp).resolve()
        identity = subprocess.check_output([SYSTEM/"whoami.exe", "/user", "/fo", "csv", "/nh"], text=True)
        owner = next(csv.reader(identity.splitlines()))[1]
        if not re.fullmatch(r"S-1-(?:\d+-)+\d+", owner):
            raise RuntimeError("Cannot identify fixture owner")
        acl(work, "/inheritance:r", "/grant:r", f"*{owner}:(OI)(CI)F", "*S-1-5-18:(OI)(CI)F")
        exe = compile_worker(work, "tools/fixtures/confinement_windows.go", "probe.exe")
        validator = compile_worker(work, "services/validator/wave_windows.go", "validate.exe")
        for name in ("input.bin", "peer.bin", "broker.bin", "all-apps.bin"):
            (work/name).write_bytes(b"synthetic input")
        acl(work/"all-apps.bin", "/grant:r", "*S-1-15-2-1:(R)")
        with profile() as (_, _, peer_sid), worker_scope(work, exe) as (sid, folder), socket.socket() as listener:
            acl(work/"peer.bin", "/grant:r", f"*{peer_sid}:(R)")
            listener.bind(("127.0.0.1", 0))
            listener.listen(2)
            port = listener.getsockname()[1]
            subprocess.run([exe, "loopback-control", str(port)], check=True, timeout=5)
            with listener.accept()[0]:
                pass
            with patch.dict(os.environ, {"LEGASEE_PROBE_SENTINEL": "synthetic"}):
                profile_paths = [parent for parent, _, _ in os.walk(folder)]
                status = run_probe(exe, ["bounds", *profile_paths], sid, folder, 10000)
            if status != 0:
                if isinstance(status, int) and 100000 <= status < 100000+65536*len(profile_paths):
                    index, error = divmod(status-100000, 65536)
                    relative = Path(profile_paths[index]).relative_to(folder)
                    raise RuntimeError(f"Profile write probe at {relative}: Win32 {error} (0 means writable)")
                raise RuntimeError(f"Confinement probe failed (fixed exit code {status})")
            if (work/"unwanted.tmp").exists() or any(folder.rglob("unwanted.tmp")):
                raise RuntimeError("Write probe left a file on disk")
            print("PASS LPAC token, scoped reads, write denials, process and memory limits", flush=True)
            network = run_probe(exe, ["loopback", str(port)], sid, folder, 5000)
            if network == 28:
                print("Loopback unreachable: Windows rejected Winsock initialization (10107)", flush=True)
            elif network == 0:
                print("Loopback unreachable: Windows denied socket access (10013)", flush=True)
            else:
                raise RuntimeError(f"Unexpected network probe result ({network})")
            listener.settimeout(0.2)
            try:
                connection, _ = listener.accept()
            except TimeoutError:
                pass
            else:
                connection.close()
                raise RuntimeError("Isolated process reached the listener")
        with worker_scope(work, exe) as (sid, folder):
            if run_probe(exe, ["sleep"], sid, folder, 1500) is not None:
                raise RuntimeError("Sleeping worker did not reach wall-time cutoff")
        with worker_scope(work, exe) as (sid, folder):
            status = run_probe(exe, ["cpu"], sid, folder, 15000)
            if status != "cpu_limit":
                raise RuntimeError(f"CPU-bound worker did not signal the job limit ({status})")
        print("PASS job termination at wall and CPU time limits", flush=True)
        verify_wave(work, validator)


if __name__ == "__main__":
    verify()
