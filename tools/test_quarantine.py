"""WF-02 acceptance with disposable, byte-exact binary fixtures."""
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import secrets


def verify_upload(a,b,w,wb,aid,archive_id,other_archive,sql,check_stored,expire_uploads,validate_one,*,require_scan=False):
    root=f"workspaces/{w}"
    admission=f"{root}/archives/{archive_id}/uploads"
    payload=bytes(range(256))*3+b"\x00fixture\r\n"
    digest=hashlib.sha256(payload).hexdigest()
    request_data={"filename":" Testgröße.bin","mime":"application/octet-stream","byteSize":len(payload),"sha256":digest}
    complete={"sha256":digest,"partManifest":[1]}
    key=secrets.token_urlsafe(24)
    entry=a.api(admission,request_data,key,201)
    assert entry==a.api(admission,request_data,key,201)
    assert a.api(admission,{**request_data,"filename":"other.bin"},key,409)["code"]=="IDEMPOTENCY_CONFLICT"
    uid=entry["id"]
    route=f"{root}/uploads/{uid}"
    assert entry["state"]=="reserved" and a.api(route)==entry
    a.api(admission,{**request_data,"byteSize":1048577},status=413)
    a.api(admission,{**request_data,"filename":"x/y"},status=422)
    b.api(admission,request_data,status=404)
    b.api(route,status=404)
    a.api(f"workspaces/{wb}/uploads/{uid}",status=404)

    def write(actor,path,data,method="PUT",status=200):
        headers={"Origin":actor.origin,"X-CSRF-Token":actor.csrf,"Content-Type":"application/octet-stream"}
        actual,body,_=actor.send(actor.origin+"/client/api/v1/"+path,method,data,headers)
        assert actual==status, f"Upload {method}: expected HTTP {status}, received {actual}"
        return json.loads(body) if body else {}

    def put(data,actor=a,status=200):
        return write(actor,route+"/parts/1",data,status=status)

    b.api(route+"/complete",complete,status=404)
    put(payload,b,404)
    write(b,route,None,"DELETE",404)
    assert a.api(route+"/complete",complete,status=409)["code"]=="INVALID_TRANSITION"
    assert put(payload[:-1],status=422)["code"]=="CHECKSUM_MISMATCH"
    assert put(bytes(len(payload)),status=422)["code"]=="CHECKSUM_MISMATCH"
    assert a.api(route)["state"]=="reserved"
    assert put(payload)["state"]==put(payload)["state"]=="received"
    a.api(route+"/parts/1",status=404)
    for who in (a,b):
        assert who.send(who.origin+"/client/api/v1/"+route+"/parts/1",headers={"Range":"bytes=0-9"})[0]==404
    a.api(route+"/complete",{**complete,"partManifest":[2]},status=422)
    def set_state(table,where,state):
        sql(f"UPDATE legasee.{table} SET state='{state}' WHERE {where};")
    member=f"workspace_id='{w}' AND account_id='{aid}'"
    set_state("workspace_member",member,"suspended")
    a.api(route+"/complete",complete,status=404)
    set_state("workspace_member",member,"active")
    for rid in (archive_id,entry["mediaId"]):
        set_state("resource",f"id='{rid}'","blocked")
        a.api(route,status=404)
        a.api(route+"/complete",complete,status=404)
        set_state("resource",f"id='{rid}'","active")
    set_state("workspace",f"id='{w}'","read_only")
    a.api(route+"/complete",complete,status=403)
    set_state("workspace",f"id='{w}'","active")
    # S3 acknowledged storage before the domain transaction's outbox insert failed.
    sql("ALTER TABLE legasee.outbox_event ADD CONSTRAINT fixture_media_failure CHECK(event_type<>'media.quarantined') NOT VALID;")
    a.api(route+"/complete",complete,status=500)
    assert a.api(route)["state"]=="finalizing"
    write(a,route,None,"DELETE",409)
    sql("ALTER TABLE legasee.outbox_event DROP CONSTRAINT fixture_media_failure;")
    # The event, job and quarantine status must all roll back if enqueue fails.
    sql("ALTER TABLE legasee.validation_job ADD CONSTRAINT fixture_enqueue_failure CHECK (false) NOT VALID;")
    a.api(route+"/complete",complete,status=500)
    assert a.api(route)["state"]=="finalizing"
    assert sql(f"SELECT count(*) FROM legasee.outbox_event WHERE aggregate_id='{entry['mediaId']}' AND event_type='media.quarantined';")=="0"
    sql("ALTER TABLE legasee.validation_job DROP CONSTRAINT fixture_enqueue_failure;")
    sql("ALTER TABLE legasee.malware_screening ADD CONSTRAINT fixture_screen_enqueue_failure CHECK (false) NOT VALID;")
    a.api(route+"/complete",complete,status=500)
    assert a.api(route)["state"]=="finalizing"
    assert sql(f"SELECT count(*) FROM legasee.validation_job WHERE media_id='{entry['mediaId']}';")=="0"
    sql("ALTER TABLE legasee.malware_screening DROP CONSTRAINT fixture_screen_enqueue_failure;")
    with ThreadPoolExecutor(max_workers=2) as workers:
        results=list(workers.map(lambda _:a.api(route+"/complete",complete),range(2)))
    assert results[0]==results[1] and results[0]["state"]=="quarantined"
    assert sql(f"SELECT count(*) FROM legasee.outbox_event WHERE aggregate_id='{entry['mediaId']}' AND event_type='media.quarantined';")=="1"
    assert sql(f"SELECT count(*) FROM legasee.malware_screening JOIN legasee.validation_job USING(event_id) "
               f"WHERE media_id='{entry['mediaId']}';")=="1"
    assert sql(f"SELECT part_box IS NULL AND sha256='{digest}' FROM legasee.upload_session WHERE id='{uid}';")=="t"
    check_stored(workspace=w,id=uid,bytes=base64.b64encode(payload).decode("ascii"),
                 metadata=sql(f"SELECT encode(metadata_box,'hex') FROM legasee.upload_session WHERE id='{uid}';"),
                 filename=request_data["filename"],mime=request_data["mime"])
    put(payload,status=409)
    print("PASS exact stored bytes and metadata, S3 read denials, tag check and single event after rollback/retry",flush=True)

    cap={**request_data,"byteSize":1048576}
    leases=[a.api(admission,cap,status=201) for _ in range(3)]
    other=f"{root}/archives/{other_archive}/uploads"
    assert b.api(other,cap,status=409)["code"]=="QUOTA_EXCEEDED"
    for _ in range(2):
        write(a,root+"/uploads/"+leases[0]["id"],None,"DELETE",204)
    def claim(pair):
        actor,path=pair
        headers={"Origin":actor.origin,"X-CSRF-Token":actor.csrf,"Content-Type":"application/json",
                 "Idempotency-Key":secrets.token_urlsafe(24)}
        status,body,_=actor.send(actor.origin+"/client/api/v1/"+path,"POST",json.dumps(cap).encode(),headers)
        return status,json.loads(body)
    with ThreadPoolExecutor(max_workers=2) as workers:
        contested=list(workers.map(claim,((a,admission),(b,other))))
    assert sorted(status for status,_ in contested)==[201,409]
    assert next(reply for status,reply in contested if status==409)["code"]=="QUOTA_EXCEEDED"
    cancelled=a.api(admission,request_data,status=201)["id"]
    cancelled_path=root+"/uploads/"+cancelled
    write(a,cancelled_path+"/parts/1",payload)
    write(a,cancelled_path,None,"DELETE",204)
    a.api(cancelled_path+"/complete",complete,status=409)
    assert sql(f"SELECT phase='cancelled' AND part_box IS NULL FROM legasee.upload_session WHERE id='{cancelled}';")=="t"
    exp=a.api(admission,request_data,status=201)["id"]
    exp_path=root+"/uploads/"+exp
    write(a,exp_path+"/parts/1",payload)
    sql(f"UPDATE legasee.upload_session SET expires_at=now()-interval '1 second' WHERE id='{exp}';")
    assert a.api(exp_path)["state"]=="expired"
    a.api(exp_path+"/complete",complete,status=409)
    expire_uploads()
    expire_uploads()
    assert sql(f"SELECT phase='expired' AND part_box IS NULL FROM legasee.upload_session WHERE id='{exp}';")=="t"
    assert sql(f"SELECT count(*) FROM legasee.outbox_event WHERE aggregate_id='{exp}' AND event_type='upload.expired';")=="1"
    print("PASS workspace quota, cancellation, expiry cleanup, blocked ancestors, media denial and revocation",flush=True)

    from test_validation_queue import verify_queue

    def another_upload(data=payload):
        sha = hashlib.sha256(data).hexdigest()
        session = a.api(admission, {**request_data, "byteSize":len(data), "sha256":sha}, status=201)
        path = root+"/uploads/"+session["id"]
        write(a, path+"/parts/1", data)
        a.api(path+"/complete", {**complete, "sha256":sha})
        return session["mediaId"]

    finished=verify_queue(sql, w, aid, entry["mediaId"], another_upload, validate_one)
    from test_validation_queue import verify_decode_commit
    verify_decode_commit(sql, another_upload, validate_one)
    from test_malware_screening import verify_screening_queue
    scan_verified=verify_screening_queue(sql,another_upload,validate_one,require_scan=require_scan)
    finished_id=sql(f"SELECT id FROM legasee.upload_session WHERE media_id='{finished}';")
    finished_path=f"{root}/uploads/{finished_id}"
    assert a.api(finished_path)["validation"]=="unsupported"
    b.api(finished_path,status=404)
    set_state("workspace_member",member,"suspended")
    a.api(finished_path,status=404)
    set_state("workspace_member",member,"active")
    assert a.api(finished_path)["validation"] is None
    print("PASS result delivery restricted to the current authorized scope",flush=True)
    return scan_verified
