"""Local synthetic key service for validation, screening and owner memory reads."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import csv
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from threading import Event

from local_malware_scan import ScannerAccessDenied, SignatureSnapshotUnavailable, check_snapshot
from validation_runtime import ROOT, SYSTEM, acl, compile_worker

BROKER = ROOT/"services/api/local/validation-broker.mjs"
KEY_DIR = Path(os.environ["LOCALAPPDATA"])/"legasee-art/validation-keys"
KEY_NAME = "intake-v1.dpapi"
CHECK_DESCRIPTOR = """function Confirm-Descriptor($a,$owner,$reader) {
$t=[Security.Principal.SecurityIdentifier]
if ($a.GetOwner($t).Value -ne $owner) {exit 1}
$raw=[Security.AccessControl.RawSecurityDescriptor]::new($a.GetSecurityDescriptorBinaryForm(),0)
if ($null -eq $raw.DiscretionaryAcl) {exit 1}
foreach ($r in $a.GetAccessRules($true,$true,$t)) {
  if ($r.AccessControlType -eq 'Allow' -and $r.IdentityReference.Value -notin @($owner,$reader,'S-1-5-18')) {exit 1}
}
}
"""


class MissingWrappingKey(RuntimeError):
    pass


def current_sid():
    info = subprocess.check_output([SYSTEM/"whoami.exe", "/user", "/fo", "csv", "/nh"], text=True)
    return next(csv.reader(info.splitlines()))[1]


def separate_profiles(operator, broker):
    pattern = r"S-1-5-21-(?:\d+-){3}\d+"
    if not all(re.fullmatch(pattern, sid) for sid in (operator, broker)) or broker == operator:
        raise ValueError("Separate operator and broker Windows profiles are required")


def private_directory(work, sid):
    if work.lstat().st_file_attributes & 0x400 or any(work.iterdir()):
        raise ValueError("Expected a newly created empty private directory")
    # Windows/Python may give a fresh temporary directory explicit allow
    # rules. Removing inheritance alone leaves those rules on its children.
    script = """$ErrorActionPreference='Stop'
$dir=[IO.DirectoryInfo]::new([Console]::In.ReadToEnd())
$acl=$dir.GetAccessControl()
$sid=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
if ($sid -ne $env:LEGASEE_OWNER -or $acl.GetOwner([Security.Principal.SecurityIdentifier]).Value -ne $sid) {exit 1}
$acl.SetSecurityDescriptorSddlForm("D:P(A;OICI;FA;;;$sid)(A;OICI;FA;;;SY)",[Security.AccessControl.AccessControlSections]::Access)
$dir.SetAccessControl($acl)"""
    proc = subprocess.run([SYSTEM/"WindowsPowerShell/v1.0/powershell.exe","-NoProfile","-NonInteractive","-Command",script],
                          input=str(work.resolve(strict=True)), text=True, capture_output=True, timeout=15,
                          env={**os.environ,"LEGASEE_OWNER":sid})
    if proc.returncode:
        raise RuntimeError("Could not restrict the new private directory")


def invoke(node, action, **fields):
    r = subprocess.run([node, BROKER], input=json.dumps(dict(action=action, **fields)), text=True,
                       capture_output=True, timeout=145 if action=="scan" else 40)
    if r.returncode:
        raise RuntimeError("Validation broker operation failed")
    return r.stdout


def process_job(node, action, options):
    if action == "scan":
        # A long-lived service may outlive its startup snapshot. Check before
        # starting the broker, which claims the next upload as its first step.
        check_snapshot(Path(options["work"])/"scanner"/"definitions", options["signatures"]["daily"])
    return invoke(node, action, **options)


def prepare(work, key_file, config, *, screening=False):
    if not key_file.is_file():
        raise MissingWrappingKey("Missing versioned wrapping key")
    for port in (config["dbPort"], config["storePort"]):
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("Invalid local service port")
    extra = {}
    if screening:
        from local_malware_scan import prepare_scanner
        extra = dict(scanLauncher=str(ROOT/"tools/local_malware_scan.py"), signatures=prepare_scanner(work))
    else:
        compile_worker(work, "services/validator/wave_windows.go", "validate.exe")
    return dict(dbPort=config["dbPort"], dbPassword=config["dbPassword"], storePort=config["storePort"],
                reader=config["reader"], publicKey=config["publicKey"], keyFile=str(key_file),
                python=sys.executable, launcher=str(ROOT/"tools/validation_runtime.py"), work=str(work), **extra)


def verify_key_permissions(key_dir, sid):
    key = key_dir/KEY_NAME
    try:
        attributes = key.lstat().st_file_attributes
    except FileNotFoundError:
        raise MissingWrappingKey("Missing versioned wrapping key") from None
    if (attributes | key_dir.lstat().st_file_attributes) & 0x400:
        raise ValueError("Unexpected link in wrapping key path")
    script = "$ErrorActionPreference='Stop'\n" + CHECK_DESCRIPTOR + """
$key=[IO.FileInfo]::new([Console]::In.ReadToEnd())
Confirm-Descriptor $key.Directory.GetAccessControl() $env:LEGASEE_OWNER $env:LEGASEE_OWNER
Confirm-Descriptor $key.GetAccessControl() $env:LEGASEE_OWNER $env:LEGASEE_OWNER"""
    proc = subprocess.run([SYSTEM/"WindowsPowerShell/v1.0/powershell.exe","-NoProfile","-NonInteractive","-Command",script],
                          input=str(key), text=True, capture_output=True, timeout=15, env={**os.environ,"LEGASEE_OWNER":sid})
    if proc.returncode:
        raise ValueError("Unexpected wrapping key owner or permissions")


@contextmanager
def memory_reader(node, config, key_file):
    options = dict(action="read", python=sys.executable, dbPort=config["dbPort"], dbPassword=config["dbPassword"],
                   publicKey=config["publicKey"], keyFile=str(key_file))
    with subprocess.Popen([node, BROKER], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        try:
            proc.stdin.write(json.dumps(options).encode("utf-8"))
            proc.stdin.close()
            yield proc
            if proc.poll() is not None:
                raise RuntimeError("Memory reader stopped")
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=10)


def consume(node, options, stop, *, fail_fast, rendezvous=None, action="run"):
    while not stop.is_set() and (rendezvous is None or rendezvous.exists()):
        try:
            result = process_job(node, action, options)
        except RuntimeError:
            if fail_fast:
                raise
            print("Medienprüfung vorübergehend fehlgeschlagen / Validation temporarily unavailable", flush=True)
            result = "error"
        if result == "unavailable":
            print("Malwareprüfung ausstehend / Malware scan pending", flush=True)
        if result != "completed":
            stop.wait(2 if result == "error" else 0.4)


@contextmanager
def fixture_consumer(work, node, keys, config):
    # Test-only identity. All inputs, keys, and the database are disposable.
    stage = work/"validation"
    stage.mkdir()
    key_file = stage/KEY_NAME
    pub = invoke(node, "init", keyFile=str(key_file), fixturePem=keys["privateKey"])
    if pub != keys["publicKey"]:
        raise RuntimeError("Fixture key mismatch")
    options = prepare(stage, key_file, config)
    scan_options = None
    def validate_one(*, legacy_receipt=False, screen=False, during_scan=None):
        nonlocal scan_options
        if during_scan is not None:
            # A test-only delayed detection exercises a real authorization race.
            with tempfile.TemporaryDirectory(dir=stage) as tmp:
                barrier = Path(tmp)
                launcher = barrier/"delayed_detection.py"
                launcher.write_text(
                    "from pathlib import Path\nimport sys,time\n"
                    "base=Path(__file__).parent\nsys.stdin.buffer.read(1048577)\n"
                    "(base/'started').touch()\ndeadline=time.monotonic()+25\n"
                    "while not (base/'resume').exists() and time.monotonic()<deadline: time.sleep(0.05)\n"
                    "sys.exit(44 if (base/'resume').exists() else 41)\n", encoding="ascii")
                with ThreadPoolExecutor(max_workers=1) as pool:
                    future = pool.submit(invoke,node,"scan",**options,scanLauncher=str(launcher),
                                         signatures={"daily":1,"databaseSha256":"a"*64})
                    try:
                        deadline = time.monotonic()+20
                        while not (barrier/"started").exists():
                            if future.done() or time.monotonic()>=deadline:
                                raise AssertionError("Delayed detection fixture did not start")
                            time.sleep(0.05)
                        during_scan()
                    finally:
                        (barrier/"resume").touch()
                    return future.result()
        if screen:
            if scan_options is None:
                scan_options = prepare(stage, key_file, config, screening=True)
            return process_job(node, "scan", scan_options)
        if legacy_receipt:
            # Fault injection confined to this synthetic supervisor. Simulate
            # the old launcher's success code for a structure-only check.
            legacy = stage/"receipt_fixture.py"
            legacy.write_text("import sys\nsys.stdin.buffer.read(1048577)\nsys.exit(0)\n", encoding="ascii")
            return invoke(node, "run", **{**options, "launcher":str(legacy)})
        return invoke(node, "run", **options)
    stop = Event()
    with ThreadPoolExecutor(max_workers=1) as pool:
        task = pool.submit(consume, node, options, stop, fail_fast=True)
        try:
            yield validate_one
        finally:
            stop.set()
            task.result()


def read_operator_config(config_path, operator_sid, sid):
    shell = SYSTEM/"WindowsPowerShell/v1.0/powershell.exe"
    check_acl = "$ErrorActionPreference='Stop'\n" + CHECK_DESCRIPTOR + """
$f=[IO.File]::Open([Console]::In.ReadToEnd(),'Open','Read','Read')
try {
if ($f.Length -gt 16384) {exit 1}
Confirm-Descriptor $f.GetAccessControl() $env:LEGASEE_OPERATOR $env:LEGASEE_BROKER
$reader=[IO.StreamReader]::new($f,[Text.Encoding]::UTF8)
[Console]::Write($reader.ReadToEnd())
} finally {$f.Dispose()}"""
    proc = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", check_acl],
                          input=str(config_path.resolve(strict=True)), text=True, capture_output=True, timeout=15,
                          env={**os.environ, "LEGASEE_OPERATOR": operator_sid, "LEGASEE_BROKER": sid})
    if proc.returncode:
        raise ValueError("Untrusted or unreadable operator configuration")
    config = json.loads(proc.stdout)
    if config["operatorSid"] != operator_sid or config["brokerSid"] != sid:
        raise ValueError("Unexpected configuration identities")
    return config


def read_service_config(config_path, operator_sid, sid):
    separate_profiles(operator_sid, sid)
    return read_operator_config(config_path, operator_sid, sid)


def run_service(node, config, key_dir, rendezvous, *, once=False, screening=False, reading=False):
    sid = current_sid()
    identity = json.loads((key_dir/"identity.json").read_bytes())
    if identity != dict(brokerSid=sid, publicKey=config["publicKey"]) or config["brokerSid"] != sid:
        raise ValueError("Key identity or operator mismatch")
    verify_key_permissions(key_dir, sid)
    if reading:
        with memory_reader(node, config, key_dir/KEY_NAME) as proc:
            while rendezvous.exists() and proc.poll() is None:
                time.sleep(0.5)
        return
    with tempfile.TemporaryDirectory(prefix="legasee-validator-") as tmp:
        work = Path(tmp).resolve()
        private_directory(work, sid)
        options = prepare(work, key_dir/KEY_NAME, config, screening=screening)
        if screening:
            from local_malware_scan import check_host
            check_host(work)
        action = "scan" if screening else "run"
        if once:
            return process_job(node, action, options)
        consume(node, options, Event(), fail_fast=False, rendezvous=rendezvous, action=action)


def service():
    from run_private_archive import binary
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("init")
    for action in ("serve","screen","read"):
        command = commands.add_parser(action)
        command.add_argument("config", type=Path)
        command.add_argument("--operator-sid", required=True)
    args = parser.parse_args()
    sid, node = current_sid(), binary("node-24.23.0")
    if args.action == "init":
        KEY_DIR.mkdir(parents=True, exist_ok=False)
        private_directory(KEY_DIR, sid)
        pub = invoke(node, "init", keyFile=str(KEY_DIR/KEY_NAME))
        descriptor = json.dumps(dict(brokerSid=sid, publicKey=pub))
        (KEY_DIR/"identity.json").write_text(descriptor, encoding="utf-8")
        print(descriptor)
        return
    config = read_service_config(args.config, args.operator_sid, sid)
    run_service(node, config, KEY_DIR, args.config, screening=args.action=="screen", reading=args.action=="read")


if __name__ == "__main__":
    try:
        service()
    except (SignatureSnapshotUnavailable, ScannerAccessDenied) as error:
        sys.exit(str(error))
