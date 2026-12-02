-- Fresh local database. The bootstrap creates separate schema-owner and API roles.
BEGIN;
CREATE SCHEMA legasee AUTHORIZATION legasee_schema;
SET LOCAL ROLE legasee_schema;
SET LOCAL search_path = legasee, pg_catalog;

CREATE FUNCTION actor() RETURNS uuid LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('legasee.actor', true), '')::uuid $$;
CREATE FUNCTION tenant() RETURNS uuid LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('legasee.tenant', true), '')::uuid $$;
CREATE TABLE account (
  id uuid PRIMARY KEY, issuer text NOT NULL, subject text NOT NULL,
  active boolean NOT NULL DEFAULT true, UNIQUE (issuer, subject)
);
CREATE TABLE workspace (
  id uuid PRIMARY KEY, name text NOT NULL CHECK (length(name) BETWEEN 1 AND 200),
  billing_account_id uuid NOT NULL REFERENCES account, state text NOT NULL DEFAULT 'active'
    CHECK (state IN ('active','read_only','closed')),
  version integer NOT NULL DEFAULT 1, created_at timestamptz(3) NOT NULL DEFAULT now()
);
CREATE TABLE workspace_member (
  workspace_id uuid REFERENCES workspace, account_id uuid REFERENCES account,
  role text NOT NULL CHECK (role IN ('owner','member')),
  state text NOT NULL DEFAULT 'active' CHECK (state IN ('active','suspended','left')),
  PRIMARY KEY (workspace_id,account_id)
);
CREATE TABLE resource (
  id uuid PRIMARY KEY, workspace_id uuid NOT NULL REFERENCES workspace,
  controller_account_id uuid NOT NULL REFERENCES account,
  kind text NOT NULL CHECK (kind IN ('archive','person')), parent_id uuid,
  policy_mode text NOT NULL DEFAULT 'restricted' CHECK (policy_mode='restricted'),
  state text NOT NULL DEFAULT 'active' CHECK (state IN ('active','blocked','deleted')),
  version integer NOT NULL DEFAULT 1, created_at timestamptz(3) NOT NULL DEFAULT now(),
  CHECK ((kind='archive') = (parent_id IS NULL)), CHECK (parent_id <> id),
  UNIQUE (workspace_id,id), UNIQUE (workspace_id,id,kind), UNIQUE (workspace_id,id,parent_id),
  FOREIGN KEY (workspace_id,parent_id) REFERENCES resource(workspace_id,id)
);
CREATE TABLE archive (
  workspace_id uuid NOT NULL, resource_id uuid PRIMARY KEY,
  kind text GENERATED ALWAYS AS ('archive'::text) STORED,
  title text NOT NULL CHECK (length(title) BETWEEN 1 AND 200), primary_person_id uuid,
  UNIQUE(workspace_id,resource_id),
  FOREIGN KEY (workspace_id,resource_id,kind) REFERENCES resource(workspace_id,id,kind)
);
CREATE TABLE person (
  workspace_id uuid NOT NULL, resource_id uuid PRIMARY KEY,
  kind text GENERATED ALWAYS AS ('person'::text) STORED,
  archive_id uuid NOT NULL,
  display_name text NOT NULL CHECK (length(display_name) BETWEEN 1 AND 200),
  life_status text NOT NULL CHECK (life_status IN ('unknown','living')),
  birth_start date, birth_end date, CHECK (birth_start <= birth_end),
  UNIQUE (workspace_id,archive_id,resource_id),
  FOREIGN KEY (workspace_id,resource_id,archive_id) REFERENCES resource(workspace_id,id,parent_id),
  FOREIGN KEY (workspace_id,archive_id) REFERENCES archive(workspace_id,resource_id),
  FOREIGN KEY (workspace_id,resource_id,kind) REFERENCES resource(workspace_id,id,kind)
);
ALTER TABLE resource ADD FOREIGN KEY (workspace_id,parent_id) REFERENCES archive(workspace_id,resource_id);
ALTER TABLE archive ADD FOREIGN KEY (workspace_id,resource_id,primary_person_id)
  REFERENCES person(workspace_id,archive_id,resource_id) DEFERRABLE INITIALLY DEFERRED;
CREATE TABLE request_key (
  account_id uuid REFERENCES account, route text NOT NULL, key_hash text NOT NULL,
  body_hash text NOT NULL, result_id uuid NOT NULL, expires_at timestamptz NOT NULL,
  PRIMARY KEY (account_id,route,key_hash)
);
CREATE TABLE outbox_event (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspace,
  actor_id uuid NOT NULL REFERENCES account, aggregate_id uuid NOT NULL, event_type text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE FUNCTION is_member(w uuid) RETURNS boolean LANGUAGE sql STABLE AS
$$ SELECT EXISTS (SELECT FROM legasee.workspace_member
                  WHERE workspace_id=w AND account_id=legasee.actor() AND state='active') $$;
CREATE FUNCTION add_founder() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, legasee AS $$
BEGIN
  INSERT INTO workspace_member VALUES (NEW.id, NEW.billing_account_id, 'owner', 'active');
  RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION add_founder() FROM PUBLIC;
CREATE TRIGGER bootstrap_member AFTER INSERT ON workspace
FOR EACH ROW EXECUTE FUNCTION add_founder();

ALTER TABLE account ENABLE ROW LEVEL SECURITY;
ALTER TABLE account FORCE ROW LEVEL SECURITY;
CREATE POLICY own_identity ON account FOR SELECT TO legasee_api
USING (active AND issuer=current_setting('legasee.issuer',true)
              AND subject=current_setting('legasee.subject',true));
ALTER TABLE workspace_member ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspace_member FORCE ROW LEVEL SECURITY;
CREATE POLICY own_membership ON workspace_member FOR SELECT TO legasee_api
USING (account_id=actor() AND state='active');
CREATE POLICY founder_only ON workspace_member FOR INSERT TO legasee_schema
WITH CHECK (workspace_id=tenant() AND account_id=actor() AND role='owner');
ALTER TABLE workspace ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspace FORCE ROW LEVEL SECURITY;
CREATE POLICY visible_workspace ON workspace FOR SELECT TO legasee_api
USING (state<>'closed' AND is_member(id));
CREATE POLICY new_workspace ON workspace FOR INSERT TO legasee_api
WITH CHECK (id=tenant() AND billing_account_id=actor() AND state='active');
ALTER TABLE resource ENABLE ROW LEVEL SECURITY;
ALTER TABLE resource FORCE ROW LEVEL SECURITY;
CREATE POLICY own_resource ON resource TO legasee_api
USING (workspace_id=tenant() AND controller_account_id=actor() AND state='active'
       AND EXISTS (SELECT FROM workspace w WHERE w.id=workspace_id))
WITH CHECK (workspace_id=tenant() AND controller_account_id=actor() AND state='active'
            AND EXISTS (SELECT FROM workspace w WHERE w.id=workspace_id AND w.state='active'));
ALTER TABLE archive ENABLE ROW LEVEL SECURITY;
ALTER TABLE archive FORCE ROW LEVEL SECURITY;
CREATE POLICY archive_resource ON archive TO legasee_api
USING (workspace_id=tenant() AND EXISTS (SELECT FROM resource r WHERE r.id=resource_id AND r.kind='archive'));
ALTER TABLE person ENABLE ROW LEVEL SECURITY;
ALTER TABLE person FORCE ROW LEVEL SECURITY;
CREATE POLICY person_and_parent ON person TO legasee_api
USING (workspace_id=tenant() AND EXISTS (SELECT FROM archive a WHERE a.resource_id=archive_id)
       AND EXISTS (SELECT FROM resource r WHERE r.id=person.resource_id AND r.parent_id=archive_id));
ALTER TABLE request_key ENABLE ROW LEVEL SECURITY;
ALTER TABLE request_key FORCE ROW LEVEL SECURITY;
CREATE POLICY own_request ON request_key TO legasee_api USING (account_id=actor());
ALTER TABLE outbox_event ENABLE ROW LEVEL SECURITY;
ALTER TABLE outbox_event FORCE ROW LEVEL SECURITY;
CREATE POLICY emit ON outbox_event FOR INSERT TO legasee_api
WITH CHECK (actor_id=actor() AND workspace_id=tenant() AND is_member(workspace_id));
CREATE INDEX archive_page ON resource(workspace_id,controller_account_id,created_at,id) WHERE kind='archive';
GRANT USAGE ON SCHEMA legasee TO legasee_api;
GRANT SELECT ON account,workspace_member TO legasee_api;
GRANT SELECT, INSERT ON workspace,resource,archive,person TO legasee_api;
GRANT SELECT, INSERT, DELETE ON request_key TO legasee_api;
GRANT INSERT ON outbox_event TO legasee_api;
COMMIT;
