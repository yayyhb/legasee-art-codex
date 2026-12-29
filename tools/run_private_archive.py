"""Windows x64: run the disposable private archive and quarantine test or demo."""
import argparse
from contextlib import ExitStack, contextmanager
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


def ports(count):
    with ExitStack() as stack:
        sockets = [stack.enter_context(socket.socket()) for _ in range(count)]
        for sock in sockets:
            sock.bind(("127.0.0.1", 0))
        return [sock.getsockname()[1] for sock in sockets]


def wait_http(url, proc, expected, seconds=100):
    end = time.monotonic() + seconds
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    last = "no response"
    while time.monotonic() < end:
        if proc.poll() is not None:
            raise RuntimeError(f"Local process exited before readiness (exit {proc.returncode})")
        try:
            with opener.open(url, timeout=2) as r:
                if r.status == expected:
                    return
                last = f"HTTP {r.status}"
        except urllib.error.HTTPError as e:
            if e.code == expected:
                return
            last = f"HTTP {e.code}"
        except (OSError, TimeoutError) as e:
            last = type(e).__name__
        time.sleep(0.35)
    raise RuntimeError(f"Local service readiness timed out after {seconds}s ({last})")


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


def run(mode, broker_identity=None, fixture_reader=False):
    from validation_service import (KEY_NAME, acl, current_sid, fixture_consumer, memory_reader,
                                    invoke, private_directory, separate_profiles)
    text_test = mode == "text-test"
    test_reader = mode in ("test","screening-test","text-test")
    if fixture_reader and (mode!="demo" or broker_identity):
        raise ValueError("--fixture-reader is for a disposable demo without a dedicated identity")
    identity = None
    if mode == "custody-test" and not broker_identity:
        raise ValueError("custody-test requires --broker-identity from the dedicated Windows account")
    if broker_identity:
        if mode not in ("demo", "custody-test"):
            raise ValueError("An external service identity requires demo or custody-test")
        identity = json.loads(broker_identity.read_bytes())
        separate_profiles(current_sid(), identity["brokerSid"])
    dbp, idp, apip, webp, s3p, *internal = ports(12)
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
        # Scope the fixture database, object store and bootstrap credentials to this user and SYSTEM.
        sid=current_sid()
        private_directory(work,sid)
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
        def sql(statement, *, migration_name=None):
            result = subprocess.run([pg/"psql.exe","-X","-qAt","-v","ON_ERROR_STOP=1","-h","127.0.0.1",
                "-p",str(dbp),"-U","fixture_admin","-d","postgres","-f","-"],input=statement,encoding="utf-8",
                capture_output=True,env={**os.environ,"PGPASSWORD":admin_pw,"PGCLIENTENCODING":"UTF8"},timeout=30)
            if result.returncode:
                if migration_name:
                    # Only repository migrations run here, before accounts or uploads exist.
                    raise RuntimeError(f"{migration_name}: {result.stderr.strip()}")
                raise RuntimeError("Local fixture SQL failed: "+str(result.returncode))
            return result.stdout.strip()
        sql("CREATE ROLE legasee_schema NOLOGIN NOSUPERUSER NOBYPASSRLS; "
            f"CREATE ROLE legasee_api LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEROLE PASSWORD '{runtime_pw}';")
        for migration in sorted((API/"migrations").glob("*.sql")):
            sql(migration.read_text(encoding="utf-8"), migration_name=migration.name)
        for _, subject, _ in users:
            sql(f"INSERT INTO legasee.account VALUES ('{uuid.uuid4()}','{issuer}','{subject}',true);")
        # Isolate all Keycloak data, imported credentials, caches and logs from the installed distribution.
        kc = work/"issuer"
        shutil.copytree(binary("keycloak-26.8.2").parents[1],kc,ignore=shutil.ignore_patterns("data"))
        imp = kc/"data/import"
        imp.mkdir(parents=True)
        fixture = imp/"legasee-local-realm.json"
        fixture.write_text(json.dumps(realm(issuer,origin,api_secret,client_secret,users)),encoding="utf-8")
        def launch(args, extras, *, safe_diagnostics=False, base_env=None):
            proc=subprocess.Popen(args,cwd=work,env={**(os.environ if base_env is None else base_env),**extras},stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL,stderr=None if safe_diagnostics else subprocess.DEVNULL,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
            stack.callback(stop_tree,proc)
            return proc
        store_dir=work/"storage"
        store_dir.mkdir()
        def credentials():
            return {"accessKeyId":secrets.token_hex(12),"secretAccessKey":secrets.token_urlsafe(32)}
        admin,writer,reader=credentials(),credentials(),credentials()
        if not text_test:
            storage_config=work/"s3.json"
            storage_config.write_text(json.dumps({"identities":[
                {"name":role,"credentials":[{"accessKey":creds["accessKeyId"],"secretKey":creds["secretAccessKey"]}],
                 "actions":actions} for role,creds,actions in
                (("bootstrap",admin,["Admin"]),("intake",writer,["Write:quarantine"]),("verify",reader,["Read:quarantine"]))
            ]}),encoding="utf-8")
            flags=("master.port","master.port.grpc","volume.port","volume.port.grpc","filer.port","filer.port.grpc","s3.port.grpc")
            storage_env={k:v for k,v in os.environ.items() if k.upper() in {"SYSTEMROOT","WINDIR","TEMP","TMP","PATH","COMSPEC"}}
            weed=launch([binary("seaweedfs-4.56"),"mini","-dir="+str(store_dir),"-ip=127.0.0.1","-ip.bind=127.0.0.1",
                "-webdav=false","-admin.ui=false","-admin.port.legacy=0","-s3.iam=false","-s3.port.iceberg=0","-s3.port.lance=0","-master.telemetry=false",
                "-filer.disableDirListing","-filer.exposeDirectoryData=false","-volume.max=8","-master.volumeSizeLimitMB=32",
                "-s3.config="+str(storage_config),f"-s3.port={s3p}",*(f"-{flag}={p}" for flag,p in zip(flags,internal,strict=True))],{},base_env=storage_env)
            wait_http(f"http://127.0.0.1:{s3p}/",weed,403,60)
        def storage_fixture(action,**fields):
            return subprocess.run([node,API/"local/quarantine-fixture.mjs"],input=json.dumps(
                {"action":action,"port":s3p,**fields}),text=True,stdout=subprocess.PIPE,check=True,timeout=30).stdout
        if fixture_reader:
            storage_fixture("bucket",admin=admin)
            read_key=work/"reader-fixture.dpapi"
            keys={"publicKey":invoke(node,"init",keyFile=str(read_key))}
        elif mode == "custody-fixture":
            storage_fixture("bucket",admin=admin)
            key_dir = work/"custody/fixture-key"
            key_dir.mkdir(parents=True)
            public = invoke(node, "init", keyFile=str(key_dir/KEY_NAME))
            keys = {"publicKey":public}
            (key_dir/"identity.json").write_text(json.dumps(dict(brokerSid=sid, publicKey=public)), encoding="utf-8")
        elif identity:
            storage_fixture("bucket",admin=admin)
            keys={"publicKey":identity["publicKey"]}
        else:
            keys=json.loads(storage_fixture("init-memory") if text_test else storage_fixture("init",admin=admin))
            if mode=="demo":
                del keys["privateKey"]
        if mode != "demo" or identity or fixture_reader:
            worker_pw=secrets.token_urlsafe(32)
            sql(f"CREATE ROLE legasee_worker LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEROLE "
                f"IN ROLE legasee_validation_broker PASSWORD '{worker_pw}';")
            broker_config=dict(dbPort=dbp,dbPassword=worker_pw,storePort=s3p,reader=reader,publicKey=keys["publicKey"])
            if identity and mode == "demo":
                service_sid=identity["brokerSid"]
                config_path=work/"validation.json"
                config_path.write_text(json.dumps(dict(broker_config,operatorSid=sid,brokerSid=service_sid)),encoding="utf-8")
                acl(work,"/grant:r",f"*{service_sid}:(X)")
                acl(config_path,"/grant:r",f"*{service_sid}:(R)")
                print(f'Schlüsseldienst / Key service: validation_service.py serve "{config_path}" --operator-sid {sid}',flush=True)
            if test_reader:
                read_key=work/"reader-fixture.dpapi"
                if invoke(node,"init",keyFile=str(read_key),fixturePem=keys["privateKey"])!=keys["publicKey"]:
                    raise RuntimeError("Reader fixture identity mismatch")
            if fixture_reader or test_reader:
                stack.enter_context(memory_reader(node,broker_config,read_key))
        def check_stored(**fields):
            assert storage_fixture("verify",privateKey=keys["privateKey"],reader=reader,writer=writer,**fields)=="verified"
        def check_memory(**fields):
            assert storage_fixture("verify-memory",privateKey=keys["privateKey"],**fields)=="verified"
        @contextmanager
        def missing_read_key():
            # Only the standard synthetic acceptance path owns this disposable key.
            if not test_reader or read_key!=work/"reader-fixture.dpapi":
                raise RuntimeError("Expected disposable reader key")
            offline=read_key.with_suffix(".offline")
            read_key.rename(offline)
            try:
                yield
            finally:
                offline.rename(read_key)
        services = "PostgreSQL and Keycloak" if text_test else "PostgreSQL, private SeaweedFS and Keycloak"
        print(f"Starting disposable archive with {services} on loopback ...",flush=True)
        kc_proc=launch([str(kc/"bin/kc.bat"),"start-dev","--db=dev-mem","--cache=local","--import-realm",
             "--http-host=127.0.0.1",f"--http-port={idp}",f"--hostname=http://127.0.0.1:{idp}",
             "--log-level=error"],{"KC_BOOTSTRAP_ADMIN_USERNAME":"fixture-bootstrap",
                                      "KC_BOOTSTRAP_ADMIN_PASSWORD":secrets.token_urlsafe(32)})
        wait_http(issuer+"/.well-known/openid-configuration",kc_proc,200,180)
        fixture.unlink()
        read_enabled=fixture_reader or test_reader or (mode=="demo" and identity is not None)
        common={"LEGASEE_ISSUER":issuer,"LEGASEE_API_PORT":str(apip),"LEGASEE_MEMORY_READ":"1" if read_enabled else "0"}
        server=launch([node,API/"dist/main.js"],{**common,"LEGASEE_DB_PORT":str(dbp),"LEGASEE_DB_PASSWORD":runtime_pw,
                      "LEGASEE_INTAKE_PUBLIC_KEY":keys["publicKey"],"LEGASEE_S3_PORT":str(s3p),
                      "LEGASEE_S3_WRITER_ID":writer["accessKeyId"],"LEGASEE_S3_WRITER_SECRET":writer["secretAccessKey"],
                      "LEGASEE_IDP_SECRET":api_secret,"LEGASEE_CURSOR_KEY":secrets.token_urlsafe(32)})
        api=f"http://127.0.0.1:{apip}"
        wait_http(api+"/v1/me",server,401,90)
        client=launch([node,API/"local/client.mjs"],{**common,"LEGASEE_CLIENT_PORT":str(webp),"LEGASEE_CLIENT_SECRET":client_secret},safe_diagnostics=True)
        wait_http(origin+"/client/",client,200,25)
        def expire_uploads():
            sql("""WITH expired AS (UPDATE legasee.upload_session SET phase='expired',part_box=NULL
                WHERE phase IN ('reserved','received') AND expires_at<=now() RETURNING workspace_id,owner_id,id)
                INSERT INTO legasee.outbox_event(workspace_id,actor_id,aggregate_id,event_type)
                SELECT workspace_id,owner_id,id,'upload.expired' FROM expired;""")
        if mode=="demo":
            print(f"Nur synthetische Daten / Synthetic data only: {origin}/client/\n"
                  "fixture-a / fixture-b · Ctrl+C beendet die Demo und entfernt die Testdaten.",flush=True)
            while all(p.poll() is None for p in (client,server,kc_proc,weed)):
                expire_uploads()
                time.sleep(5)
            raise RuntimeError("A local service stopped")
        elif mode in ("custody-test", "custody-fixture"):
            from test_validation_custody import verify_custody
            verify_custody(mode,work,node,dict(broker_config,operatorSid=sid,brokerSid=identity["brokerSid"] if identity else sid),
                           origin,issuer,users,sql)
        else:
            from test_private_archive import verify
            verify(api,origin,issuer,users,sql,node,check_stored,expire_uploads,
                   fixture_consumer(work,node,keys,broker_config), check_memory, missing_read_key,
                   work=work,require_scan=mode=="screening-test",text_only=text_test)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=["test","text-test","demo","custody-test","custody-fixture","screening-test"])
    parser.add_argument("--broker-identity",type=Path,help="Public identity.json from the dedicated validation service profile")
    parser.add_argument("--fixture-reader",action="store_true",help="Run a disposable one-profile text reader in the synthetic demo")
    try:
        args=parser.parse_args()
        run(args.mode,args.broker_identity,args.fixture_reader)
    except KeyboardInterrupt:
        print("Local session closed.")
