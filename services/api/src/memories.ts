import { randomUUID } from 'node:crypto';
import type { PoolClient } from 'pg';
import { cursor, hidden, invalid, label, obj, Problem, readCursor, uuid } from './protocol.js';
import { seal } from './envelope.js';
import { emit, once } from './store.js';

function memoryInput(raw:unknown) {
  const input=obj(raw,['title','datePrecision','occurredStart','occurredEnd','perspective']);
  const title=label(input.title), precision=input.datePrecision;
  const start=input.occurredStart ?? null, end=input.occurredEnd ?? null;
  if(precision==='year') {
    if(typeof start!=='string' || !/^\d{4}-01-01$/.test(start) || start.startsWith('0000') ||
       end!==start.slice(0,4)+'-12-31') return invalid();
  } else if(precision!=='unknown' || start!==null || end!==null) return invalid();
  const {body,language,questionPromptId}=obj(input.perspective,['body','language','questionPromptId']);
  if(questionPromptId!==undefined && (typeof questionPromptId!=='string' || !/^[a-z][a-z0-9-]{0,63}$/.test(questionPromptId))) return invalid();
  if(typeof body!=='string' || !body.trim() || [...body].length>2000 ||
     /[\u0000-\u0008\u000b\u000c\u000e-\u001f\ud800-\udfff]/u.test(body) || (language!=='de' && language!=='en')) return invalid();
  return {title,precision,start,end,body,language,questionPromptId};
}

async function archiveScope(db:PoolClient,id:string) {
  if(!uuid(id) || !(await db.query('SELECT lock_intake_scope($1,NULL) AS ok',[id])).rows[0].ok) return hidden();
}

const summaries=`SELECT m.resource_id AS id,m.archive_id AS "archiveId",m.workspace_id AS "workspaceId",
  m.title,m.date_precision AS "datePrecision",m.occurred_start::text AS "occurredStart",m.occurred_end::text AS "occurredEnd",
  CASE WHEN p.resource_id IS NOT NULL THEN jsonb_strip_nulls(jsonb_build_object('id',p.resource_id,'language',p.language,
    'authorAccountId',p.author_account_id,'claimType',p.claim_type,'questionPrompt',
    CASE WHEN q.id IS NOT NULL THEN jsonb_build_object('id',q.id,'de',q.de,'en',q.en) END)) END AS perspective
  FROM memory m LEFT JOIN perspective p ON p.workspace_id=m.workspace_id AND p.memory_id=m.resource_id
    AND p.resource_id=m.initial_perspective_id LEFT JOIN question_prompt q ON q.id=p.question_prompt_id
    WHERE m.workspace_id=$1 AND m.archive_id=$2`;

export async function createMemory(db:PoolClient,actor:string,w:string,archiveId:string,key:string|undefined,raw:unknown) {
  await archiveScope(db,archiveId);
  if((await db.query('SELECT state FROM workspace WHERE id=$1',[w])).rows[0]?.state!=='active') throw new Problem('FORBIDDEN');
  const input=memoryInput(raw);
  const id=await once(db,actor,w+'/archives/'+archiveId+'/memories',key,input,async id=>{
    if(input.questionPromptId!==undefined && !(await db.query(
      'SELECT 1 FROM question_prompt WHERE id=$1 AND enabled',[input.questionPromptId])).rowCount) return invalid();
    const perspectiveId=randomUUID();
    const resource='INSERT INTO resource(id,workspace_id,controller_account_id,kind,parent_id) VALUES($1,$2,$3,$4,$5)';
    await db.query(resource,[id,w,actor,'memory',archiveId]);
    await db.query(`INSERT INTO memory(workspace_id,resource_id,archive_id,title,date_precision,occurred_start,occurred_end,initial_perspective_id)
      VALUES($1,$2,$3,$4,$5,$6,$7,$8)`,[w,id,archiveId,input.title,input.precision,input.start,input.end,perspectiveId]);
    await db.query(resource,[perspectiveId,w,actor,'perspective',id]);
    const box=seal(Buffer.from(input.body,'utf8'),[w,archiveId,id,perspectiveId,'body-v1'].join('/'));
    await db.query(`INSERT INTO perspective(workspace_id,resource_id,memory_id,author_account_id,language,body_box,question_prompt_id)
      VALUES($1,$2,$3,$4,$5,$6,$7)`,[w,perspectiveId,id,actor,input.language,box,input.questionPromptId]);
    await emit(db,w,actor,id,'memory.created');
  },async id=>{
    const visible=await db.query(`SELECT 1 FROM memory m JOIN perspective p ON p.resource_id=m.initial_perspective_id
      WHERE m.workspace_id=$1 AND m.archive_id=$2 AND m.resource_id=$3`,[w,archiveId,id]);
    if(!visible.rowCount) hidden();
  });
  return (await db.query(summaries+' AND m.resource_id=$3',[w,archiveId,id])).rows[0] ?? hidden();
}

export async function timeline(db:PoolClient,actor:string,w:string,archiveId:string,query:Record<string,unknown>) {
  await archiveScope(db,archiveId);
  if(Object.keys(query).some(k=>k!=='limit' && k!=='cursor')) return invalid();
  const limit=query.limit===undefined?25:Number(query.limit);
  if(query.limit!==undefined && typeof query.limit!=='string') return invalid();
  return memoryPage(db,actor,w,archiveId,limit,query.cursor);
}

type Years = 'unknown' | {from?:number; to?:number};

function yearBound(value:unknown) {
  if(value===undefined) return undefined;
  if(typeof value!=='number' || !Number.isInteger(value) || value<1 || value>9999) return invalid();
  return value;
}

function yearFilter(value:unknown):Years|undefined {
  if(value===undefined || value==='unknown') return value;
  const range=obj(value,['from','to']);
  const from=yearBound(range.from), to=yearBound(range.to);
  if(from===undefined && to===undefined || from!==undefined && to!==undefined && from>to) return invalid();
  return {from,to};
}

type MemoryFilters = {term?:string; years?:Years; language?:'de'|'en'; hasQuestion?:boolean};

export async function searchMemories(db:PoolClient,actor:string,w:string,archiveId:string,body:unknown) {
  await archiveScope(db,archiveId);
  const {q,years,language,hasQuestion,limit=25,cursor:token}=obj(body,['q','years','language','hasQuestion','limit','cursor']);
  if(language!==undefined && language!=='de' && language!=='en') return invalid();
  if(hasQuestion!==undefined && typeof hasQuestion!=='boolean') return invalid();
  const selectedYears=yearFilter(years);
  let term:string|undefined;
  if(q!==undefined) {
    if(typeof q!=='string' || [...q].length>200 || /[\u0000-\u001f\ud800-\udfff]/u.test(q)) return invalid();
    term=q.trim().normalize('NFC');
    if(!term) return invalid();
  }
  if(!term && !selectedYears && !language && hasQuestion===undefined) return invalid();
  return memoryPage(db,actor,w,archiveId,limit,token,{term,years:selectedYears,language,hasQuestion});
}

async function memoryPage(db:PoolClient,actor:string,w:string,archiveId:string,limit:unknown,token:unknown,
                          {term,years,language,hasQuestion}:MemoryFilters={}) {
  if(typeof limit!=='number' || !Number.isInteger(limit) || limit<1 || limit>100) return invalid();
  const filterPerspective=language!==undefined || hasQuestion!==undefined;
  // Keep the existing timeline, title and year cursor scopes for older clients.
  let route=term===undefined?'/timeline':'/search/'+term;
  if(filterPerspective) route='/perspective-search/'+JSON.stringify([term,years,language,hasQuestion]);
  else if(years!==undefined) route='/year-search/'+JSON.stringify([term??null,years]);
  const scope=w+'/archives/'+archiveId+route;
  const last=readCursor(actor,scope,token,'date');
  const sort="coalesce(m.occurred_start,DATE '9999-12-31'),m.resource_id";
  const params:unknown[]=[w,archiveId,limit+1];
  let where='';
  if(last) {
    where+=' AND ('+sort+')>($4::date,$5::uuid)';
    params.push(last.stamp,last.id);
  }
  if(term!==undefined) {
    const position=params.push(term);
    where+=' AND strpos(casefold(normalize(m.title) COLLATE pg_catalog.pg_unicode_fast),'+
      'casefold($'+position+'::text COLLATE pg_catalog.pg_unicode_fast))>0';
  }
  if(years==='unknown') {
    where+=" AND m.date_precision='unknown'";
  } else if(years) {
    if(years.from!==undefined) where+=' AND m.occurred_end >= make_date($'+params.push(years.from)+',1,1)';
    if(years.to!==undefined) where+=' AND m.occurred_start <= make_date($'+params.push(years.to)+',12,31)';
  }
  // The left join also yields nulls for a hidden perspective. It must never
  // count as a visible recollection without a question.
  if(filterPerspective) where+=' AND p.resource_id IS NOT NULL';
  if(language!==undefined) where+=' AND p.language=$'+params.push(language);
  if(hasQuestion!==undefined) where+=hasQuestion?' AND p.question_prompt_id IS NOT NULL':' AND p.question_prompt_id IS NULL';
  const rows=(await db.query(summaries+where+' ORDER BY '+sort+' LIMIT $3',params)).rows;
  const items=rows.slice(0,limit), tail=items.at(-1);
  return {items,nextCursor:rows.length>limit?cursor(actor,scope,tail.occurredStart ?? '9999-12-31',tail.id):null};
}
