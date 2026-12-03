-- Local, metadata-only handoff. The broker has no object, key or table privileges.
BEGIN;
CREATE ROLE legasee_validation_broker NOLOGIN;
SET LOCAL ROLE legasee_schema;
SET LOCAL search_path = legasee, pg_catalog;

-- Fence changes even if the previous state is later restored, or a member
-- leaves and rejoins. Unrelated archive edits do not invalidate this upload.
ALTER TABLE account ADD COLUMN intake_epoch uuid NOT NULL DEFAULT gen_random_uuid();
ALTER TABLE workspace ADD COLUMN intake_epoch uuid NOT NULL DEFAULT gen_random_uuid();
ALTER TABLE workspace_member ADD COLUMN intake_epoch uuid NOT NULL DEFAULT gen_random_uuid();
ALTER TABLE resource ADD COLUMN intake_epoch uuid NOT NULL DEFAULT gen_random_uuid();
CREATE FUNCTION change_intake_epoch() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  NEW.intake_epoch := pg_catalog.gen_random_uuid();
  RETURN NEW;
END $$;
CREATE TRIGGER fence_account BEFORE UPDATE OF active, issuer, subject ON account
  FOR EACH ROW EXECUTE FUNCTION change_intake_epoch();
CREATE TRIGGER fence_workspace BEFORE UPDATE OF state ON workspace
  FOR EACH ROW EXECUTE FUNCTION change_intake_epoch();
CREATE TRIGGER fence_member BEFORE UPDATE OF workspace_id, account_id, state, role ON workspace_member
  FOR EACH ROW EXECUTE FUNCTION change_intake_epoch();
CREATE TRIGGER fence_resource BEFORE UPDATE OF workspace_id, parent_id, state, controller_account_id, policy_mode ON resource
  FOR EACH ROW EXECUTE FUNCTION change_intake_epoch();

CREATE TABLE validation_job (
  event_id uuid PRIMARY KEY REFERENCES outbox_event,
  workspace_id uuid NOT NULL REFERENCES workspace,
  actor_id uuid NOT NULL REFERENCES account,
  media_id uuid UNIQUE NOT NULL,
  FOREIGN KEY (workspace_id,media_id) REFERENCES resource(workspace_id,id),
  scope_versions text[] NOT NULL,
  state text NOT NULL DEFAULT 'queued' CHECK (state IN ('queued','running','cancelled','dead_letter')),
  attempt integer NOT NULL DEFAULT 0 CHECK (attempt BETWEEN 0 AND 3),
  lease_until timestamptz,
  available_at timestamptz NOT NULL DEFAULT now(),
  CHECK (lease_until IS NULL OR available_at >= lease_until),
  CHECK ((state='running') = (lease_until IS NOT NULL))
);
ALTER TABLE validation_job ENABLE ROW LEVEL SECURITY;
ALTER TABLE validation_job FORCE ROW LEVEL SECURITY;
CREATE POLICY broker_functions ON validation_job TO legasee_schema USING (true);
CREATE INDEX validation_due ON validation_job(available_at,event_id)
  WHERE state IN ('queued','running');

-- Called only inside the schema owner's scoped functions. Lock every source
-- of authority until the caller commits its enqueue, claim or heartbeat.
CREATE FUNCTION validation_scope(asset_id uuid) RETURNS text[] LANGUAGE sql VOLATILE
SET search_path=pg_catalog,legasee,pg_temp AS $$
  SELECT ARRAY[a.intake_epoch::text,w.intake_epoch::text,m.intake_epoch::text,
               root.intake_epoch::text,r.intake_epoch::text,root.version::text,r.version::text]
    FROM upload_session u
    JOIN account a ON a.id=u.owner_id
    JOIN workspace w ON w.id=u.workspace_id
    JOIN workspace_member m ON m.workspace_id=w.id AND m.account_id=a.id
    JOIN resource root ON root.id=u.archive_id AND root.workspace_id=w.id
    JOIN resource r ON r.id=u.media_id AND r.workspace_id=w.id AND r.parent_id=root.id
    WHERE u.media_id=asset_id AND u.workspace_id=tenant() AND u.owner_id=actor()
      AND u.phase='quarantined' AND a.active AND w.state='active' AND m.state='active'
      AND root.kind='archive' AND r.kind='media' AND root.state='active' AND r.state='active'
      AND root.controller_account_id=a.id AND r.controller_account_id=a.id
    FOR SHARE OF a,w,m,root,r,u
$$;
CREATE FUNCTION enqueue_validation() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path=pg_catalog,legasee,pg_temp AS $$
BEGIN
  -- The API already bound actor and tenant for the outbox insert. The
  -- NOT NULL snapshot makes an unresolvable quarantine event roll back.
  IF NEW.actor_id IS DISTINCT FROM actor() OR NEW.workspace_id IS DISTINCT FROM tenant() THEN
    RAISE EXCEPTION 'Invalid quarantine event scope';
  END IF;
  INSERT INTO validation_job(event_id,workspace_id,actor_id,media_id,scope_versions)
    VALUES(NEW.id,NEW.workspace_id,NEW.actor_id,NEW.aggregate_id,validation_scope(NEW.aggregate_id))
    ON CONFLICT (media_id) DO NOTHING;
  RETURN NEW;
END $$;
CREATE TRIGGER quarantine_job AFTER INSERT ON outbox_event
  FOR EACH ROW WHEN (NEW.event_type='media.quarantined') EXECUTE FUNCTION enqueue_validation();

CREATE FUNCTION current_validation_scope(job validation_job) RETURNS boolean LANGUAGE plpgsql
SET search_path=pg_catalog,legasee,pg_temp AS $$
DECLARE prior_actor text := current_setting('legasee.actor',true);
        prior_tenant text := current_setting('legasee.tenant',true);
        allowed boolean;
BEGIN
  PERFORM set_config('legasee.actor',job.actor_id::text,true),
          set_config('legasee.tenant',job.workspace_id::text,true);
  allowed := job.scope_versions IS NOT DISTINCT FROM validation_scope(job.media_id);
  PERFORM set_config('legasee.actor',coalesce(prior_actor,''),true),
          set_config('legasee.tenant',coalesce(prior_tenant,''),true);
  RETURN allowed;
END $$;

CREATE FUNCTION claim_validation() RETURNS TABLE(event_id uuid, attempt integer)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,legasee,pg_temp AS $$
DECLARE job validation_job; deadline timestamptz;
BEGIN
  FOR job IN SELECT j.* FROM validation_job j
      WHERE j.state IN ('queued','running') AND j.available_at<=clock_timestamp()
      ORDER BY j.available_at,j.event_id LIMIT 16 FOR UPDATE SKIP LOCKED LOOP
    IF job.attempt=3 THEN
      UPDATE validation_job j SET state='dead_letter',lease_until=NULL WHERE j.event_id=job.event_id;
    ELSIF current_validation_scope(job) THEN
      deadline := clock_timestamp()+interval '30 seconds';
      UPDATE validation_job j SET state='running',attempt=j.attempt+1,lease_until=deadline,
        available_at=deadline+interval '1 second'*(1 << job.attempt) WHERE j.event_id=job.event_id;
      RETURN QUERY SELECT job.event_id,job.attempt+1;
      RETURN;
    ELSE
      UPDATE validation_job j SET state='cancelled',lease_until=NULL WHERE j.event_id=job.event_id;
    END IF;
  END LOOP;
END $$;

CREATE FUNCTION renew_validation(requested_event uuid, requested_attempt integer) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,legasee,pg_temp AS $$
DECLARE job validation_job; deadline timestamptz;
BEGIN
  SELECT * INTO job FROM validation_job WHERE event_id=requested_event AND state='running'
    AND attempt=requested_attempt FOR UPDATE;
  IF NOT FOUND OR job.lease_until<=clock_timestamp() THEN RETURN false; END IF;
  IF NOT current_validation_scope(job) THEN
    UPDATE validation_job SET state='cancelled',lease_until=NULL WHERE event_id=requested_event;
    RETURN false;
  END IF;
  deadline := clock_timestamp()+interval '30 seconds';
  UPDATE validation_job SET lease_until=deadline,
    available_at=deadline+interval '1 second'*(1 << (job.attempt-1))
    WHERE event_id=requested_event AND lease_until>clock_timestamp();
  RETURN FOUND;
END $$;

REVOKE ALL ON FUNCTION change_intake_epoch(),validation_scope(uuid),enqueue_validation(),
  current_validation_scope(validation_job),claim_validation(),renew_validation(uuid,integer) FROM PUBLIC;
GRANT USAGE ON SCHEMA legasee TO legasee_validation_broker;
GRANT EXECUTE ON FUNCTION claim_validation(),renew_validation(uuid,integer) TO legasee_validation_broker;
COMMIT;
