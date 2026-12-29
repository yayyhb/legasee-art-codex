import { randomUUID } from 'node:crypto';
import pg from 'pg';
import type { PoolClient } from 'pg';
import { archiveInput, config, cursor, hash, hidden, invalid, label, Problem, readCursor, uuid } from './protocol.js';
import type { identity } from './identity.js';

const pool = new pg.Pool({host:'127.0.0.1', port:Number(config('LEGASEE_DB_PORT')),
  database:'postgres', user:'legasee_api', password:config('LEGASEE_DB_PASSWORD'),
  options:'-c search_path=legasee,pg_catalog -c statement_timeout=5000', max:4, connectionTimeoutMillis:4000});
pool.on('error', () => { /* Broken idle connections are discarded by pg. */ });
type Identity = Awaited<ReturnType<typeof identity>>;
export async function listQuestionPrompts() {
  return {items:(await pool.query('SELECT id,de,en FROM question_prompt WHERE enabled ORDER BY id')).rows};
}
export async function transaction<T>(user:Identity, tenant:string|null, action:(db:PoolClient, actor:string)=>Promise<T>) {
  if (tenant !== null && !uuid(tenant)) return hidden();
  const db = await pool.connect();
  let broken = false;
  try {
    await db.query('BEGIN');
    await db.query("SELECT set_config('legasee.issuer',$1,true),set_config('legasee.subject',$2,true)",[user.issuer,user.sub]);
    const account = (await db.query('SELECT id FROM account WHERE issuer=$1 AND subject=$2 AND active',[user.issuer,user.sub])).rows[0];
    if (!account) throw new Problem('UNAUTHENTICATED');
    await db.query("SELECT set_config('legasee.actor',$1,true),set_config('legasee.tenant',$2,true)",[account.id,tenant ?? '']);
    const result = await action(db, account.id);
    await db.query('COMMIT');
    return result;
  } catch (err) {
    try { await db.query('ROLLBACK'); } catch { broken=true; }
    throw err;
  } finally { db.release(broken); }
}
const workspaceFields = 'id, name, version, created_at AS "createdAt", created_at AS "updatedAt"';
export async function workspace(db:PoolClient,id:string) {
  return (await db.query('SELECT '+workspaceFields+' FROM workspace WHERE id=$1 AND is_member(id)',[id])).rows[0] ?? hidden();
}
export async function me(db:PoolClient,actor:string) {
  return {id:actor, workspaces:(await db.query('SELECT '+workspaceFields+' FROM workspace WHERE is_member(id) ORDER BY created_at,id')).rows};
}
export async function once(db:PoolClient, actor:string, route:string, key:string|undefined, input:unknown,
  create:(id:string)=>Promise<void>, authorizeReplay?:(id:string)=>Promise<void>) {
  if (!key || !/^[A-Za-z0-9_~-]{22,128}$/.test(key)) return invalid();
  const digest=hash(key), body=hash(JSON.stringify(input));
  await db.query('SELECT pg_advisory_xact_lock(hashtextextended($1,0))',[actor+route+digest]);
  const args=[actor,route,digest];
  await db.query('DELETE FROM request_key WHERE account_id=$1 AND route=$2 AND key_hash=$3 AND expires_at<=now()',args);
  const prior=(await db.query('SELECT body_hash,result_id FROM request_key WHERE account_id=$1 AND route=$2 AND key_hash=$3',args)).rows[0];
  if (prior) {
    if (authorizeReplay) await authorizeReplay(prior.result_id);
    if (prior.body_hash !== body) throw new Problem('IDEMPOTENCY_CONFLICT');
    return prior.result_id as string;
  }
  const id=randomUUID();
  await create(id);
  await db.query("INSERT INTO request_key VALUES($1,$2,$3,$4,$5,now()+interval '24 hours')",[...args,body,id]);
  return id;
}
export async function emit(db:PoolClient,w:string,actor:string,id:string,type:string) {
  await db.query('INSERT INTO outbox_event(workspace_id,actor_id,aggregate_id,event_type) VALUES($1,$2,$3,$4)',[w,actor,id,type]);
}
export async function newWorkspace(db:PoolClient,actor:string,key:string|undefined,name:unknown) {
  const clean=label(name);
  const id=await once(db,actor,'workspaces',key,clean,async id=>{
    await db.query("SELECT set_config('legasee.tenant',$1,true)",[id]);
    await db.query('INSERT INTO workspace(id,name,billing_account_id) VALUES($1,$2,$3)',[id,clean,actor]);
    await emit(db,id,actor,id,'workspace.created');
  });
  return workspace(db,id);
}
const visibleArchive = `SELECT r.id, r.workspace_id AS "workspaceId", r.version,
  r.created_at AS "createdAt",r.created_at AS "updatedAt", a.title,
  CASE WHEN p.resource_id IS NOT NULL THEN jsonb_build_object('id',p.resource_id,'displayName',p.display_name,
    'lifeStatus',p.life_status,'birthStart',p.birth_start,'birthEnd',p.birth_end) END AS person
  FROM resource r JOIN archive a ON a.resource_id=r.id AND a.workspace_id=r.workspace_id
  LEFT JOIN person p ON p.resource_id=a.primary_person_id AND p.archive_id=a.resource_id AND p.workspace_id=a.workspace_id
  WHERE r.workspace_id=$1 AND r.controller_account_id=actor() AND r.state='active' AND is_member($1)`;
export async function archive(db:PoolClient,w:string,id:string) {
  if (!uuid(id)) return hidden();
  return (await db.query(visibleArchive+' AND r.id=$2',[w,id])).rows[0] ?? hidden();
}
export async function createArchive(db:PoolClient,actor:string,w:string,key:string|undefined,raw:unknown) {
  await workspace(db,w);
  const state=(await db.query('SELECT state FROM workspace WHERE id=$1',[w])).rows[0]?.state;
  if (state !== 'active') throw new Problem('FORBIDDEN');
  const input=archiveInput(raw);
  const id=await once(db,actor,w+'/archives',key,input,async id=>{
    const insert='INSERT INTO resource(id,workspace_id,controller_account_id,kind,parent_id) VALUES($1,$2,$3,$4,$5)';
    await db.query(insert,[id,w,actor,'archive',null]);
    const personId=input.person ? randomUUID() : null;
    await db.query('INSERT INTO archive(workspace_id,resource_id,title,primary_person_id) VALUES($1,$2,$3,$4)',[w,id,input.title,personId]);
    if (input.person && personId) {
      const p=input.person;
      await db.query(insert,[personId,w,actor,'person',id]);
      await db.query('INSERT INTO person(workspace_id,resource_id,archive_id,display_name,life_status,birth_start,birth_end) VALUES($1,$2,$3,$4,$5,$6,$7)',
        [w,personId,id,p.displayName,p.lifeStatus,p.birthStart,p.birthEnd]);
    }
    await emit(db,w,actor,id,'archive.created');
  });
  return archive(db,w,id);
}
export async function listArchives(db:PoolClient,actor:string,w:string,query:Record<string,unknown>) {
  await workspace(db,w);
  if (Object.keys(query).some(k=>!['limit','cursor'].includes(k))) return invalid();
  const limit=query.limit===undefined?25:Number(query.limit);
  if (query.limit!==undefined && typeof query.limit!=='string' || !Number.isInteger(limit) || limit<1 || limit>100) return invalid();
  const last=readCursor(actor,w,query.cursor);
  const args:unknown[]=[w,limit+1];
  let after='';
  if(last){after=' AND (r.created_at,r.id)>($3::timestamptz,$4::uuid)'; args.push(last.stamp,last.id);}
  const rows=(await db.query(visibleArchive+after+' ORDER BY r.created_at,r.id LIMIT $2',args)).rows;
  const items=rows.slice(0,limit), tail=items.at(-1);
  return {items,nextCursor:rows.length>limit?cursor(actor,w,tail.createdAt.toISOString(),tail.id):null};
}
