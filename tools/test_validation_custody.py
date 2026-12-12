"""D-11 acceptance with a broker-side terminal and disposable operator-side uploads."""
import argparse
import _winapi
import base64
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
import uuid
import winreg

from run_private_archive import API, binary, stop_tree
from test_private_archive import Browser
from validation_service import (KEY_DIR, KEY_NAME, SYSTEM, MissingWrappingKey, acl, current_sid, invoke,
                                private_directory, read_operator_config, read_service_config, run_service,
                                verify_key_permissions)

PHASES = ("first", "restart", "missing", "revoked")
THIS_SCRIPT = Path(__file__).resolve()


def publish(path, value):
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(value), encoding="utf-8")
    pending.replace(path)


def wait_for(path, config_path, timeout=240):
    deadline = time.monotonic()+timeout
    while not path.is_file():
        if not config_path.exists() or time.monotonic() >= deadline:
            raise RuntimeError(f"Custody handoff ended while waiting for {path.name}")
        time.sleep(0.25)
    return json.loads(path.read_bytes())


def probe_access(challenge, protected):
    # Positive CurrentUser control on both sides. A provider/setup error must
    # never count as a successful denial. Never return the opened test bytes.
    script = """$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Security
$p=[Security.Cryptography.ProtectedData]
$d=[Console]::In.ReadToEnd() | ConvertFrom-Json
$b=[Convert]::FromBase64String($d.challenge)
$own=$p::Protect($b,$null,'CurrentUser')
if ([Convert]::ToBase64String($p::Unprotect($own,$null,'CurrentUser')) -cne $d.challenge) {exit 2}
$probe=[Convert]::FromBase64String($d.protected)
try {$opened=$p::Unprotect($probe,$null,'CurrentUser')}
catch [Security.Cryptography.CryptographicException] {
    $code=$_.Exception.GetBaseException().HResult
    if ($code -notin @(-2146893813,-2147024883)) {exit 3}
    [Console]::Write('denied'); exit 0
}
if ($opened.Length -eq 0) {exit 4}
[Array]::Clear($opened,0,$opened.Length)
[Console]::Write('opened')"""
    proc = subprocess.run([SYSTEM/"WindowsPowerShell/v1.0/powershell.exe", "-NoProfile", "-NonInteractive",
                           "-Command", script], input=json.dumps(dict(challenge=challenge, protected=protected)),
                          capture_output=True, text=True, timeout=15)
    if proc.returncode:
        raise RuntimeError("DPAPI canary or positive control failed")
    return proc.stdout


def issue_probe(node, challenge):
    # Use the same initializer as the actual service and a fresh unused
    # RSA key. Its public half is never offered to intake.
    with tempfile.TemporaryDirectory(prefix="legasee-custody-probe-") as tmp:
        work = Path(tmp)
        private_directory(work, current_sid())
        key = work/KEY_NAME
        invoke(node, "init", keyFile=str(key))
        sealed = base64.b64encode(key.read_bytes()).decode("ascii")
        if probe_access(challenge, sealed) != "opened":
            raise RuntimeError("Broker failed to open its own disposable key")
        return sealed


def profile_key(sid):
    # Derive the target independently. Never open a path supplied in a probe.
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList" + "\\" + sid) as entry:
        profile = Path(os.path.expandvars(winreg.QueryValueEx(entry, "ProfileImagePath")[0]))
    if not profile.is_absolute() or not profile.drive.endswith(":"):
        raise RuntimeError("Custody test requires a local Windows profile")
    return profile/"AppData/Local/legasee-art/validation-keys"/KEY_NAME


def windows_read_error(path):
    """Return the native file-open error, or zero if the caller can open it."""
    # Allow other readers, writers and deletion. This probe requests read
    # access and never reads key bytes, even if a key ACL is misconfigured.
    share_read_write_delete = 1 | 2 | 4
    try:
        handle = _winapi.CreateFile(str(path), _winapi.GENERIC_READ, share_read_write_delete,
                                    0, _winapi.OPEN_EXISTING, 0, 0)
    except OSError as error:
        return error.winerror
    _winapi.CloseHandle(handle)
    return 0


def check_file_probe_controls(sample):
    if windows_read_error(sample) != 0 or windows_read_error(sample.with_suffix(".missing")) != 2:
        raise RuntimeError("Readable or missing file misclassified by key ACL probe")
    exclusive = _winapi.CreateFile(str(sample), _winapi.GENERIC_READ, 0, 0, _winapi.OPEN_EXISTING, 0, 0)
    try:
        if windows_read_error(sample) != 32:  # ERROR_SHARING_VIOLATION
            raise RuntimeError("Sharing violation misclassified by key ACL probe")
    finally:
        _winapi.CloseHandle(exclusive)


def run_step(config_path, operator_sid, phase, fixture):
    sid = current_sid()
    if fixture:
        config = read_operator_config(config_path, sid, sid)
        if config["mode"] != "custody-fixture":
            raise RuntimeError("Invalid same-profile fixture")
        key_dir = config_path.parent/"fixture-key"
    else:
        config = read_service_config(config_path, operator_sid, sid)
        if config["mode"] != "custody-test":
            raise RuntimeError("Expected custody-test configuration")
        key_dir = KEY_DIR
    node = binary("node-24.23.0")
    if phase == "missing":
        # A fresh service starts with its genuine public descriptor and a
        # missing private key. Never move or remove the custodian's actual key.
        with tempfile.TemporaryDirectory(prefix="legasee-missing-key-") as tmp:
            empty = Path(tmp)
            private_directory(empty, sid)
            (empty/"identity.json").write_bytes((key_dir/"identity.json").read_bytes())
            try:
                run_service(node, config, empty, config_path, once=True)
            except MissingWrappingKey:
                if not (empty/KEY_NAME).exists():
                    return "missing"
            raise RuntimeError("Missing key was accepted or recreated")
    return run_service(node, config, key_dir, config_path, once=True)


def child_step(config_path, operator_sid, phase, *, fixture=False):
    child = subprocess.run([sys.executable, "-B", THIS_SCRIPT, "fixture-step" if fixture else "step",
                            config_path, "--operator-sid", operator_sid, "--phase", phase],
                           capture_output=True, text=True, timeout=225)
    if child.returncode:
        raise RuntimeError(f"Key service failed in {phase}")
    return child.stdout.strip()


def reply_path(config):
    run_id = uuid.UUID(config["runId"])
    return profile_key(config["brokerSid"]).parent/("acceptance-"+str(run_id))


@contextmanager
def broker_replies(config):
    # Each side writes only under its own profile. The operator's handoff
    # can never redirect a broker write, even if its directory is replaced.
    reply = reply_path(config)
    reply.mkdir()
    try:
        private_directory(reply, config["brokerSid"])
        acl(reply, "/grant:r", f"*{config['operatorSid']}:(OI)(CI)RX")
        yield reply
    finally:
        for name in ("ready", *PHASES):
            for suffix in (".json", ".tmp"):
                (reply/(name+suffix)).unlink(missing_ok=True)
        reply.rmdir()


def broker(config_path, operator_sid):
    sid = current_sid()
    config = read_service_config(config_path, operator_sid, sid)
    if config["mode"] != "custody-test":
        raise RuntimeError("Expected custody-test configuration")
    if (KEY_DIR/KEY_NAME != profile_key(sid)
            or json.loads((KEY_DIR/"identity.json").read_bytes()) != dict(brokerSid=sid, publicKey=config["publicKey"])):
        raise RuntimeError("Unexpected service profile or key identity")
    verify_key_permissions(KEY_DIR, sid)
    key_file = KEY_DIR/KEY_NAME
    original = hashlib.sha256(key_file.read_bytes()).digest()
    root = config_path.parent
    with broker_replies(config) as reply:
        probe = issue_probe(binary("node-24.23.0"), config["challenge"])
        publish(reply/"ready.json", dict(challenge=config["challenge"], canary=probe))
        for phase in PHASES:
            if wait_for(root/(phase+".json"), config_path) != phase:
                raise RuntimeError("Unexpected custody phase")
            result = child_step(config_path, operator_sid, phase)
            if hashlib.sha256(key_file.read_bytes()).digest() != original:
                raise RuntimeError("Wrapping key changed during acceptance")
            publish(reply/(phase+".json"), result)
        deadline = time.monotonic()+60
        while config_path.exists() and not (root/"finished.json").exists() and time.monotonic() < deadline:
            time.sleep(0.25)


def check_fixture_boundaries(root, config_path, sid):
    try:
        read_service_config(config_path, sid, sid)
    except ValueError as err:
        if str(err) != "Separate operator and broker Windows profiles are required":
            raise
    else:
        raise RuntimeError("Single identity accepted by dedicated-service entry point")
    invalid = root/"public-fixture.json"
    publish(invalid, dict(operatorSid=sid, brokerSid=sid))
    acl(invalid, "/grant", "*S-1-1-0:(R)")
    try:
        read_operator_config(invalid, sid, sid)
    except ValueError as err:
        if str(err) != "Untrusted or unreadable operator configuration":
            raise
    else:
        raise RuntimeError("Broadly readable configuration accepted")
    sample_dir = root/"acl-sample"
    sample_dir.mkdir()
    sample = sample_dir/KEY_NAME
    sample.write_bytes(b"synthetic ACL sample")
    check_file_probe_controls(sample)
    verify_key_permissions(sample_dir, sid)
    acl(sample, "/grant", "*S-1-1-0:(R)")
    try:
        verify_key_permissions(sample_dir, sid)
    except ValueError as err:
        if str(err) != "Unexpected wrapping key owner or permissions":
            raise
    else:
        raise RuntimeError("Broadly readable wrapping key accepted")
    print("PASS single identity and overbroad configuration/key permissions rejected", flush=True)


def verify_custody(mode, work, node, config, origin, issuer, users, sql):
    fixture = mode == "custody-fixture"
    root = work/"custody"
    root.mkdir(exist_ok=True)
    config_path = root/"config.json"
    sid = config["brokerSid"]
    if not fixture:
        acl(work, "/grant:r", f"*{sid}:(X)")
        acl(root, "/grant:r", f"*{sid}:(OI)(CI)RX")
    challenge = base64.b64encode(secrets.token_bytes(32)).decode("ascii")
    config = dict(config, mode=mode, challenge=challenge, runId=str(uuid.uuid4()))
    publish(config_path, config)
    if fixture:
        check_fixture_boundaries(root, config_path, sid)
        if probe_access(challenge, issue_probe(node, challenge)) != "opened":
            raise RuntimeError("Same-profile positive control failed")
        key_file = root/"fixture-key"/KEY_NAME
        original = hashlib.sha256(key_file.read_bytes()).digest()
    else:
        reply = reply_path(config)
        print(f'Dienstkonto / Broker terminal: python -B tools/test_validation_custody.py broker "{config_path}" '
              f'--operator-sid {config["operatorSid"]}', flush=True)
        ready = wait_for(reply/"ready.json", config_path, timeout=600)
        if ready["challenge"] != challenge or probe_access(challenge, ready["canary"]) != "denied":
            raise RuntimeError("Cross-account DPAPI denial was not established")
        open_error = windows_read_error(profile_key(sid))
        if open_error != _winapi.ERROR_ACCESS_DENIED:
            raise RuntimeError(f"Expected Windows access denial on broker key (received {open_error})")
        print("PASS operator key-file read denied and broker DPAPI canary rejected", flush=True)

    def execute(phase):
        if fixture:
            result = child_step(config_path, config["operatorSid"], phase, fixture=True)
            if hashlib.sha256(key_file.read_bytes()).digest() != original:
                raise RuntimeError("Fixture key changed")
            return result
        publish(root/(phase+".json"), phase)
        return wait_for(reply/(phase+".json"), config_path)

    for phase in PHASES[:3]:
        with subprocess.Popen([node, API/"local/browser-test.mjs"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, text=True) as browser:
            try:
                browser.stdin.write(json.dumps(dict(origin=origin, issuer=issuer, users=users[:1], workspaceLabel="Custody "+phase,
                                                    custody="pending" if phase=="missing" else "match")))
                browser.stdin.close()
                deadline = time.monotonic()+60
                while True:
                    row = sql("SELECT u.workspace_id,u.id,u.owner_id FROM legasee.upload_session u "
                              "JOIN legasee.validation_job j ON j.media_id=u.media_id WHERE j.state='queued';")
                    if row:
                        workspace, upload, owner = map(uuid.UUID, row.split("|"))
                        break
                    if browser.poll() is not None:
                        raise RuntimeError("Custody browser exited before queuing the upload")
                    if time.monotonic() >= deadline:
                        raise RuntimeError("Browser did not queue its upload")
                    time.sleep(0.3)
                expected = "missing" if phase == "missing" else "completed"
                if execute(phase) != expected:
                    raise RuntimeError(f"Unexpected key service result in {phase}")
                if browser.wait(timeout=45) != 0:
                    raise RuntimeError(f"Browser did not confirm the expected outcome in {phase}")
                session = json.loads(browser.stdout.read())[0]
            finally:
                stop_tree(browser)
        client = Browser(origin)
        client.cookie, client.csrf = session["cookie"], session["csrf"]
        route = f"workspaces/{workspace}/uploads/{upload}"
        status = client.api(route)
        if status["state"] != "quarantined" or status["validation"] != (None if phase == "missing" else "pcm_match"):
            raise RuntimeError(f"Unexpected authorized upload status in {phase}")
        if phase != "missing":
            print(f"PASS browser WAV result from {phase} service process", flush=True)

    # The last upload is still pending. Revoke its actual owner's membership
    # before the next process can claim it. Check the stored terminal outcome.
    def job_state():
        return sql(f"SELECT j.state,j.attempt,j.verdict IS NULL,u.phase FROM legasee.validation_job j "
                   f"JOIN legasee.upload_session u ON u.media_id=j.media_id WHERE u.id='{upload}';")
    if job_state() != "queued|0|t|quarantined":
        raise RuntimeError("Missing key altered the queued job")
    sql(f"UPDATE legasee.workspace_member SET state='suspended' WHERE workspace_id='{workspace}' AND account_id='{owner}';")
    client.api(route, status=404)
    if execute("revoked") != "idle" or job_state() != "cancelled|0|t|quarantined":
        raise RuntimeError("Revoked upload acquired a verdict")
    if sql("SELECT count(*) FROM legasee.outbox_event WHERE event_type='media.validation_completed';") != "2":
        raise RuntimeError("Unexpected number of verdict events")
    if sql("SELECT count(*) FROM legasee.validation_job WHERE pcm_decode_recipe=1;") != "2":
        raise RuntimeError("Missing PCM decode evidence")
    label = "single-profile fixture" if fixture else "two-account acceptance"
    if not fixture:
        publish(root/"finished.json", True)
    print(f"PASS {label}: restart, missing key and revocation", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["broker", "step", "fixture-step"])
    parser.add_argument("config", type=Path)
    parser.add_argument("--operator-sid", required=True)
    parser.add_argument("--phase", choices=PHASES)
    args = parser.parse_args()
    if args.action == "broker":
        broker(args.config, args.operator_sid)
    elif args.phase:
        print(run_step(args.config, args.operator_sid, args.phase, args.action == "fixture-step"))
    else:
        parser.error("--phase is required for a single step")
