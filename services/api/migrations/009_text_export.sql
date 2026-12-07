BEGIN;
SET LOCAL ROLE legasee_schema;
SET LOCAL search_path=legasee,pg_catalog;

CREATE TABLE text_export_request (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL, owner_id uuid NOT NULL,
  archive_id uuid NOT NULL, scope_snapshot jsonb NOT NULL, response_key jsonb NOT NULL,
  locale text NOT NULL CHECK(locale IN ('de','en')),
  expires_at timestamptz NOT NULL DEFAULT clock_timestamp()+interval '45 seconds',
  finished boolean NOT NULL DEFAULT false, sealed_reply text CHECK(length(sealed_reply)<=16777216)
);
CREATE INDEX text_export_expiry ON text_export_request(expires_at);
ALTER TABLE text_export_request ENABLE ROW LEVEL SECURITY;
ALTER TABLE text_export_request FORCE ROW LEVEL SECURITY;
CREATE POLICY export_functions ON text_export_request TO legasee_schema USING(true);
CREATE POLICY export_archive_label ON archive FOR SELECT TO legasee_schema USING(workspace_id=tenant() AND EXISTS(
  SELECT FROM resource r WHERE r.id=archive.resource_id AND r.controller_account_id=actor() AND r.state='active'));
CREATE POLICY export_event ON outbox_event FOR INSERT TO legasee_schema WITH CHECK (
  event_type IN ('text_export.requested','text_export.prepared','text_export.failed') AND EXISTS (
    SELECT FROM text_export_request j WHERE j.id=aggregate_id AND j.workspace_id=outbox_event.workspace_id
      AND j.owner_id=outbox_event.actor_id));
CREATE POLICY reserve_export_event ON outbox_event AS RESTRICTIVE FOR INSERT TO legasee_api
  WITH CHECK(event_type NOT IN ('text_export.requested','text_export.prepared','text_export.failed'));

-- Only the controller of the entire chain can export their own initial text.
-- An empty selection still has account, membership, workspace and archive fences.
CREATE FUNCTION text_export_scope(root_id uuid) RETURNS jsonb
LANGUAGE plpgsql SET search_path=pg_catalog,legasee,pg_temp AS $$
DECLARE root_scope jsonb; selected jsonb;
BEGIN
  SELECT jsonb_build_array(a.intake_epoch,w.intake_epoch,member.intake_epoch,r.intake_epoch,r.version,
      encode(sha256(convert_to(ar.title,'UTF8')),'hex')) INTO root_scope
    FROM account a JOIN workspace_member member ON member.account_id=a.id
    JOIN workspace w ON w.id=member.workspace_id JOIN resource r ON r.workspace_id=w.id
    JOIN archive ar ON ar.resource_id=r.id
    WHERE a.active AND a.id=actor() AND member.state='active' AND w.id=tenant() AND w.state IN ('active','read_only')
      AND r.id=root_id AND r.controller_account_id=a.id AND r.state='active' AND r.kind='archive'
    FOR SHARE OF a,member,w,r;
  IF NOT FOUND THEN RETURN NULL; END IF;
  SELECT coalesce(jsonb_agg(jsonb_build_object('m',id,'p',pid,'v',versions,'digest',digest)
    ORDER BY occurred_start NULLS LAST,id),'[]') INTO selected FROM (
    SELECT m.resource_id AS id,p.resource_id AS pid,m.occurred_start,s.versions,
      encode(sha256(convert_to(jsonb_build_array(m.title,m.date_precision,m.occurred_start,m.occurred_end,
        p.language,p.claim_type,encode(sha256(p.body_box),'hex'))::text,'UTF8')),'hex') AS digest
    FROM memory m JOIN perspective p ON p.resource_id=m.initial_perspective_id AND p.memory_id=m.resource_id
    CROSS JOIN LATERAL (SELECT memory_read_scope(root_id,m.resource_id,p.resource_id) AS versions OFFSET 0) s
    WHERE m.workspace_id=tenant() AND m.archive_id=root_id AND p.author_account_id=actor() AND s.versions IS NOT NULL
    ORDER BY m.occurred_start NULLS LAST,m.resource_id LIMIT 257) eligible;
  RETURN jsonb_build_object('root',root_scope,'items',selected);
END $$;

CREATE FUNCTION request_text_export(root_id uuid,pub jsonb,lang text) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,legasee,pg_temp AS $$
DECLARE snapshot jsonb; ticket uuid;
BEGIN
  IF NOT lock_intake_scope(root_id,NULL) THEN RETURN NULL; END IF;
  snapshot:=text_export_scope(root_id);
  IF snapshot IS NULL THEN RETURN NULL; END IF;
  IF jsonb_array_length(snapshot->'items')>256 THEN RAISE EXCEPTION 'Export size limit' USING ERRCODE='54000'; END IF;
  IF (pub->>'kty'='EC' AND pub->>'crv'='P-256' AND pub->>'x' ~ '^[A-Za-z0-9_-]{43}$'
      AND pub->>'y' ~ '^[A-Za-z0-9_-]{43}$' AND pub-ARRAY['kty','crv','x','y']='{}'::jsonb) IS NOT TRUE
    THEN RAISE EXCEPTION 'Invalid response key'; END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended('text-export/'||actor()::text,0));
  DELETE FROM text_export_request WHERE expires_at<=clock_timestamp();
  IF (SELECT count(*) FROM text_export_request WHERE owner_id=actor())>=4 THEN
    RAISE EXCEPTION 'Active export limit' USING ERRCODE='53300';
  END IF;
  INSERT INTO text_export_request(workspace_id,owner_id,archive_id,scope_snapshot,response_key,locale)
    VALUES(tenant(),actor(),root_id,snapshot,pub,lang) RETURNING id INTO ticket;
  INSERT INTO outbox_event(workspace_id,actor_id,aggregate_id,event_type) VALUES(tenant(),actor(),ticket,'text_export.requested');
  RETURN ticket;
END $$;

CREATE FUNCTION next_text_export() RETURNS TABLE(id uuid,pub jsonb,locale text,title text,items jsonb)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,legasee,pg_temp AS $$
DECLARE job text_export_request;
BEGIN
  DELETE FROM text_export_request WHERE expires_at<=clock_timestamp();
  SELECT j.* INTO job FROM text_export_request j WHERE NOT j.finished AND j.expires_at>clock_timestamp()
    ORDER BY j.expires_at LIMIT 1 FOR UPDATE SKIP LOCKED;
  IF NOT FOUND THEN RETURN; END IF;
  PERFORM set_config('legasee.actor',job.owner_id::text,true),set_config('legasee.tenant',job.workspace_id::text,true);
  IF text_export_scope(job.archive_id) IS DISTINCT FROM job.scope_snapshot THEN
    DELETE FROM text_export_request j WHERE j.id=job.id;
    RETURN;
  END IF;
  PERFORM set_config('legasee.text_export',job.id::text,true);
  RETURN QUERY SELECT job.id,job.response_key,job.locale,ar.title,(
    SELECT coalesce(jsonb_agg(jsonb_build_object('title',m.title,'datePrecision',m.date_precision,
      'occurredStart',m.occurred_start,'occurredEnd',m.occurred_end,'language',p.language,'claimType',p.claim_type,
      'recordedAt',to_char(pr.created_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'),
      'context',concat_ws('/',job.workspace_id,job.archive_id,m.resource_id,p.resource_id,'body-v1'),
      'box',encode(p.body_box,'base64')) ORDER BY entry.n),'[]')
    FROM jsonb_array_elements(job.scope_snapshot->'items') WITH ORDINALITY AS entry(value,n)
    JOIN memory m ON m.resource_id=(entry.value->>'m')::uuid JOIN perspective p ON p.resource_id=(entry.value->>'p')::uuid
    JOIN resource pr ON pr.id=p.resource_id)
    FROM archive ar WHERE ar.resource_id=job.archive_id;
END $$;

CREATE FUNCTION finish_text_export(ticket uuid,reply text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,legasee,pg_temp AS $$
DECLARE job text_export_request;
BEGIN
  UPDATE text_export_request SET finished=true,sealed_reply=reply WHERE id=ticket AND NOT finished
    AND id::text=current_setting('legasee.text_export',true) AND expires_at>clock_timestamp() RETURNING * INTO job;
  IF FOUND THEN
    INSERT INTO outbox_event(workspace_id,actor_id,aggregate_id,event_type) VALUES(job.workspace_id,job.owner_id,
      ticket,CASE WHEN reply IS NULL THEN 'text_export.failed' ELSE 'text_export.prepared' END);
  END IF;
END $$;
CREATE FUNCTION text_export_pending(ticket uuid) RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,legasee,pg_temp AS $$
  SELECT EXISTS(SELECT FROM text_export_request WHERE id=ticket AND workspace_id=tenant() AND owner_id=actor()
    AND NOT finished AND expires_at>clock_timestamp())
$$;
CREATE FUNCTION collect_text_export(ticket uuid) RETURNS TABLE(state text,reply text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,legasee,pg_temp AS $$
DECLARE job text_export_request;
BEGIN
  SELECT * INTO job FROM text_export_request WHERE id=ticket AND owner_id=actor() AND workspace_id=tenant() FOR UPDATE;
  IF NOT FOUND THEN RETURN; END IF;
  IF NOT lock_intake_scope(job.archive_id,NULL) OR text_export_scope(job.archive_id) IS DISTINCT FROM job.scope_snapshot THEN RETURN; END IF;
  DELETE FROM text_export_request WHERE id=ticket RETURNING CASE WHEN finished AND expires_at>clock_timestamp() THEN sealed_reply END INTO reply;
  IF FOUND THEN state:=CASE WHEN reply IS NULL THEN 'unavailable' ELSE 'ready' END; RETURN NEXT; END IF;
END $$;

REVOKE ALL ON FUNCTION text_export_scope(uuid),request_text_export(uuid,jsonb,text),next_text_export(),
  finish_text_export(uuid,text),text_export_pending(uuid),collect_text_export(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION request_text_export(uuid,jsonb,text),text_export_pending(uuid),collect_text_export(uuid) TO legasee_api;
GRANT EXECUTE ON FUNCTION next_text_export(),finish_text_export(uuid,text) TO legasee_validation_broker;
COMMIT;
