"""HTTP integration checks for the disposable WF-01 runner. All assertions use synthetic data."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import json
import secrets
import sys
import subprocess
from pathlib import Path
from urllib import error, parse, request
import uuid


class Browser:
    def __init__(self,origin):
        self.origin=origin
        self.opener=request.build_opener(request.ProxyHandler({}))
        self.csrf=None
        self.cookie=None

    def send(self,url,method="GET",data=None,headers=None):
        headers=dict(headers or {})
        if self.cookie and url.startswith(self.origin+"/client/"):
            headers["Cookie"]=self.cookie
        req=request.Request(url,data=data,method=method,headers=headers)
        try:
            response=self.opener.open(req,timeout=12)
        except error.HTTPError as e:
            response=e
        with response:
            return response.status,response.read().decode("utf-8"),response.headers

    def api(self,path,body=None,key=None,status=200,lang="en"):
        headers={"Accept-Language":lang}
        if body is not None:
            headers.update({"Origin":self.origin,"X-CSRF-Token":self.csrf,
                            "Idempotency-Key":key or secrets.token_urlsafe(24),"Content-Type":"application/json"})
        actual,text,response=self.send(self.origin+"/client/api/v1/"+path,"GET" if body is None else "POST",
                                     None if body is None else json.dumps(body).encode(),headers)
        assert actual==status, f"API expected HTTP {status}, received {actual}"
        assert response["Cache-Control"]=="no-store"
        return json.loads(text)


def verify(api,origin,issuer,users,sql,node,check_stored,expire_uploads,consumer,check_memory,missing_read_key,*,work,require_scan=False,text_only=False):
    a,b=Browser(origin),Browser(origin)
    script=Path(__file__).resolve().parents[1]/"services/api/local/browser-test.mjs"
    with (nullcontext() if text_only else consumer) as validate_one:
        export_dir=work/"browser-text-export"
        export_dir.mkdir()
        result=subprocess.run([node,script],input=json.dumps({"origin":origin,"issuer":issuer,"users":users,
                              "textOnly":text_only,"exportDir":str(export_dir),"python":sys.executable}),
                              stdout=subprocess.PIPE,text=True,timeout=140)
    if result.returncode:
        raise RuntimeError("Browser acceptance failed")
    if text_only:
        assert sql("SELECT count(*) FROM legasee.upload_session;")=="0"
        print("PASS browser text flow and search without media intake",flush=True)
    else:
        assert sql("SELECT count(*) FROM legasee.outbox_event WHERE event_type='media.validation_completed';")=="2"
        assert sql("SELECT verdict,coalesce(pcm_decode_recipe,0) FROM legasee.validation_job ORDER BY verdict;").splitlines()==[
            "pcm_match|1", "unsupported|0"]
        assert sql("SELECT count(*) FROM legasee.malware_screening WHERE state='queued';")=="2"
        print("PASS browser WAV match and unsupported upload through DPAPI, private storage and isolated validator",flush=True)
    for browser,session in zip((a,b),json.loads(result.stdout),strict=True):
        browser.cookie=session["cookie"]
        browser.csrf=session["csrf"]
    assert a.send(api+"/v1/me",headers={"X-Account-Id":str(uuid.uuid4())})[0]==401
    assert b.send(api+"/v1/me",headers={"Authorization":"Bearer invalid"})[0]==401
    status,public,_=a.send(api+"/v1/question-prompts")
    assert status==200 and json.loads(public)==a.api("question-prompts")==b.api("question-prompts")
    prompts=json.loads(public)["items"]
    assert len(prompts)==3 and all(set(q)=={"id","de","en"} and q["de"]!=q["en"] for q in prompts)
    assert a.api("question-prompts?archiveId=unused",status=422)["code"]=="VALIDATION_ERROR"
    aid,bid=a.api("me")["id"],b.api("me")["id"]
    assert aid!=bid and b.api("me")["workspaces"]==[]
    print("PASS two independent OIDC code/PKCE sessions; anonymous and invalid credentials rejected",flush=True)

    w=a.api("workspaces",{"name":"Fixture workspace"},status=201)["id"]
    wb=b.api("workspaces",{"name":"Second workspace"},status=201)["id"]
    path=f"workspaces/{w}/archives"
    payload={"title":"Fixture archive","person":{"displayName":"Testperson","lifeStatus":"living",
                                                "birthStart":"1980-01-01","birthEnd":"1980-12-31"}}
    key=secrets.token_urlsafe(24)
    with ThreadPoolExecutor(max_workers=2) as workers:
        results=list(workers.map(lambda _:a.api(path,payload,key,201),range(2)))
    assert results[0]==results[1]
    archive=results[0]
    assert archive["person"]["lifeStatus"]=="living" and archive["person"]["birthEnd"]=="1980-12-31"
    assert archive["workspaceId"]==w
    detail=path+"/"+archive["id"]
    assert a.api(detail)==archive and a.api(path)=={"items":[archive],"nextCursor":None}
    assert a.api(path,{"title":"Different"},key,status=409)["code"]=="IDEMPOTENCY_CONFLICT"
    assert sql(f"SELECT count(*) FROM legasee.outbox_event WHERE aggregate_id='{archive['id']}';")=="1"
    print("PASS private living archive, date range, atomic creation and concurrent retry",flush=True)

    miss=path+"/"+str(uuid.uuid4())
    def masked(actor,route,lang="en"):
        result=actor.api(route,status=404,lang=lang)
        assert result.pop("requestId")
        return result
    assert masked(b,detail)==masked(b,miss)==masked(b,path)
    assert b.api(f"workspaces/{wb}/archives")["items"]==[]
    assert masked(b,f"workspaces/{wb}/archives/"+archive["id"])["code"]=="NOT_FOUND"
    assert b.api(path,{"title":"Rejected"},status=404)["code"]=="NOT_FOUND"
    assert [x["id"] for x in b.api("me")["workspaces"]]==[wb]
    sql(f"INSERT INTO legasee.workspace_member VALUES('{w}','{bid}','owner','active');")
    assert b.api(path)=={"items":[],"nextCursor":None} and masked(b,detail)==masked(b,miss)
    own=b.api(path,{"title":"Own archive","person":{"displayName":"Fixture B"}},status=201)
    assert own["person"]["lifeStatus"]=="unknown"
    assert a.api(path)["items"]==[archive] and b.api(path)["items"]==[own]
    print("PASS cross-workspace masking and same-workspace owner without object access",flush=True)
    from test_manual_memory import verify_memory
    verify_memory(a,b,w,wb,aid,archive["id"],own["id"],sql,check_memory,missing_read_key)
    scan_verified=False
    if not text_only:
        from test_quarantine import verify_upload
        scan_verified=verify_upload(a,b,w,wb,aid,archive["id"],own["id"],sql,check_stored,expire_uploads,validate_one,
                                    require_scan=require_scan)

    before=sql("SELECT count(*) FROM legasee.resource;")
    for data in ({"title":"Bad","controllerAccountId":bid},{"title":"Bad","person":{"displayName":"F","lifeStatus":"verified_deceased"}},
                 {"title":"Bad","person":{"displayName":"F","birthStart":"2025-02-29"}},{"title":"  "}):
        assert a.api(path,data,status=422,lang="de")["title"]=="Ungültige Eingabe"
    assert sql("SELECT count(*) FROM legasee.resource;")==before
    # Force a failure after the root, subtype and person have been inserted.
    sql("ALTER TABLE legasee.outbox_event ADD CONSTRAINT fixture_failure CHECK (false) NOT VALID;")
    a.api(path,payload,status=500)
    assert sql("SELECT count(*) FROM legasee.resource;")==before
    sql("ALTER TABLE legasee.outbox_event DROP CONSTRAINT fixture_failure;")
    second=a.api(path,{"title":"Second"},status=201)
    page=a.api(path+"?limit=1")
    assert page["items"]==[archive] and page["nextCursor"]
    follow=path+"?limit=1&cursor="+parse.quote(page["nextCursor"])
    assert a.api(follow)["items"]==[second]
    assert b.api(follow,status=422)["code"]=="VALIDATION_ERROR"
    print("PASS validation, transaction rollback, localized errors and actor-bound pagination",flush=True)

    rows=sql(f"""BEGIN; SET LOCAL ROLE legasee_api;
        SELECT set_config('legasee.actor','{bid}',true),set_config('legasee.tenant','{w}',true);
        SELECT count(*) FROM legasee.archive WHERE resource_id='{archive["id"]}';
        SELECT count(*) FROM legasee.person WHERE archive_id='{archive["id"]}'; ROLLBACK;""").splitlines()
    assert rows[-2:]==["0","0"]
    assert sql("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname='legasee_api';")=="f"
    sql(f"UPDATE legasee.resource SET state='blocked' WHERE id='{archive['id']}';")
    assert masked(a,detail,lang="de")["title"]=="Nicht gefunden"
    a.api(path,payload,key,status=404)
    sql(f"UPDATE legasee.workspace_member SET state='left' WHERE workspace_id='{w}' AND account_id='{bid}';")
    assert masked(b,path)["code"]=="NOT_FOUND"
    assert [x["id"] for x in b.api("me")["workspaces"]]==[wb]
    sql(f"UPDATE legasee.account SET active=false WHERE id='{bid}';")
    b.api("me",status=401)
    assert a.send(origin+"/client/api/v1/workspaces","POST",b"{}",{"Origin":origin})[0]==403
    assert a.send(origin+"/client/logout","POST",b"csrf=invalid",{"Origin":origin})[0]==403
    status,html,_=a.send(origin+"/client/logout","POST",parse.urlencode({"csrf":a.csrf}).encode(),{"Origin":origin})
    assert status==200 and 'name="csrf"' not in html
    assert a.send(origin+"/client/api/v1/me")[0]==401
    print("PASS RLS, ancestor block, reauthorized replay, membership/account revocation, CSRF and logout",flush=True)
    if require_scan and not scan_verified:
        raise RuntimeError("Host acceptance open: the isolated scanner produced no clean receipt for the synthetic WAV")
