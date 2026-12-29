"""WF-04 private self-authored text, synthetic API and database acceptance."""
from concurrent.futures import ThreadPoolExecutor
import secrets
from urllib.parse import quote


def verify_read_fences(sql, workspace, actor, archive, memory, perspective):
    # Create an uncommitted request so the background consumer cannot race
    # this deterministic test of the worker and delivery boundaries.
    setup=f"""BEGIN; SET LOCAL search_path=legasee,pg_catalog;
      SELECT set_config('legasee.issuer',issuer,true),set_config('legasee.subject',subject,true)
        FROM account WHERE id='{actor}';
      SELECT set_config('legasee.actor','{actor}',true),set_config('legasee.tenant','{workspace}',true);
      SET LOCAL ROLE legasee_api;
      SELECT set_config('fixture.ticket',request_memory_read('{archive}','{memory}','{perspective}',
        jsonb_build_object('kty','EC','crv','P-256','x',repeat('A',43),'y',repeat('B',43)))::text,true);
      RESET ROLE;"""
    restore=f"""UPDATE resource SET state='blocked' WHERE id='{perspective}';
                UPDATE resource SET state='active' WHERE id='{perspective}';"""
    claim="SET LOCAL ROLE legasee_validation_broker; SELECT count(*) FROM next_memory_read();"
    collect="""SET LOCAL ROLE legasee_api;
               SELECT count(*) FROM collect_memory_read(current_setting('fixture.ticket')::uuid); ROLLBACK;"""
    assert sql(setup+restore+claim+"RESET ROLE;"+collect).splitlines()[-2:]==["0","0"]
    expire="UPDATE memory_read_request SET expires_at=clock_timestamp() WHERE id=current_setting('fixture.ticket')::uuid;"
    assert sql(setup+expire+claim+"RESET ROLE;"+collect).splitlines()[-2:]==["0","0"]
    finish="""SELECT finish_memory_read(current_setting('fixture.ticket')::uuid,'synthetic-sealed-reply');
              RESET ROLE;"""
    assert sql(setup+claim+finish+restore+collect).splitlines()[-1]=="0"
    assert sql(setup+claim+finish+collect.replace("ROLLBACK;","")+
               "SELECT count(*) FROM collect_memory_read(current_setting('fixture.ticket')::uuid); ROLLBACK;").splitlines()[-2:]==["1","0"]
    print("PASS read request denied after block and restore before execution or delivery; single consumption",flush=True)


def verify_perspective_filters(owner, peer, root, other_root, tied, sql):
    search = root + "/search"
    empty = {"items": [], "nextCursor": None}
    criteria = {"q": "Series", "years": {"from": 1984}, "language": "en", "hasQuestion": False}
    assert owner.api(search, {**criteria, "language": "de"}) == empty
    assert owner.api(search, {**criteria, "hasQuestion": True}) == empty
    assert owner.api(search, {**criteria, "years": "unknown"}) == empty
    assert owner.api(search, {**criteria, "q": "Missing"}) == empty
    for field, values in (("language", [None, "", "fr", "EN", ["de"], False]),
                          ("hasQuestion", [None, "false", 0, 1, [], {}])):
        for value in values:
            assert owner.api(search, {**criteria, field: value}, status=422)["code"] == "VALIDATION_ERROR"
    first = owner.api(search, {**criteria, "limit": 1})
    assert first["items"] == tied[:1] and first["nextCursor"]
    token = first["nextCursor"]
    following = {"cursor": token, "hasQuestion": False, "language": "en", "years": {"from": 1984}, "q": " Series "}
    assert owner.api(search, following) == {"items": tied[1:], "nextCursor": None}
    for field, changed in (("q", "Series B"), ("years", "unknown"), ("language", "de"), ("hasQuestion", True)):
        owner.api(search, {**following, field: changed}, status=422)
        owner.api(search, {k: v for k, v in following.items() if k != field}, status=422)
    owner.api(other_root + "/search", following, status=422)
    peer.api(search, following, status=404)
    perspective = tied[1]["perspective"]["id"]
    sql(f"UPDATE legasee.resource SET state='blocked' WHERE id='{perspective}';")
    try:
        assert owner.api(search, following) == empty
        # A visible memory with a masked child must not become a free recollection.
        for criteria in ({"hasQuestion": False}, {"language": "en"}):
            page = owner.api(search, {**criteria, "q": "Series", "limit": 1})
            assert page == {"items": tied[:1], "nextCursor": None}
    finally:
        sql(f"UPDATE legasee.resource SET state='active' WHERE id='{perspective}';")
    print("PASS language and question filters, cursor binding and hidden perspectives", flush=True)


def verify_year_filters(owner, peer, root, other_root, undated, sql):
    search = root + "/search"
    def dated(title, year):
        return owner.api(root + "/memories", {
            "title": title, "datePrecision": "year", "occurredStart": f"{year:04}-01-01",
            "occurredEnd": f"{year:04}-12-31", "perspective": {"body": "Synthetic.", "language": "en"}
        }, status=201)

    first = dated("Boundary", 1)
    tied = sorted((dated("Series A", 1984), dated("Series B", 1984)), key=lambda row: row["id"])
    last = dated("Boundary", 9999)
    verify_perspective_filters(owner, peer, root, other_root, tied, sql)
    for criteria, expected in (
        ({"years": {"from": 1, "to": 9999}}, [first, *tied, last]),
        ({"years": {"to": 1}}, [first]), ({"years": {"from": 9999}}, [last]),
        ({"years": {"from": 1985, "to": 9998}}, []), ({"years": "unknown"}, [undated]),
        ({"years": {"from": 1}, "q": "series"}, tied), ({"years": "unknown", "q": "Series"}, []),
    ):
        assert owner.api(search, criteria) == {"items": expected, "nextCursor": None}

    for years in (None, {}, [], "1984", True, {"from": True}, {"to": 1984.5}, {"from": 0},
                  {"to": 10000}, {"from": "1984"}, {"from": 2, "to": 1}, {"unknown": True}):
        assert owner.api(search, {"years": years}, status=422)["code"] == "VALIDATION_ERROR"
    request = {"years": {"from": 1984, "to": 1984}, "q": "Series"}
    page = owner.api(search, {**request, "limit": 1})
    assert page["items"] == tied[:1] and page["nextCursor"]
    token = page["nextCursor"]
    following = {"q": " Series ", "years": {"to": 1984, "from": 1984}, "cursor": token}
    assert owner.api(search, following) == {"items": tied[1:], "nextCursor": None}
    for mismatch in ({"q": "Series"}, {"years": request["years"]}, {**request, "q": "Series A"},
                     {**request, "years": {"from": 1984}}, {**request, "years": "unknown"}):
        owner.api(search, {**mismatch, "cursor": token}, status=422)
    owner.api(root + "/timeline?cursor=" + quote(token), status=422)
    owner.api(other_root + "/search", following, status=422)
    peer.api(search, following, status=404)
    peer.api(other_root + "/search", request, status=404)
    sql(f"UPDATE legasee.resource SET state='blocked' WHERE id='{tied[1]['id']}';")
    try:
        assert owner.api(search, following) == {"items": [], "nextCursor": None}
        assert owner.api(search, {**request, "limit": 1}) == {"items": tied[:1], "nextCursor": None}
    finally:
        sql(f"UPDATE legasee.resource SET state='active' WHERE id='{tied[1]['id']}';")
    member = f"workspace_id='{first['workspaceId']}' AND account_id='{first['perspective']['authorAccountId']}'"
    sql(f"UPDATE legasee.workspace_member SET state='suspended' WHERE {member};")
    try:
        owner.api(search, following, status=404)
    finally:
        sql(f"UPDATE legasee.workspace_member SET state='active' WHERE {member};")
    print("PASS inclusive year bounds, unknown dates, scoped pagination and revocation", flush=True)


def verify_title_search(owner, peer, root, other_root, peer_root, wrong_root, dated, undated, timeline_cursor, sql):
    search=root+"/search"
    empty={"items":[],"nextCursor":None}
    assert owner.send(owner.origin+"/client/api/v1/"+search,"POST",b'{"q":"fixture"}',
                      {"Origin":owner.origin,"Content-Type":"application/json"})[0]==403
    page=owner.api(search,{"q":"fixture","limit":1})
    assert page["items"]==[dated] and page["nextCursor"]
    following={"q":" fixture ","cursor":page["nextCursor"]}
    assert owner.api(search,following)=={"items":[undated],"nextCursor":None}
    assert owner.api(search,{"q":"Schilderung"})==empty  # Body-only match.
    for bad in ({}, {"q":" "}, {"q":"a"*201}, {"q":"a\0b"}, {"q":"\ud800"}, {"q":["year"]},
                {"q":"fixture","limit":"1"}, {"q":"fixture","limit":101}, {"q":"fixture","extra":True},
                {"q":"year","cursor":page["nextCursor"]}, {"q":"fixture","cursor":timeline_cursor}):
        assert owner.api(search,bad,status=422,lang="de")["code"]=="VALIDATION_ERROR"
    owner.api(root+"/timeline?cursor="+quote(page["nextCursor"]),status=422)
    owner.api(other_root+"/search",following,status=422)
    peer.api(peer_root+"/search",following,status=422)
    peer.api(search,following,status=404)
    owner.api(wrong_root+"/search",{"q":"fixture"},status=404)

    sample=owner.api(other_root+"/memories",{"title":"Straße_100% · A\u0308hre","datePrecision":"unknown",
                     "perspective":{"language":"de","body":"Synthetic."}},status=201)
    for term in ("STRASSE", "_100%", "ÄHRE"):
        assert owner.api(other_root+"/search",{"q":term})=={"items":[sample],"nextCursor":None}
    for literal in ("%","_","ÄHRE"):
        assert owner.api(search,{"q":literal})==empty
    verify_year_filters(owner, peer, other_root, root, sample, sql)

    sql(f"UPDATE legasee.resource SET state='blocked' WHERE id='{undated['id']}';")
    try:
        assert owner.api(search,following)==empty
        assert owner.api(search,{"q":"fixture","limit":1})=={"items":[dated],"nextCursor":None}
    finally:
        sql(f"UPDATE legasee.resource SET state='active' WHERE id='{undated['id']}';")
    member=f"workspace_id='{dated['workspaceId']}' AND account_id='{dated['perspective']['authorAccountId']}'"
    sql(f"UPDATE legasee.workspace_member SET state='suspended' WHERE {member};")
    try:
        owner.api(search,following,status=404)
    finally:
        sql(f"UPDATE legasee.workspace_member SET state='active' WHERE {member};")
    print("PASS literal Unicode title search, policy-filtered pagination and revocation",flush=True)


def verify_memory(owner, peer, workspace, other_workspace, actor, archive, peer_archive, sql, check_memory, missing_read_key):
    root=f"workspaces/{workspace}/archives/{archive}"
    create=root+"/memories"
    timeline=root+"/timeline"
    text="  Synthetische Schilderung\nmit Absatz und Umlaut ä.  "
    unknown={"title":"Undated fixture","datePrecision":"unknown","perspective":{"body":text,"language":"de"}}
    catalogue = owner.api("question-prompts")["items"]
    question = catalogue[0]
    answer = {**unknown["perspective"], "questionPromptId": question["id"]}
    dated={**unknown,"title":"Year fixture","datePrecision":"year","occurredStart":"1984-01-01","occurredEnd":"1984-12-31",
           "perspective":answer}
    key=secrets.token_urlsafe(24)
    unknown_row=owner.api(create,unknown,status=201)
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows=list(pool.map(lambda _:owner.api(create,dated,key,201),range(2)))
    assert rows[0]==rows[1]
    row=rows[0]
    memory=row["id"]
    perspective=row["perspective"]["id"]
    assert row["perspective"]=={"id":perspective,"authorAccountId":actor,"claimType":"recollection","language":"de",
                                "questionPrompt":question}
    assert "questionPrompt" not in unknown_row["perspective"]
    owner.api(create,{**dated,"perspective":{**answer,"questionPromptId":catalogue[1]["id"]}},key,409)
    for bad in (None, {}, "unknown-prompt", "A"*65):
        owner.api(create,{**dated,"perspective":{**answer,"questionPromptId":bad}},status=422)
    # Retiring an editorial version stops new answers. Existing answers and retries keep their context.
    sql("""DO $$ BEGIN
        UPDATE legasee.question_prompt SET en='Changed wording?' WHERE id='childhood-place-v1';
        RAISE EXCEPTION 'Expected fixed wording';
      EXCEPTION WHEN check_violation THEN NULL; END $$;""")
    sql("UPDATE legasee.question_prompt SET enabled=false WHERE id='childhood-place-v1';")
    try:
        assert question not in owner.api("question-prompts")["items"]
        owner.api(create,dated,status=422)
        assert owner.api(create,dated,key,201)==row
        assert owner.api(timeline)["items"][0]==row
        assert owner.api(root+"/search",{"hasQuestion":True})=={"items":[row],"nextCursor":None}
        assert owner.api(root+"/search",{"hasQuestion":False})=={"items":[unknown_row],"nextCursor":None}
    finally:
        sql("UPDATE legasee.question_prompt SET enabled=true WHERE id='childhood-place-v1';")
    peer.api(create,dated,status=404)
    assert sql(f"SELECT count(*) FROM legasee.outbox_event WHERE aggregate_id='{memory}' AND event_type='memory.created';")=="1"
    box=sql(f"SELECT encode(body_box,'hex') FROM legasee.perspective WHERE resource_id='{perspective}';")
    check_memory(workspace=workspace,archive=archive,memory=memory,perspective=perspective,box=box,body=text)
    suffix=f"/memories/{memory}/perspectives/{perspective}/body"
    read=root+suffix
    assert owner.api(read)=={"body":text}
    peer.api(read,status=404)
    owner.api(f"workspaces/{other_workspace}/archives/{archive}"+suffix,status=404)
    owner.api(read.replace(memory,unknown_row["id"]),status=404)
    sql(f"UPDATE legasee.perspective SET body_box=set_byte(body_box,397,get_byte(body_box,397)#1) WHERE resource_id='{perspective}';")
    assert owner.api(read,status=503,lang="de")["code"]=="PROVIDER_UNAVAILABLE"
    sql(f"UPDATE legasee.perspective SET body_box=decode('{box}','hex') WHERE resource_id='{perspective}';")
    with missing_read_key():
        assert owner.api(read,status=503)["code"]=="PROVIDER_UNAVAILABLE"
        assert owner.api(root+"/search",{"q":"year"})=={"items":[row],"nextCursor":None}
        assert owner.api(root+"/search",{"language":"de"})=={"items":[row,unknown_row],"nextCursor":None}
    assert owner.api(read)=={"body":text}
    assert sql(f"SELECT count(*) FROM legasee.outbox_event WHERE aggregate_id='{perspective}' AND event_type='memory.read_failed_v1';")=="2"
    assert sql(f"SELECT count(*) FROM legasee.outbox_event WHERE aggregate_id='{perspective}' AND event_type='memory.read_sealed_v1';")=="2"
    verify_read_fences(sql,workspace,actor,archive,memory,perspective)
    from test_text_export import fetch_export, inspect_zip, verify_text_export
    verify_text_export(owner,peer,root,f"workspaces/{other_workspace}/archives/{archive}",actor,memory,perspective,sql,text,missing_read_key)
    assert sql("SELECT has_column_privilege('legasee_api','legasee.perspective','body_box','select');")=="f"
    owner.api(create,{**dated,"title":"Changed"},key,409)
    for bad in ({**dated,"occurredEnd":"1985-12-31"},{**unknown,"occurredStart":"1980-01-01"},
                {**unknown,"datePrecision":"year"},{**unknown,"perspective":{"body":" ","language":"de"}},
                {**unknown,"perspective":{**unknown["perspective"],"authorAccountId":actor}}):
        owner.api(create,bad,status=422)
    page=owner.api(timeline+"?limit=1")
    assert page["items"]==[row] and page["nextCursor"]
    cursor="?cursor="+quote(page["nextCursor"])
    assert owner.api(timeline+cursor)=={"items":[unknown_row],"nextCursor":None}
    assert unknown_row["occurredStart"] is None and unknown_row["occurredEnd"] is None
    peer.api(timeline,status=404)
    peer.api(create,unknown,status=404)
    owner.api(f"workspaces/{other_workspace}/archives/{archive}/timeline",status=404)
    peer.api(f"workspaces/{workspace}/archives/{peer_archive}/timeline"+cursor,status=422)
    owner.api(f"workspaces/{workspace}/archives"+cursor,status=422)
    other=owner.api("workspaces",{"name":"Other timeline fixture"},status=201)["id"]
    second=owner.api(f"workspaces/{other}/archives",{"title":"Another timeline"},status=201)["id"]
    owner.api(f"workspaces/{other}/archives/{second}/timeline"+cursor,status=422)
    empty_manifest,_=inspect_zip(fetch_export(owner,f"workspaces/{other}/archives/{second}"),"en")
    assert empty_manifest["entities"]["memories"]["count"]==0 and empty_manifest["entities"]["authors"]["count"]==0
    verify_title_search(owner,peer,root,f"workspaces/{other}/archives/{second}",
                        f"workspaces/{workspace}/archives/{peer_archive}",f"workspaces/{other_workspace}/archives/{archive}",
                        row,unknown_row,page["nextCursor"],sql)

    before=sql("SELECT count(*) FROM legasee.resource;")
    sql("ALTER TABLE legasee.outbox_event ADD CONSTRAINT fixture_memory_failure CHECK(event_type<>'memory.created') NOT VALID;")
    owner.api(create,dated,status=500)
    sql("ALTER TABLE legasee.outbox_event DROP CONSTRAINT fixture_memory_failure;")
    assert sql("SELECT count(*) FROM legasee.resource;")==before
    sql(f"UPDATE legasee.resource SET state='blocked' WHERE id='{perspective}';")
    _,hidden_perspective=inspect_zip(fetch_export(owner,root),"en")
    assert all(b"Year fixture" not in v and question["en"].encode() not in v for v in hidden_perspective.values())
    owner.api(read,status=404)
    assert owner.api(timeline)["items"][0]=={**row,"perspective":None}
    assert owner.api(root+"/search",{"q":"year"})=={"items":[{**row,"perspective":None}],"nextCursor":None}
    assert owner.api(root+"/search",{"hasQuestion":True})=={"items":[],"nextCursor":None}
    assert owner.api(root+"/search",{"hasQuestion":False})=={"items":[unknown_row],"nextCursor":None}
    owner.api(create,dated,key,404)
    owner.api(create,{**dated,"title":"Changed"},key,404)
    sql(f"UPDATE legasee.resource SET state='blocked' WHERE id='{memory}';")
    assert owner.api(timeline)=={"items":[unknown_row],"nextCursor":None}
    owner.api(create,dated,key,404)
    sql(f"UPDATE legasee.workspace SET state='read_only' WHERE id='{workspace}';")
    _,scoped=inspect_zip(fetch_export(owner,root),"en")
    assert b"Undated fixture" in scoped["data/memories.json"] and all(b"Year fixture" not in v for v in scoped.values())
    undated_read=root+f"/memories/{unknown_row['id']}/perspectives/{unknown_row['perspective']['id']}/body"
    assert owner.api(undated_read)=={"body":text}
    owner.api(create,unknown,status=403)
    assert owner.api(timeline)["items"]==[unknown_row]
    assert owner.api(root+"/search",{"q":"fixture"})=={"items":[unknown_row],"nextCursor":None}
    sql(f"UPDATE legasee.workspace SET state='active' WHERE id='{workspace}';")
    sql(f"UPDATE legasee.resource SET state='blocked' WHERE id='{archive}';")
    fetch_export(owner,root,404)
    owner.api(undated_read,status=404)
    owner.api(timeline,status=404)
    owner.api(root+"/search",{"q":"fixture"},status=404)
    owner.api(root+"/search",{"language":"de","hasQuestion":False},status=404)
    owner.api(create,unknown,status=404)
    # Bind the real test owner's issuer and subject before assuming the API role.
    # The undated memory is still active; only its ancestor blocks these rows.
    check=sql(f"""BEGIN;
      SELECT set_config('legasee.issuer',issuer,true),set_config('legasee.subject',subject,true) FROM legasee.account WHERE id='{actor}';
      SELECT set_config('legasee.actor','{actor}',true),set_config('legasee.tenant','{workspace}',true);
      SET LOCAL ROLE legasee_api;
      SELECT count(*) FROM legasee.resource WHERE id IN ('{unknown_row["id"]}','{unknown_row["perspective"]["id"]}');
      SELECT count(*) FROM legasee.memory WHERE resource_id='{unknown_row["id"]}';
      SELECT count(resource_id) FROM legasee.perspective WHERE memory_id='{unknown_row["id"]}'; ROLLBACK;""")
    assert check.splitlines()[-3:]==["0","0","0"]
    sql(f"UPDATE legasee.resource SET state='active' WHERE id='{archive}';")
    print("PASS encrypted verbatim recollection, attribution, uncertain dates, timeline, scope and atomic replay",flush=True)
