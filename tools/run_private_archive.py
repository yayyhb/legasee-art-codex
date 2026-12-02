"""Windows x64: run the disposable WF-01 integration test or interactive demo."""
import argparse
from contextlib import ExitStack
import getpass
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "services/api"
TOOLS = Path(os.environ["LOCALAPPDATA"]) / "legasee-art/toolchains"
PINS = json.loads((ROOT / "tools/windows-toolchain.json").read_bytes())


def binary(name):
    return TOOLS / name / PINS[name]["binary"]


def ports():
    with ExitStack() as stack:
        sockets = [stack.enter_context(socket.socket()) for _ in range(4)]
        for sock in sockets:
            sock.bind(("127.0.0.1", 0))
        return [sock.getsockname()[1] for sock in sockets]


def wait_http(url, proc, expected, seconds=100):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if proc.poll() is not None:
            raise RuntimeError(f"Local process exited before readiness (exit {proc.returncode})")
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                if r.status == expected:
                    return
        except urllib.error.HTTPError as e:
            if e.code == expected:
                return
        except (OSError, TimeoutError):
            pass
        time.sleep(0.35)
    raise RuntimeError("Timed out waiting for local service")


def stop_tree(proc):
    if proc.poll() is None:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=20)
        proc.wait(timeout=15)


def realm(issuer, client_origin, api_secret, client_secret, users):
    identities = []
    for login, subject, password in users:
        identities.append({"id":subject, "username":login, "enabled":True, "emailVerified":True,
                           "firstName":"Test", "lastName":"Fixture", "email":login+"@example.invalid",
                           "credentials":[{"type":"password","value":password,"temporary":False}]})
    return {"realm":issuer.rsplit("/",1)[1], "enabled":True, "sslRequired":"none",
            "registrationAllowed":False, "resetPasswordAllowed":False,
            "internationalizationEnabled":True, "supportedLocales":["de","en"], "defaultLocale":"de",
            "users":identities, "clients":[
                {"clientId":"legasee-api", "secret":api_secret, "publicClient":False,
                 "standardFlowEnabled":False, "directAccessGrantsEnabled":False},
                {"clientId":"legasee-local-client", "secret":client_secret, "publicClient":False,
                 "standardFlowEnabled":True, "directAccessGrantsEnabled":False, "implicitFlowEnabled":False,
                 "redirectUris":[client_origin+"/client/callback"],"webOrigins":[client_origin],
                 "attributes":{"pkce.code.challenge.method":"S256"},
                 "protocolMappers":[{"name":"private-api","protocol":"openid-connect",
                     "protocolMapper":"oidc-audience-mapper","config":{"included.client.audience":"legasee-api",
                     "access.token.claim":"true","id.token.claim":"false","introspection.token.claim":"true"}}]}]}


def run(mode):
    dbp, idp, apip, webp = ports()
    origin = f"http://127.0.0.1:{webp}"
    issuer = f"http://127.0.0.1:{idp}/realms/legasee-local"
    node = binary("node-24.23.0")
    pg = binary("postgresql-18.7-2").parent
    api_secret, client_secret, admin_pw, runtime_pw = [secrets.token_urlsafe(32) for _ in range(4)]
    users = []
    for login in ("fixture-a","fixture-b"):
        password = getpass.getpass(f"{login} – Testpasswort / test password (12+): ") if mode=="demo" else secrets.token_urlsafe(24)
        if len(password)<12:
            raise ValueError("Use at least 12 characters for each disposable test password.")
        users.append((login,str(uuid.uuid4()),password))
    subprocess.run([node, API/"node_modules/typescript/bin/tsc", "-p", API],check=True)
    scratch_root = Path(tempfile.gettempdir()).resolve()
    with tempfile.TemporaryDirectory(prefix="legasee-wf01-", dir=scratch_root) as tmp, ExitStack() as stack:
        work = Path(tmp).resolve()
        if work.parent != scratch_root or not work.name.startswith("legasee-wf01-"):
            raise RuntimeError("Unexpected disposable environment path")
        cluster = work/"db"
        def db_tool(name, *args):
            subprocess.run([pg/(name+".exe"),*args],check=True, stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
        pwfile = work/"pg-init-password"
        pwfile.write_text(admin_pw+"\n",encoding="ascii")
        db_tool("initdb","-D",cluster,"-U","fixture_admin","--auth=scram-sha-256","--pwfile",pwfile,
                "--no-locale","-E","UTF8")
        pwfile.unlink()
        def stop_db():
            if (cluster/"postmaster.pid").exists():
                db_tool("pg_ctl","-D",cluster,"-w","-m","fast","stop")
        stack.callback(stop_db)
        db_tool("pg_ctl","-D",cluster,"-w","-l",work/"postgres.log","-o",
                f"-h 127.0.0.1 -p {dbp} -c log_min_error_statement=panic -c log_error_verbosity=terse","start")
        def sql(statement):
            result = subprocess.run([pg/"psql.exe","-X","-qAt","-v","ON_ERROR_STOP=1","-h","127.0.0.1",
                "-p",str(dbp),"-U","fixture_admin","-d","postgres"],input=statement,encoding="utf-8",
                capture_output=True,env={**os.environ,"PGPASSWORD":admin_pw,"PGCLIENTENCODING":"UTF8"},timeout=30)
            if result.returncode:
                raise RuntimeError("Local fixture SQL failed: "+str(result.returncode))
            return result.stdout.strip()
        sql("CREATE ROLE legasee_schema NOLOGIN NOSUPERUSER NOBYPASSRLS; "
            f"CREATE ROLE legasee_api LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEROLE PASSWORD '{runtime_pw}';")
        sql((API/"migrations/001_private_archive.sql").read_text(encoding="utf-8"))
        for _, subject, _ in users:
            sql(f"INSERT INTO legasee.account VALUES ('{uuid.uuid4()}','{issuer}','{subject}',true);")
        # Isolate all Keycloak data, imported credentials, caches and logs from the installed distribution.
        kc = work/"issuer"
        shutil.copytree(binary("keycloak-26.8.2").parents[1],kc,ignore=shutil.ignore_patterns("data"))
        imp = kc/"data/import"
        imp.mkdir(parents=True)
        fixture = imp/"legasee-local-realm.json"
        fixture.write_text(json.dumps(realm(issuer,origin,api_secret,client_secret,users)),encoding="utf-8")
        def launch(args, extras, *, safe_diagnostics=False):
            proc=subprocess.Popen(args,cwd=work,env={**os.environ,**extras},stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL,stderr=None if safe_diagnostics else subprocess.DEVNULL,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
            stack.callback(stop_tree,proc)
            return proc
        print("Starting isolated Keycloak and PostgreSQL on loopback ...",flush=True)
        kc_proc=launch([str(kc/"bin/kc.bat"),"start-dev","--db=dev-mem","--cache=local","--import-realm",
             "--http-host=127.0.0.1",f"--http-port={idp}",f"--hostname=http://127.0.0.1:{idp}",
             "--log-level=error"],{"KC_BOOTSTRAP_ADMIN_USERNAME":"fixture-bootstrap",
                                      "KC_BOOTSTRAP_ADMIN_PASSWORD":secrets.token_urlsafe(32)})
        wait_http(issuer+"/.well-known/openid-configuration",kc_proc,200,180)
        fixture.unlink()
        common={"LEGASEE_ISSUER":issuer,"LEGASEE_API_PORT":str(apip)}
        server=launch([node,API/"dist/main.js"],{**common,"LEGASEE_DB_PORT":str(dbp),"LEGASEE_DB_PASSWORD":runtime_pw,
                      "LEGASEE_IDP_SECRET":api_secret,"LEGASEE_CURSOR_KEY":secrets.token_urlsafe(32)})
        api=f"http://127.0.0.1:{apip}"
        wait_http(api+"/v1/me",server,401,25)
        client=launch([node,API/"local/client.mjs"],{**common,"LEGASEE_CLIENT_PORT":str(webp),"LEGASEE_CLIENT_SECRET":client_secret},safe_diagnostics=True)
        wait_http(origin+"/client/",client,200,25)
        if mode=="demo":
            print(f"Nur synthetische Daten / Synthetic data only: {origin}/client/\n"
                  "fixture-a / fixture-b · Ctrl+C beendet die Demo und entfernt die Testdaten.",flush=True)
            while all(p.poll() is None for p in (client,server,kc_proc)):
                time.sleep(1)
            raise RuntimeError("A local service stopped")
        else:
            from test_private_archive import verify
            verify(api,origin,issuer,users,sql,node)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=["test","demo"])
    try:
        run(parser.parse_args().mode)
    except KeyboardInterrupt:
        print("Local session closed.")
