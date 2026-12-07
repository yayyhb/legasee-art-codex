BEGIN;
SET LOCAL ROLE legasee_schema;
SET LOCAL search_path=legasee,pg_catalog;
ALTER TABLE resource DROP CONSTRAINT resource_kind_check;
ALTER TABLE resource ADD CHECK (kind IN ('archive','person','media','memory','perspective'));

CREATE TABLE memory (
  workspace_id uuid NOT NULL, resource_id uuid PRIMARY KEY, archive_id uuid NOT NULL,
  kind text GENERATED ALWAYS AS ('memory'::text) STORED,
  title text NOT NULL CHECK (length(title) BETWEEN 1 AND 200),
  date_precision text NOT NULL CHECK (date_precision IN ('unknown','year')),
  occurred_start date, occurred_end date, initial_perspective_id uuid NOT NULL,
  CHECK ((date_precision='unknown' AND occurred_start IS NULL AND occurred_end IS NULL) OR
         (date_precision='year' AND occurred_start IS NOT NULL AND occurred_end IS NOT NULL AND
          occurred_start BETWEEN DATE '0001-01-01' AND DATE '9999-01-01' AND
          extract(month FROM occurred_start)=1 AND extract(day FROM occurred_start)=1 AND
          occurred_end=(occurred_start+interval '1 year'-interval '1 day')::date)),
  UNIQUE(workspace_id,resource_id),
  FOREIGN KEY(workspace_id,resource_id,kind) REFERENCES resource(workspace_id,id,kind),
  FOREIGN KEY(workspace_id,resource_id,archive_id) REFERENCES resource(workspace_id,id,parent_id),
  FOREIGN KEY(workspace_id,archive_id) REFERENCES archive(workspace_id,resource_id)
);
-- Preserve the original archive-parent constraint for all existing child kinds.
-- A perspective instead requires a memory subtype as its authorization parent.
DO $$
DECLARE old_parent name;
BEGIN
  SELECT conname INTO STRICT old_parent FROM pg_constraint WHERE conrelid='resource'::regclass
    AND contype='f' AND confrelid='archive'::regclass;
  EXECUTE format('ALTER TABLE resource DROP CONSTRAINT %I',old_parent);
END $$;
ALTER TABLE resource
  ADD archive_parent uuid GENERATED ALWAYS AS (CASE WHEN kind<>'perspective' THEN parent_id END) STORED,
  ADD memory_parent uuid GENERATED ALWAYS AS (CASE WHEN kind='perspective' THEN parent_id END) STORED,
  ADD FOREIGN KEY (workspace_id,archive_parent) REFERENCES archive(workspace_id,resource_id),
  ADD FOREIGN KEY (workspace_id,memory_parent) REFERENCES memory(workspace_id,resource_id);
CREATE TABLE perspective (
  workspace_id uuid NOT NULL, resource_id uuid PRIMARY KEY, memory_id uuid NOT NULL,
  kind text GENERATED ALWAYS AS ('perspective'::text) STORED,
  author_account_id uuid NOT NULL REFERENCES account,
  language text NOT NULL CHECK (language IN ('de','en')),
  claim_type text NOT NULL DEFAULT 'recollection' CHECK (claim_type='recollection'),
  body_box bytea NOT NULL CHECK (octet_length(body_box) BETWEEN 414 AND 8413),
  UNIQUE(workspace_id,memory_id,resource_id),
  FOREIGN KEY(workspace_id,resource_id,kind) REFERENCES resource(workspace_id,id,kind),
  FOREIGN KEY(workspace_id,resource_id,memory_id) REFERENCES resource(workspace_id,id,parent_id),
  FOREIGN KEY(workspace_id,memory_id) REFERENCES memory(workspace_id,resource_id)
);
ALTER TABLE memory ADD FOREIGN KEY(workspace_id,resource_id,initial_perspective_id)
  REFERENCES perspective(workspace_id,memory_id,resource_id) DEFERRABLE INITIALLY DEFERRED;
CREATE INDEX memory_timeline ON memory(workspace_id,archive_id,(coalesce(occurred_start,DATE '9999-12-31')),resource_id);

-- Called in addition to the existing owner, membership and workspace policies.
-- Use the schema role's scoped resource read policy to avoid recursive RLS.
CREATE FUNCTION memory_parent_visible(child_kind text,parent uuid) RETURNS boolean LANGUAGE sql STABLE
SECURITY DEFINER SET search_path=pg_catalog,legasee,pg_temp AS $$
  SELECT is_member(tenant()) AND EXISTS (SELECT FROM workspace w WHERE w.id=tenant() AND w.state<>'closed')
    AND EXISTS (SELECT FROM account a WHERE a.id=actor() AND a.active
      AND a.issuer=current_setting('legasee.issuer',true) AND a.subject=current_setting('legasee.subject',true))
    AND EXISTS (SELECT FROM resource p WHERE p.id=parent AND p.workspace_id=tenant()
    AND p.controller_account_id=actor() AND p.state='active' AND
    ((child_kind='memory' AND p.kind='archive') OR
     (child_kind='perspective' AND p.kind='memory' AND EXISTS (SELECT FROM resource root
       WHERE root.id=p.parent_id AND root.kind='archive' AND root.workspace_id=tenant()
         AND root.controller_account_id=actor() AND root.state='active'))))
$$;
REVOKE ALL ON FUNCTION memory_parent_visible(text,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION memory_parent_visible(text,uuid) TO legasee_api;
CREATE POLICY memory_ancestors ON resource AS RESTRICTIVE TO legasee_api
  USING (kind NOT IN ('memory','perspective') OR memory_parent_visible(kind,parent_id));
ALTER TABLE memory ENABLE ROW LEVEL SECURITY;
ALTER TABLE memory FORCE ROW LEVEL SECURITY;
CREATE POLICY private_memory ON memory TO legasee_api
  USING (workspace_id=tenant() AND EXISTS (SELECT FROM resource r WHERE r.id=resource_id AND r.parent_id=archive_id));
ALTER TABLE perspective ENABLE ROW LEVEL SECURITY;
ALTER TABLE perspective FORCE ROW LEVEL SECURITY;
CREATE POLICY private_perspective ON perspective TO legasee_api
  USING (workspace_id=tenant() AND author_account_id=actor() AND EXISTS
         (SELECT FROM resource r WHERE r.id=resource_id AND r.parent_id=memory_id));
GRANT SELECT, INSERT ON memory TO legasee_api;
GRANT INSERT ON perspective TO legasee_api;
GRANT SELECT (workspace_id,resource_id,memory_id,author_account_id,language,claim_type) ON perspective TO legasee_api;
COMMIT;
