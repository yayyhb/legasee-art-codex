"""D-15 database handoff exercised on events from real authenticated uploads."""
from concurrent.futures import ThreadPoolExecutor


def verify_queue(sql, workspace, owner, media, upload, validate_one):
    def broker(statement):
        return sql("SET ROLE legasee_validation_broker; " + statement)

    def claim():
        return broker("SELECT event_id,attempt FROM legasee.claim_validation();")

    def event_for(asset):
        return sql(f"SELECT event_id FROM legasee.validation_job WHERE media_id='{asset}';")

    event = event_for(media)
    assert event  # also requires exactly one job after the earlier completion replay
    assert sql("SELECT has_function_privilege('legasee_api','legasee.claim_validation()','execute') "
               "OR has_table_privilege('legasee_api','legasee.validation_job','select') "
               "OR has_table_privilege('legasee_validation_broker','legasee.upload_session','select') "
               "OR has_table_privilege('legasee_validation_broker','legasee.validation_job','update') "
               "OR has_function_privilege('legasee_api','legasee.validation_source(uuid,integer)','execute') "
               "OR has_function_privilege('legasee_api','legasee.finish_validation(uuid,integer,text)','execute');") == "f"
    # Move unrelated browser fixtures outside the due window in this disposable DB.
    sql(f"UPDATE legasee.validation_job SET available_at=now()+interval '1 day' WHERE workspace_id<>'{workspace}';")
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(lambda _: claim(), range(2)))
    assert sorted(results) == ["", f"{event}|1"]

    def renew(job, attempt):
        return broker(f"SELECT legasee.renew_validation('{job}',{attempt});")

    assert renew(event, 1) == "t"
    assert broker(f"SELECT count(*) FROM legasee.validation_source('{event}',2);")=="0"
    assert broker(f"SELECT legasee.finish_validation('{event}',2,'pcm_match');")=="f"
    for attempt in range(1, 4):
        sql(f"UPDATE legasee.validation_job SET lease_until=now()-interval '1 second', "
            f"available_at=now()+interval '1 minute' WHERE event_id='{event}';")
        assert renew(event, attempt) == "f" and claim() == ""
        sql(f"UPDATE legasee.validation_job SET available_at=now() WHERE event_id='{event}';")
        next_claim = claim()
        if attempt < 3:
            assert next_claim == f"{event}|{attempt+1}" and renew(event, attempt) == "f"
        else:
            assert next_claim == ""
    assert sql(f"SELECT state,attempt FROM legasee.validation_job WHERE event_id='{event}';") == "dead_letter|3"

    revoked_asset = upload()
    revoked = event_for(revoked_asset)
    member = f"workspace_id='{workspace}' AND account_id='{owner}'"
    sql(f"UPDATE legasee.workspace_member SET state='suspended' WHERE {member};")
    sql(f"UPDATE legasee.workspace_member SET state='active' WHERE {member};")
    assert validate_one() == "idle"
    assert sql(f"SELECT state FROM legasee.validation_job WHERE event_id='{revoked}';") == "cancelled"
    assert sql(f"SELECT phase FROM legasee.upload_session WHERE media_id='{revoked_asset}';")=="quarantined"

    asset = upload()
    changed = event_for(asset)
    assert claim() == f"{changed}|1"
    sql(f"UPDATE legasee.resource SET version=version+1 WHERE id='{asset}';")
    assert broker(f"SELECT legasee.finish_validation('{changed}',1,'pcm_match');")=="f"
    assert broker(f"SELECT count(*) FROM legasee.validation_source('{changed}',1);")=="0"
    assert sql(f"SELECT state FROM legasee.validation_job WHERE event_id='{changed}';") == "cancelled"
    print("PASS atomic validation jobs, exclusive claims, bounded retries, stale leases and revoked scopes", flush=True)

    corrupt = upload()
    sql(f"UPDATE legasee.upload_session SET sha256=repeat('0',64) WHERE media_id='{corrupt}';")
    try:
        validate_one()
    except RuntimeError as err:
        assert str(err)=="Validation broker operation failed"
    else:
        raise AssertionError("Corrupt source was processed")
    assert sql(f"SELECT state,verdict IS NULL FROM legasee.validation_job WHERE media_id='{corrupt}';")=="running|t"
    sql(f"UPDATE legasee.validation_job SET available_at=now()+interval '1 day' WHERE media_id='{corrupt}';")
    assert sql(f"SELECT count(*) FROM legasee.outbox_event WHERE aggregate_id IN ('{revoked_asset}','{asset}','{corrupt}') "
               "AND event_type='media.validation_completed';")=="0"

    fresh = upload()
    sql("ALTER TABLE legasee.outbox_event ADD CONSTRAINT fixture_result_failure "
        "CHECK(event_type<>'media.validation_completed') NOT VALID;")
    try:
        validate_one()
    except RuntimeError as err:
        assert str(err)=="Validation broker operation failed"
    else:
        raise AssertionError("Expected outbox failure")
    sql("ALTER TABLE legasee.outbox_event DROP CONSTRAINT fixture_result_failure;")
    assert sql(f"SELECT state,verdict IS NULL FROM legasee.validation_job WHERE media_id='{fresh}';")=="running|t"
    sql(f"UPDATE legasee.validation_job SET available_at=now(),lease_until=now() WHERE media_id='{fresh}';")
    assert validate_one()=="completed"
    assert broker(f"SELECT legasee.finish_validation('{event_for(fresh)}',2,'pcm_match');")=="f"
    assert sql(f"SELECT count(*) FROM legasee.outbox_event WHERE aggregate_id='{fresh}' "
               "AND event_type='media.validation_completed';")=="1"
    print("PASS integrity failure, revoked verdict, atomic verdict rollback and single result on retry",flush=True)
    return fresh
