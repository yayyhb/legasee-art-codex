BEGIN;
SET LOCAL ROLE legasee_schema;
SET LOCAL search_path=legasee,pg_catalog;

-- Editorial IDs name a fixed pair of translations. Revise wording under a new ID.
CREATE TABLE question_prompt (
  id text PRIMARY KEY CHECK (id ~ '^[a-z][a-z0-9-]{0,63}$'),
  de text NOT NULL CHECK (length(de) BETWEEN 1 AND 200),
  en text NOT NULL CHECK (length(en) BETWEEN 1 AND 200),
  enabled boolean NOT NULL DEFAULT true
);
INSERT INTO question_prompt (id,de,en) VALUES
  ('childhood-place-v1','An welchen Ort aus deiner Kindheit erinnerst du dich?','What place do you remember from your childhood?'),
  ('everyday-music-v1','Welche Musik erinnert dich an einen bestimmten Moment?','What music reminds you of a particular moment?'),
  ('learned-skill-v1','Was hast du von einem anderen Menschen gelernt?','What have you learned from another person?');
CREATE FUNCTION keep_question_wording() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'A revised question needs a new editorial ID' USING ERRCODE='23514';
END $$;
CREATE TRIGGER fixed_question_wording BEFORE UPDATE OF id,de,en ON question_prompt
  FOR EACH ROW WHEN ((OLD.id,OLD.de,OLD.en) IS DISTINCT FROM (NEW.id,NEW.de,NEW.en))
  EXECUTE FUNCTION keep_question_wording();
ALTER TABLE perspective ADD question_prompt_id text REFERENCES question_prompt(id);
GRANT SELECT ON question_prompt TO legasee_api;
GRANT SELECT (question_prompt_id) ON perspective TO legasee_api;

-- Preserve the existing lease, scope and delivery checks. Include only the
-- question attached to each perspective already selected for this export.
CREATE OR REPLACE FUNCTION next_text_export() RETURNS TABLE(id uuid,pub jsonb,locale text,title text,items jsonb)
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
      'questionPrompt',CASE WHEN q.id IS NOT NULL THEN jsonb_build_object('id',q.id,'de',q.de,'en',q.en) END,
      'recordedAt',to_char(pr.created_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'),
      'context',concat_ws('/',job.workspace_id,job.archive_id,m.resource_id,p.resource_id,'body-v1'),
      'box',encode(p.body_box,'base64')) ORDER BY entry.n),'[]')
    FROM jsonb_array_elements(job.scope_snapshot->'items') WITH ORDINALITY AS entry(value,n)
    JOIN memory m ON m.resource_id=(entry.value->>'m')::uuid JOIN perspective p ON p.resource_id=(entry.value->>'p')::uuid
    JOIN resource pr ON pr.id=p.resource_id LEFT JOIN question_prompt q ON q.id=p.question_prompt_id)
    FROM archive ar WHERE ar.resource_id=job.archive_id;
END $$;
COMMIT;
