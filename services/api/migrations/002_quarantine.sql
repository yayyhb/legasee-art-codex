BEGIN;
SET LOCAL ROLE legasee_schema;
SET LOCAL search_path = legasee, pg_catalog;
ALTER TABLE resource DROP CONSTRAINT resource_kind_check;
ALTER TABLE resource ADD CHECK (kind IN ('archive','person','media'));

CREATE TABLE upload_session (
  id uuid PRIMARY KEY, workspace_id uuid NOT NULL, archive_id uuid NOT NULL,
  media_id uuid UNIQUE NOT NULL, kind text GENERATED ALWAYS AS ('media'::text) STORED,
  owner_id uuid NOT NULL REFERENCES account, byte_size integer NOT NULL CHECK (byte_size BETWEEN 1 AND 1048576),
  sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'), metadata_box bytea NOT NULL,
  phase text NOT NULL DEFAULT 'reserved'
    CHECK (phase IN ('reserved','received','finalizing','quarantined','cancelled','expired')),
  part_box bytea, expires_at timestamptz NOT NULL DEFAULT (now()+interval '15 minutes'),
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK ((phase IN ('received','finalizing')) = (part_box IS NOT NULL)),
  FOREIGN KEY (workspace_id,media_id,kind) REFERENCES resource(workspace_id,id,kind),
  FOREIGN KEY (workspace_id,media_id,archive_id) REFERENCES resource(workspace_id,id,parent_id),
  FOREIGN KEY (workspace_id,archive_id) REFERENCES archive(workspace_id,resource_id)
);
CREATE INDEX upload_budget ON upload_session(workspace_id,phase,expires_at);
ALTER TABLE upload_session ENABLE ROW LEVEL SECURITY;
ALTER TABLE upload_session FORCE ROW LEVEL SECURITY;
CREATE POLICY scoped_intake ON upload_session TO legasee_api
USING (workspace_id=tenant() AND owner_id=actor() AND EXISTS (SELECT FROM archive a WHERE a.resource_id=archive_id)
       AND EXISTS (SELECT FROM resource r WHERE r.id=media_id))
WITH CHECK (workspace_id=tenant() AND owner_id=actor() AND EXISTS (SELECT FROM archive a WHERE a.resource_id=archive_id)
       AND EXISTS (SELECT FROM resource r WHERE r.id=media_id)
       AND EXISTS (SELECT FROM workspace w WHERE w.id=workspace_id AND w.state='active'));
CREATE POLICY maintenance ON upload_session TO legasee_schema USING (true);

-- Only the NOLOGIN schema owner runs this guard. Row locks order intake commits
-- against membership, account, workspace and object revocation. No caller receives row data.
CREATE POLICY guard_account_read ON account FOR SELECT TO legasee_schema USING (id=actor());
CREATE POLICY guard_account_lock ON account FOR UPDATE TO legasee_schema USING (id=actor()) WITH CHECK (false);
CREATE POLICY guard_member_read ON workspace_member FOR SELECT TO legasee_schema USING (account_id=actor() AND workspace_id=tenant());
CREATE POLICY guard_member_lock ON workspace_member FOR UPDATE TO legasee_schema USING (account_id=actor() AND workspace_id=tenant()) WITH CHECK (false);
CREATE POLICY guard_workspace_read ON workspace FOR SELECT TO legasee_schema USING (id=tenant());
CREATE POLICY guard_workspace_lock ON workspace FOR UPDATE TO legasee_schema USING (id=tenant()) WITH CHECK (false);
CREATE POLICY guard_resource_read ON resource FOR SELECT TO legasee_schema USING (workspace_id=tenant() AND controller_account_id=actor());
CREATE POLICY guard_resource_lock ON resource FOR UPDATE TO legasee_schema USING (workspace_id=tenant() AND controller_account_id=actor()) WITH CHECK (false);
CREATE FUNCTION lock_intake_scope(root_id uuid, asset_id uuid) RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
SET search_path=pg_catalog,legasee,pg_temp AS $$
BEGIN
  PERFORM FROM account WHERE id=actor() AND active AND issuer=current_setting('legasee.issuer',true)
    AND subject=current_setting('legasee.subject',true) FOR SHARE;
  IF NOT FOUND THEN RETURN false; END IF;
  PERFORM FROM workspace WHERE id=tenant() AND state<>'closed' FOR SHARE;
  IF NOT FOUND THEN RETURN false; END IF;
  PERFORM FROM workspace_member WHERE workspace_id=tenant() AND account_id=actor() AND state='active' FOR SHARE;
  IF NOT FOUND THEN RETURN false; END IF;
  PERFORM FROM resource WHERE id=root_id AND workspace_id=tenant() AND controller_account_id=actor()
    AND kind='archive' AND state='active' FOR SHARE;
  IF NOT FOUND THEN RETURN false; END IF;
  IF asset_id IS NULL THEN RETURN true; END IF;
  PERFORM FROM resource WHERE id=asset_id AND parent_id=root_id AND workspace_id=tenant()
    AND controller_account_id=actor() AND kind='media' AND state='active' FOR SHARE;
  RETURN FOUND;
END $$;
REVOKE ALL ON FUNCTION lock_intake_scope(uuid,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION lock_intake_scope(uuid,uuid) TO legasee_api;

-- Check the whole workspace, including reservations hidden from the caller.
CREATE FUNCTION check_upload_budget() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path=pg_catalog,legasee,pg_temp AS $$
DECLARE used_bytes bigint; open_count bigint;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended('upload-budget/' || NEW.workspace_id::text,0));
  SELECT coalesce(sum(byte_size),0),count(*) INTO used_bytes,open_count FROM upload_session
    WHERE workspace_id=NEW.workspace_id AND (phase IN ('finalizing','quarantined') OR
      (phase IN ('reserved','received') AND expires_at>clock_timestamp()));
  IF used_bytes + NEW.byte_size > 4194304 OR open_count >= 64 THEN
    RAISE EXCEPTION USING ERRCODE='P4001', MESSAGE='local upload budget';
  END IF;
  RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION check_upload_budget() FROM PUBLIC;
CREATE TRIGGER reserve_upload BEFORE INSERT ON upload_session FOR EACH ROW EXECUTE FUNCTION check_upload_budget();
GRANT SELECT, INSERT, UPDATE (phase,part_box) ON upload_session TO legasee_api;
COMMIT;
