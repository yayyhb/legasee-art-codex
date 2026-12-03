BEGIN;
SET LOCAL ROLE legasee_schema;
SET LOCAL search_path=legasee,pg_catalog;
ALTER TABLE validation_job DROP CONSTRAINT validation_job_state_check;
ALTER TABLE validation_job ADD CHECK (state IN ('queued','running','cancelled','dead_letter','completed'));
ALTER TABLE validation_job ADD COLUMN verdict text CHECK (verdict IN ('pcm_match','unsupported'));
ALTER TABLE validation_job ADD CHECK ((state='completed')=(verdict IS NOT NULL));

-- renew_validation locks the job and all authority rows until transaction end.
CREATE FUNCTION validation_source(e uuid,n integer)
RETURNS TABLE(workspace_id uuid,upload_id uuid,byte_size integer,sha256 text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,legasee,pg_temp AS $$
BEGIN
  IF renew_validation(e,n) THEN
    RETURN QUERY SELECT u.workspace_id,u.id,u.byte_size,u.sha256
      FROM validation_job j JOIN upload_session u ON u.media_id=j.media_id
      WHERE j.event_id=e AND u.phase='quarantined';
  END IF;
END $$;

CREATE POLICY broker_result ON outbox_event FOR INSERT TO legasee_schema
  WITH CHECK (event_type='media.validation_completed' AND EXISTS
    (SELECT FROM validation_job j WHERE j.media_id=aggregate_id AND j.state='completed'
      AND j.actor_id=outbox_event.actor_id AND j.workspace_id=outbox_event.workspace_id));
-- Reserve this event type to the broker transaction.
CREATE POLICY reserve_result_event ON outbox_event AS RESTRICTIVE FOR INSERT TO legasee_api
  WITH CHECK (event_type<>'media.validation_completed');
CREATE FUNCTION finish_validation(e uuid,n integer,result text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,legasee,pg_temp AS $$
DECLARE job validation_job;
BEGIN
  IF result IS NULL OR result NOT IN ('pcm_match','unsupported') THEN RETURN false; END IF;
  IF NOT renew_validation(e,n) THEN RETURN false; END IF;
  UPDATE validation_job SET state='completed',lease_until=NULL,verdict=result
    WHERE event_id=e AND attempt=n AND lease_until>clock_timestamp() RETURNING * INTO job;
  IF NOT FOUND THEN RETURN false; END IF;
  INSERT INTO outbox_event(workspace_id,actor_id,aggregate_id,event_type)
    VALUES(job.workspace_id,job.actor_id,job.media_id,'media.validation_completed');
  RETURN true;
END $$;

CREATE FUNCTION upload_validation(asset uuid) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,legasee,pg_temp AS $$
DECLARE job validation_job;
BEGIN
  SELECT * INTO job FROM validation_job WHERE media_id=asset AND workspace_id=tenant()
    AND actor_id=actor() AND state='completed';
  IF FOUND AND current_validation_scope(job) THEN RETURN job.verdict; END IF;
  RETURN NULL;
END $$;
REVOKE ALL ON FUNCTION validation_source(uuid,integer),finish_validation(uuid,integer,text),
  upload_validation(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION validation_source(uuid,integer),finish_validation(uuid,integer,text)
  TO legasee_validation_broker;
GRANT EXECUTE ON FUNCTION upload_validation(uuid) TO legasee_api;
COMMIT;
