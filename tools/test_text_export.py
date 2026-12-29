"""Verify the download as an independent ZIP consumer using only standard libraries."""
import base64
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
from urllib import error, request
from zipfile import ZipFile


def fetch_export(browser, root, status=200, *, csrf=True):
    headers={"Cookie":browser.cookie,"Accept-Language":"en"}
    if csrf:
        headers["X-CSRF-Token"]=browser.csrf
    url=browser.origin+"/client/api/v1/"+root+"/exports/self-authored-text.zip"
    try:
        response=browser.opener.open(request.Request(url,headers=headers),timeout=50)
    except error.HTTPError as err:
        response=err
    with response:
        assert response.status==status, f"Export expected HTTP {status}, received {response.status}"
        assert response.headers["Cache-Control"]=="no-store"
        blob=response.read()
        if status==200:
            encoded=base64.b64encode(hashlib.sha256(blob).digest()).decode("ascii")
            assert response.headers["Content-Digest"]=="sha-256=:"+encoded+":"
            assert response.headers.get_content_type()=="application/zip"
            assert response.headers.get_filename()=="legasee-texts.zip"
        else:
            assert response.headers.get("Content-Digest") is None
            assert not blob.startswith(b"PK") and response.headers.get_filename() is None
        return blob


def inspect_zip(blob,locale):
    with ZipFile(io.BytesIO(blob)) as archive:
        other="en" if locale=="de" else "de"
        allowed={"manifest.json","checksums.sha256","schema/manifest.schema.json","README.txt",
                 "data/memories.json","data/perspectives.json","data/authors.json","data/provenance.json",
                 "viewer/index.html",f"viewer/{other}.html"}
        assert set(archive.namelist())==allowed and len(archive.infolist())==len(allowed)
        assert archive.testzip() is None
        files={name:archive.read(name) for name in allowed}
    manifest=json.loads(files["manifest.json"])
    assert (manifest["format"],manifest["schemaVersion"],manifest["locale"])==("legasee-portable","1",locale)
    assert manifest["scope"]["selection"]=="self_authored_texts"
    assert manifest["omissions"]==[dict(category="other_archive_content",reason="outside_selected_scope")]
    checksum_files=set()
    for line in files["checksums.sha256"].decode().splitlines():
        sha,name=line.split("  ",1)
        assert hashlib.sha256(files[name]).hexdigest()==sha and name not in checksum_files
        checksum_files.add(name)
    assert checksum_files==allowed-{"manifest.json","checksums.sha256"}
    assert {item["path"] for item in manifest["files"]}==allowed-{"manifest.json"}
    for item in manifest["files"]:
        payload=files[item["path"]]
        assert len(payload)==item["bytes"] and hashlib.sha256(payload).hexdigest()==item["sha256"]
    for entity in manifest["entities"].values():
        payload=files[entity["path"]]
        assert len(json.loads(payload))==entity["count"] and hashlib.sha256(payload).hexdigest()==entity["sha256"]
    return manifest,files


def verify_export_fences(sql, workspace, actor, archive, perspective):
    start=f"""BEGIN; SET LOCAL search_path=legasee,pg_catalog;
      SELECT set_config('legasee.issuer',issuer,true),set_config('legasee.subject',subject,true)
        FROM account WHERE id='{actor}';
      SELECT set_config('legasee.actor','{actor}',true),set_config('legasee.tenant','{workspace}',true);
      SET LOCAL ROLE legasee_api;
      SELECT set_config('fixture.ticket',request_text_export('{archive}',
        jsonb_build_object('kty','EC','crv','P-256','x',repeat('A',43),'y',repeat('B',43)),'en')::text,true);
      RESET ROLE;"""
    restore=f"UPDATE resource SET state='blocked' WHERE id='{perspective}'; UPDATE resource SET state='active' WHERE id='{perspective}';"
    claim="SET LOCAL ROLE legasee_validation_broker; SELECT count(*) FROM next_text_export();"
    finish="SELECT finish_text_export(current_setting('fixture.ticket')::uuid,'synthetic-sealed-reply'); RESET ROLE;"
    collect="SET LOCAL ROLE legasee_api; SELECT count(*) FROM collect_text_export(current_setting('fixture.ticket')::uuid);"
    assert sql(start+restore+claim+"RESET ROLE;"+collect+"ROLLBACK;").splitlines()[-2:]==["0","0"]
    expire="UPDATE text_export_request SET expires_at=clock_timestamp() WHERE id=current_setting('fixture.ticket')::uuid;"
    assert sql(start+expire+claim+"RESET ROLE;"+collect+"ROLLBACK;").splitlines()[-2:]==["0","0"]
    assert sql(start+claim+finish+restore+collect+"ROLLBACK;").splitlines()[-1]=="0"
    assert sql(start+claim+finish+collect+collect+"ROLLBACK;").splitlines()[-2:]==["1","0"]
    # Two real texts already exist. Add 255 synthetic pairs inside this
    # transaction to exercise the exact per-package limit without key use.
    seed=f"""CREATE TEMP TABLE extra AS SELECT n,gen_random_uuid() AS mid,gen_random_uuid() AS pid FROM generate_series(1,255) n;
      INSERT INTO resource(id,workspace_id,controller_account_id,kind,parent_id)
        SELECT mid,'{workspace}','{actor}','memory','{archive}' FROM extra;
      INSERT INTO memory(workspace_id,resource_id,archive_id,title,date_precision,initial_perspective_id)
        SELECT '{workspace}',mid,'{archive}','Boundary fixture','unknown',pid FROM extra;
      INSERT INTO resource(id,workspace_id,controller_account_id,kind,parent_id)
        SELECT pid,'{workspace}','{actor}','perspective',mid FROM extra;
      INSERT INTO perspective(workspace_id,resource_id,memory_id,author_account_id,language,body_box)
        SELECT '{workspace}',pid,mid,'{actor}','en',decode(repeat('00',414),'hex') FROM extra;
      UPDATE resource SET state='blocked' WHERE id=(SELECT pid FROM extra WHERE n=255);"""
    invoke=f"""request_text_export('{archive}',
      jsonb_build_object('kty','EC','crv','P-256','x',repeat('A',43),'y',repeat('B',43)),'en')"""
    limit=sql(start+seed+"SET LOCAL ROLE legasee_api; SELECT "+invoke+" IS NOT NULL; RESET ROLE;"+
              "UPDATE resource SET state='active' WHERE id=(SELECT pid FROM extra WHERE n=255); SET LOCAL ROLE legasee_api;"+
              f"DO $$ BEGIN PERFORM {invoke}; RAISE EXCEPTION 'Oversized export accepted'; EXCEPTION WHEN program_limit_exceeded THEN NULL; END $$; ROLLBACK;")
    assert limit.splitlines()[-1]=="t"


def verify_text_export(owner,peer,root,other_root,actor,memory,perspective,sql,text,missing_read_key):
    fetch_export(owner,root,403,csrf=False)
    fetch_export(peer,root,404)
    fetch_export(owner,other_root,404)
    manifest,files=inspect_zip(fetch_export(owner,root),"en")
    memories=json.loads(files["data/memories.json"])
    perspectives=json.loads(files["data/perspectives.json"])
    provenance=json.loads(files["data/provenance.json"])
    question=owner.api("question-prompts")["items"][0]
    assert perspectives[0]["questionPrompt"]==question and "questionPrompt" not in perspectives[1]
    assert question["en"].encode() in files["viewer/index.html"] and question["de"].encode() in files["viewer/de.html"]
    assert [m["datePrecision"] for m in memories]==["year","unknown"]
    assert memories[0]["occurredStart"]=="1984-01-01" and memories[0]["occurredEnd"]=="1984-12-31"
    assert memories[1]["occurredStart"] is None and memories[1]["occurredEnd"] is None
    assert json.loads(files["data/authors.json"])==[dict(id="author-1",role="exporting_author")]
    for m,p,source in zip(memories,perspectives,provenance,strict=True):
        assert p["body"]==text and p["memoryId"]==m["id"] and p["authorId"]=="author-1"
        assert (p["language"],p["claimType"],source["acquisition"])==("de","recollection","manual_entry")
        assert source["perspectiveId"]==p["id"] and source["recordedAt"].endswith("Z")
        assert source["bodySha256"]==hashlib.sha256(text.encode()).hexdigest()
    workspace,archive=root.split("/")[1::2]
    for private_id in (workspace,archive,actor,memory,perspective):
        assert all(private_id.encode() not in content for content in files.values())
    with missing_read_key():
        fetch_export(owner,root,503)
    flip_tag=f"UPDATE legasee.perspective SET body_box=set_byte(body_box,397,get_byte(body_box,397)#1) WHERE resource_id='{perspective}';"
    sql(flip_tag)
    try:
        fetch_export(owner,root,503)
    finally:
        sql(flip_tag)
    # Sequence values survive rollback. Fail the very first preparation event
    # and require the same request to finish exactly once on the retry.
    sql("""BEGIN; CREATE SEQUENCE legasee.fixture_export_attempt;
        CREATE FUNCTION legasee.fixture_export_failure() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER AS $$
        BEGIN IF nextval('legasee.fixture_export_attempt')=1 THEN
          RAISE EXCEPTION 'Synthetic receipt failure' USING ERRCODE='23514';
        END IF; RETURN NEW; END $$;
        REVOKE ALL ON FUNCTION legasee.fixture_export_failure() FROM PUBLIC;
        CREATE TRIGGER fixture_export_failure BEFORE INSERT ON legasee.outbox_event FOR EACH ROW
        WHEN (NEW.event_type='text_export.prepared') EXECUTE FUNCTION legasee.fixture_export_failure(); COMMIT;""")
    try:
        before=int(sql("SELECT count(*) FROM legasee.outbox_event WHERE event_type='text_export.prepared';"))
        inspect_zip(fetch_export(owner,root),"en")
        assert sql("SELECT last_value FROM legasee.fixture_export_attempt;")=="2"
        assert int(sql("SELECT count(*) FROM legasee.outbox_event WHERE event_type='text_export.prepared';"))==before+1
    finally:
        sql("""BEGIN; DROP TRIGGER fixture_export_failure ON legasee.outbox_event;
            DROP FUNCTION legasee.fixture_export_failure(); DROP SEQUENCE legasee.fixture_export_attempt; COMMIT;""")
    verify_export_fences(sql,workspace,actor,archive,perspective)
    print("PASS text ZIP, independent checksums, provenance, scope fences, size boundary and atomic retry",flush=True)


if __name__=="__main__":
    directory=Path(sys.argv[1])
    blob=(directory/"browser.zip").read_bytes()
    manifest,files=inspect_zip(blob,"de")
    checksum_args=[]
    if sys.argv[2:]==["--checksum"]:
        checksum=directory/"browser.sha256"
        assert checksum.read_bytes()==(hashlib.sha256(blob).hexdigest()+"  legasee-texts.zip\n").encode("ascii")
        checksum_args=["--checksum",checksum]
    for name in ("viewer/index.html","viewer/en.html"):
        (directory/Path(name).name).write_bytes(files[name])
    subprocess.run([sys.executable, "-E", "-s", "-B", Path(__file__).with_name("read_text_archive.py"),
                    directory/"browser.zip", *checksum_args, "--viewer", directory/"rebuilt"], check=True, timeout=15)
    subprocess.run([sys.executable, "-E", "-s", "-B", Path(__file__).with_name("read_text_archive.py"),
                    directory/"browser.zip", *checksum_args, "--restore", directory/"restored"], check=True, timeout=15)
    assert (directory/"restored/source.zip").read_bytes() == (directory/"browser.zip").read_bytes()
