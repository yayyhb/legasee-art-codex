BEGIN;
SET LOCAL ROLE legasee_schema;
SET LOCAL search_path=legasee,pg_catalog;

-- Existing structural verdicts predate the decoder and carry no evidence of it.
ALTER TABLE validation_job ADD COLUMN pcm_decode_recipe smallint;
ALTER TABLE validation_job ADD CHECK (pcm_decode_recipe IS NULL OR
  (pcm_decode_recipe=1 AND state='completed' AND verdict IS NOT DISTINCT FROM 'pcm_match'));

CREATE FUNCTION finish_pcm_decode(e uuid,n integer) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,legasee,pg_temp AS $$
BEGIN
  IF NOT finish_validation(e,n,'pcm_match') THEN RETURN false; END IF;
  -- The existing finalizer holds the job and authority locks through commit.
  -- Its verdict, outbox event and recipe therefore succeed or roll back together.
  UPDATE validation_job SET pcm_decode_recipe=1 WHERE event_id=e AND attempt=n;
  IF NOT FOUND THEN RAISE EXCEPTION 'Missing completed validation job'; END IF;
  RETURN true;
END $$;
REVOKE ALL ON FUNCTION finish_pcm_decode(uuid,integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION finish_pcm_decode(uuid,integer) TO legasee_validation_broker;
COMMIT;
