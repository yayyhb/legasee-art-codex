BEGIN;
SET LOCAL ROLE legasee_schema;
SET LOCAL search_path=legasee,pg_catalog;

-- A short-lived request contains a public response key and, after execution,
-- a JWE for that request alone. The corresponding private key lives in the API call.
CREATE TABLE memory_read_request (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL, owner_id uuid NOT NULL,
  archive_id uuid NOT NULL, memory_id uuid NOT NULL, perspective_id uuid NOT NULL,
  scope_versions text[] NOT NULL, response_key jsonb NOT NULL,
  expires_at timestamptz NOT NULL DEFAULT clock_timestamp()+interval '10 seconds',
  finished boolean NOT NULL DEFAULT false, sealed_reply text CHECK (length(sealed_reply)<=24576)
);
CREATE INDEX memory_read_expiry ON memory_read_request(expires_at);
ALTER TABLE memory_read_request ENABLE ROW LEVEL SECURITY;
ALTER TABLE memory_read_request FORCE ROW LEVEL SECURITY;
CREATE POLICY read_functions ON memory_read_request TO legasee_schema USING (true);
CREATE POLICY memory_key_operation ON outbox_event FOR INSERT TO legasee_schema WITH CHECK (
  event_type IN ('memory.read_sealed_v1','memory.read_failed_v1') AND EXISTS (
    SELECT FROM memory_read_request q WHERE q.id::text=current_setting('legasee.memory_read',true)
      AND q.finished AND q.workspace_id=outbox_event.workspace_id AND q.owner_id=outbox_event.actor_id
      AND q.perspective_id=outbox_event.aggregate_id));
CREATE POLICY reserve_memory_key_operation ON outbox_event AS RESTRICTIVE FOR INSERT TO legasee_api
  WITH CHECK (event_type NOT IN ('memory.read_sealed_v1','memory.read_failed_v1'));
CREATE POLICY read_memory_metadata ON memory FOR SELECT TO legasee_schema USING (workspace_id=tenant());
CREATE POLICY read_perspective_source ON perspective FOR SELECT TO legasee_schema
  USING (workspace_id=tenant() AND author_account_id=actor());

CREATE FUNCTION memory_read_scope(root_id uuid, memory_id uuid, perspective_id uuid)
RETURNS text[] LANGUAGE sql VOLATILE SET search_path=pg_catalog,legasee,pg_temp AS $$
  SELECT ARRAY[a.intake_epoch::text,w.intake_epoch::text,member.intake_epoch::text,
    root.intake_epoch::text,mr.intake_epoch::text,pr.intake_epoch::text,
    root.version::text,mr.version::text,pr.version::text]
  FROM workspace w JOIN account a ON a.id=actor() AND a.active
  JOIN workspace_member member ON member.workspace_id=w.id AND member.account_id=a.id AND member.state='active'
  JOIN resource root ON root.workspace_id=w.id AND root.id=$1 AND root.kind='archive'
  JOIN resource mr ON mr.workspace_id=w.id AND mr.id=$2 AND mr.parent_id=root.id AND mr.kind='memory'
  JOIN resource pr ON pr.workspace_id=w.id AND pr.id=$3 AND pr.parent_id=mr.id AND pr.kind='perspective'
  JOIN memory m ON m.resource_id=mr.id AND m.initial_perspective_id=pr.id
  JOIN perspective p ON p.resource_id=pr.id AND p.author_account_id=a.id
  WHERE w.id=tenant() AND w.state IN ('active','read_only')
    AND root.controller_account_id=a.id AND mr.controller_account_id=a.id AND pr.controller_account_id=a.id
    AND root.state='active' AND mr.state='active' AND pr.state='active'
  FOR SHARE OF a,w,member,root,mr,pr
$$;

CREATE FUNCTION request_memory_read(root_id uuid, mid uuid, pid uuid, pub jsonb)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,legasee,pg_temp AS $$
DECLARE versions text[]; ticket uuid;
BEGIN
  IF NOT lock_intake_scope(root_id,NULL) THEN RETURN NULL; END IF;
  versions:=memory_read_scope(root_id,mid,pid);
  IF versions IS NULL THEN RETURN NULL; END IF;
  IF NOT (jsonb_typeof(pub)='object' AND pub->>'kty'='EC' AND pub->>'crv'='P-256'
    AND pub->>'x' ~ '^[A-Za-z0-9_-]{43}$' AND pub->>'y' ~ '^[A-Za-z0-9_-]{43}$')
    OR NOT (pub ?& ARRAY['kty','crv','x','y']) OR pub-ARRAY['kty','crv','x','y']<>'{}'::jsonb
    THEN RAISE EXCEPTION 'Invalid response key'; END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended('memory-read/'||actor()::text,0));
  DELETE FROM memory_read_request WHERE expires_at<=clock_timestamp();
  IF (SELECT count(*) FROM memory_read_request WHERE owner_id=actor())>=32 THEN
    RAISE EXCEPTION 'Too many active reads' USING ERRCODE='53300';
  END IF;
  INSERT INTO memory_read_request(workspace_id,owner_id,archive_id,memory_id,perspective_id,scope_versions,response_key)
  VALUES(tenant(),actor(),root_id,mid,pid,versions,pub) RETURNING id INTO ticket;
  RETURN ticket;
END $$;

-- Claim, decryption and completion use one worker transaction. On disconnect
-- PostgreSQL rolls back the claim and releases the authorization locks.
CREATE FUNCTION next_memory_read() RETURNS TABLE(id uuid,context text,box bytea,pub jsonb)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,legasee,pg_temp AS $$
DECLARE job memory_read_request;
BEGIN
  DELETE FROM memory_read_request WHERE expires_at<=clock_timestamp();
  SELECT * INTO job FROM memory_read_request q WHERE NOT q.finished AND q.expires_at>clock_timestamp()
    ORDER BY q.expires_at LIMIT 1 FOR UPDATE SKIP LOCKED;
  IF NOT FOUND THEN RETURN; END IF;
  PERFORM set_config('legasee.actor',job.owner_id::text,true),set_config('legasee.tenant',job.workspace_id::text,true);
  IF memory_read_scope(job.archive_id,job.memory_id,job.perspective_id) IS DISTINCT FROM job.scope_versions THEN
    DELETE FROM memory_read_request WHERE memory_read_request.id=job.id;
    RETURN;
  END IF;
  PERFORM set_config('legasee.memory_read',job.id::text,true);
  RETURN QUERY SELECT job.id,concat_ws('/',job.workspace_id,job.archive_id,job.memory_id,job.perspective_id,'body-v1'),
    p.body_box,job.response_key FROM perspective p WHERE p.resource_id=job.perspective_id;
END $$;

CREATE FUNCTION finish_memory_read(ticket uuid,reply text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,legasee,pg_temp AS $$
DECLARE job memory_read_request;
BEGIN
  UPDATE memory_read_request SET finished=true,sealed_reply=reply WHERE id=ticket AND NOT finished
    AND id::text=current_setting('legasee.memory_read',true) AND expires_at>clock_timestamp() RETURNING * INTO job;
  IF FOUND THEN
    INSERT INTO outbox_event(workspace_id,actor_id,aggregate_id,event_type)
    VALUES(job.workspace_id,job.owner_id,job.perspective_id,
      CASE WHEN reply IS NULL THEN 'memory.read_failed_v1' ELSE 'memory.read_sealed_v1' END);
  END IF;
END $$;

CREATE FUNCTION memory_read_pending(ticket uuid) RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,legasee,pg_temp AS $$
  SELECT EXISTS (SELECT FROM memory_read_request WHERE id=ticket AND owner_id=actor() AND workspace_id=tenant()
    AND NOT finished AND expires_at>clock_timestamp())
$$;
CREATE FUNCTION collect_memory_read(ticket uuid) RETURNS TABLE(state text,reply text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,legasee,pg_temp AS $$
DECLARE job memory_read_request;
BEGIN
  SELECT * INTO job FROM memory_read_request WHERE id=ticket AND owner_id=actor() AND workspace_id=tenant() FOR UPDATE;
  IF NOT FOUND THEN RETURN; END IF;
  IF NOT lock_intake_scope(job.archive_id,NULL) OR
     memory_read_scope(job.archive_id,job.memory_id,job.perspective_id) IS DISTINCT FROM job.scope_versions THEN RETURN; END IF;
  DELETE FROM memory_read_request WHERE id=ticket
    RETURNING CASE WHEN finished AND expires_at>clock_timestamp() THEN sealed_reply END INTO reply;
  IF FOUND THEN state:=CASE WHEN reply IS NULL THEN 'unavailable' ELSE 'ready' END; RETURN NEXT; END IF;
END $$;

REVOKE ALL ON FUNCTION memory_read_scope(uuid,uuid,uuid),request_memory_read(uuid,uuid,uuid,jsonb),
  memory_read_pending(uuid),collect_memory_read(uuid),next_memory_read(),finish_memory_read(uuid,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION request_memory_read(uuid,uuid,uuid,jsonb),memory_read_pending(uuid),collect_memory_read(uuid) TO legasee_api;
GRANT EXECUTE ON FUNCTION next_memory_read(),finish_memory_read(uuid,text) TO legasee_validation_broker;
COMMIT;
