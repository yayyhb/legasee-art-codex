import { setTimeout as delay } from 'node:timers/promises';
import { compactDecrypt, exportJWK, generateKeyPair, type JWK } from 'jose';
import type { PoolClient } from 'pg';
import { identity } from './identity.js';
import { hidden, Problem, uuid } from './protocol.js';
import { transaction } from './store.js';

async function brokerReply<T>(header:string|undefined, workspace:string, ids:string[], kind:'memory_read'|'text_export',
  issue:(db:PoolClient,key:JWK)=>Promise<string|null>,decode:(bytes:Uint8Array)=>T) {
  const principal=await identity(header);
  if (![workspace,...ids].every(uuid)) return hidden();
  const {publicKey,privateKey}=await generateKeyPair('ECDH-ES',{crv:'P-256'});
  const publicJwk=await exportJWK(publicKey);
  const ticket=await transaction(principal,workspace,async db=>{
    const id=await issue(db,publicJwk) ?? hidden();
    if (process.env.LEGASEE_MEMORY_READ!=='1') throw new Problem('PROVIDER_UNAVAILABLE');
    return id;
  }).catch((error:unknown)=>{
    if ((error as {code?:string})?.code==='53300') throw new Problem('PROVIDER_UNAVAILABLE');
    if (kind==='text_export' && (error as {code?:string})?.code==='54000') throw new Problem('EXPORT_LIMIT');
    throw error;
  });
  const deadline=performance.now()+(kind==='text_export'?35000:7000);
  while (performance.now()<deadline) {
    const pending=await transaction(principal,workspace,async db=>
      (await db.query('SELECT '+kind+'_pending($1) AS pending',[ticket])).rows[0].pending);
    if (!pending) break;
    await delay(120);
  }
  // Repeat issuer introspection as well as the database checks after the handoff.
  const result=await transaction(await identity(header),workspace,async db=>{
    const row=(await db.query('SELECT * FROM collect_'+kind+'($1)',[ticket])).rows[0];
    if (!row) return hidden();
    if (row.state!=='ready') return null;
    try {
      const {protectedHeader,plaintext}=await compactDecrypt(row.reply,privateKey,{
        keyManagementAlgorithms:['ECDH-ES'],contentEncryptionAlgorithms:['A256GCM']
      });
      try {
        if (protectedHeader.kid!==ticket) throw new Error();
        return decode(plaintext);
      } finally {plaintext.fill(0);}
    } catch {return null;}
  });
  if (result===null) throw new Problem('PROVIDER_UNAVAILABLE');
  return result;
}

export function readRecollection(header:string|undefined,workspace:string,archive:string,memory:string,perspective:string) {
  return brokerReply(header,workspace,[archive,memory,perspective],'memory_read',async(db,key)=>
    (await db.query('SELECT request_memory_read($1,$2,$3,$4) AS id',[archive,memory,perspective,key])).rows[0].id,
    bytes=>({body:new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes)}));
}

export function exportTexts(header:string|undefined,workspace:string,archive:string,language:string) {
  return brokerReply(header,workspace,[archive],'text_export',async(db,key)=>
    (await db.query('SELECT request_text_export($1,$2,$3) AS id',[archive,key,language])).rows[0].id,
    bytes=>Buffer.from(bytes));
}
