import { createCipheriv, createHash, createPublicKey, publicEncrypt, randomBytes, randomUUID } from 'node:crypto';
import { PutObjectCommand, S3Client } from '@aws-sdk/client-s3';
import type { PoolClient } from 'pg';
import { config, hidden, invalid, obj, Problem, uuid } from './protocol.js';
import { archive, emit, once } from './store.js';

export const MAX_BYTES = 1048576;
const bucket = 'quarantine';
const wrappingKey = createPublicKey(config('LEGASEE_INTAKE_PUBLIC_KEY'));
if (wrappingKey.asymmetricKeyType!=='rsa' || wrappingKey.asymmetricKeyDetails?.modulusLength!==3072)
  throw new Error('Unsupported intake key');
const storage = new S3Client({
  endpoint:'http://127.0.0.1:'+Number(config('LEGASEE_S3_PORT')), region:'us-east-1', forcePathStyle:true,
  credentials:{accessKeyId:config('LEGASEE_S3_WRITER_ID'),secretAccessKey:config('LEGASEE_S3_WRITER_SECRET')},
  maxAttempts:1
});

// Version 1 uses a 3072-bit RSA-OAEP/SHA-256 envelope and AES-256-GCM.
// The write path holds only the public wrapping key. Bind bytes to their destination and purpose.
function seal(bytes:Buffer, context:string) {
  const key=randomBytes(32), iv=randomBytes(12);
  try {
    const cipher=createCipheriv('aes-256-gcm',key,iv);
    cipher.setAAD(Buffer.from(context));
    const ciphertext=Buffer.concat([cipher.update(bytes),cipher.final()]);
    const wrapped=publicEncrypt({key:wrappingKey,oaepHash:'sha256'},key);
    return Buffer.concat([Buffer.from([1]),wrapped,iv,cipher.getAuthTag(),ciphertext]);
  } finally { key.fill(0); }
}
type Phase = 'reserved'|'received'|'finalizing'|'quarantined'|'cancelled'|'expired';
interface Upload {
  id:string; workspace_id:string; archive_id:string; media_id:string; byte_size:number;
  sha256:string; phase:Phase; expires_at:Date; timed_out:boolean; validation:'pcm_match'|'unsupported'|null;
}
async function lookup(db:PoolClient,w:string,id:string,lock=false) {
  if (!uuid(id)) return hidden();
  const result=await db.query<Upload>(`SELECT id,workspace_id,archive_id,media_id,byte_size,sha256,phase,expires_at,
    upload_validation(media_id) AS validation,
    (phase IN ('reserved','received') AND expires_at<=clock_timestamp()) AS timed_out
    FROM upload_session WHERE workspace_id=$1 AND id=$2`+(lock?' FOR UPDATE':''),[w,id]);
  const row=result.rows[0] ?? hidden();
  if (lock) await guard(db,row.archive_id,row.media_id);
  return row;
}
async function guard(db:PoolClient,archiveId:string,mediaId:string|null) {
  const result=await db.query('SELECT lock_intake_scope($1,$2) AS allowed',[archiveId,mediaId]);
  if(!result.rows[0].allowed) return hidden();
}
function dto(row:Upload) {
  return {id:row.id,workspaceId:row.workspace_id,archiveId:row.archive_id,mediaId:row.media_id,
    byteSize:row.byte_size,state:row.timed_out?'expired':row.phase,expiresAt:row.expires_at,validation:row.validation};
}
async function writable(db:PoolClient,w:string) {
  if ((await db.query('SELECT state FROM workspace WHERE id=$1',[w])).rows[0]?.state!=='active') throw new Problem('FORBIDDEN');
}
function transition():never {throw new Problem('INVALID_TRANSITION');}
export async function uploadStatus(db:PoolClient,w:string,id:string) {return dto(await lookup(db,w,id));}

export async function reserve(db:PoolClient,actor:string,w:string,archiveId:string,key:string|undefined,raw:unknown) {
  await archive(db,w,archiveId);
  await guard(db,archiveId,null);
  await writable(db,w);
  const input=obj(raw,['filename','byteSize','mime','sha256']);
  const filename=input.filename;
  if (typeof filename!=='string' || !filename.trim() || [...filename].length>200 ||
      /[\u0000-\u001f\\/]/u.test(filename)) return invalid();
  if (typeof input.mime!=='string' || !/^[a-z0-9.+-]{1,60}\/[a-z0-9.+-]{1,60}$/.test(input.mime)) return invalid();
  const byteSize=input.byteSize, sha256=input.sha256;
  if (typeof byteSize!=='number' || !Number.isSafeInteger(byteSize) || byteSize<1 ||
      typeof sha256!=='string' || !/^[0-9a-f]{64}$/.test(sha256)) return invalid();
  if (byteSize>MAX_BYTES) throw new Problem('UPLOAD_TOO_LARGE');
  const metadata={filename,mime:input.mime};
  const id=await once(db,actor,w+'/'+archiveId+'/uploads',key,{...metadata,byteSize,sha256},async id=>{
    const media=randomUUID();
    await db.query("INSERT INTO resource(id,workspace_id,controller_account_id,kind,parent_id) VALUES($1,$2,$3,'media',$4)",[media,w,actor,archiveId]);
    try {
      await db.query(`INSERT INTO upload_session(id,workspace_id,archive_id,media_id,owner_id,byte_size,sha256,metadata_box)
        VALUES($1,$2,$3,$4,$5,$6,$7,$8)`,[id,w,archiveId,media,actor,byteSize,sha256,seal(Buffer.from(JSON.stringify(metadata)),w+'/'+id+'/metadata')]);
    } catch (e) {
      if ((e as {code?:string}).code==='P4001') throw new Problem('QUOTA_EXCEEDED');
      throw e;
    }
    await emit(db,w,actor,id,'upload.reserved');
  });
  return uploadStatus(db,w,id);
}
export async function receive(db:PoolClient,actor:string,w:string,id:string,bytes:Buffer) {
  const row=await lookup(db,w,id,true);
  await writable(db,w);
  if (row.timed_out || !['reserved','received'].includes(row.phase)) return transition();
  if (bytes.length!==row.byte_size || createHash('sha256').update(bytes).digest('hex')!==row.sha256)
    throw new Problem('CHECKSUM_MISMATCH');
  if (row.phase==='reserved') {
    const box=seal(bytes,w+'/'+id+'/source');
    const updated=await db.query("UPDATE upload_session SET phase='received',part_box=$2 WHERE id=$1 AND expires_at>clock_timestamp()",[id,box]);
    if (!updated.rowCount) return transition();
    await emit(db,w,actor,id,'upload.received');
  }
  return uploadStatus(db,w,id);
}
export async function cancel(db:PoolClient,actor:string,w:string,id:string) {
  const row=await lookup(db,w,id,true);
  if (row.phase==='cancelled') return;
  await writable(db,w);
  if (row.timed_out || !['reserved','received'].includes(row.phase)) return transition();
  await db.query("UPDATE upload_session SET phase='cancelled',part_box=NULL WHERE id=$1",[id]);
  await emit(db,w,actor,id,'upload.cancelled');
}
export async function beginComplete(db:PoolClient,actor:string,w:string,id:string,raw:unknown) {
  const row=await lookup(db,w,id,true);
  await writable(db,w);
  const {sha256,partManifest}=obj(raw,['sha256','partManifest']);
  if (sha256!==row.sha256 || !Array.isArray(partManifest) || partManifest.length!==1 || partManifest[0]!==1) return invalid();
  if (row.timed_out || !['received','finalizing','quarantined'].includes(row.phase)) return transition();
  if (row.phase==='received') {
    const updated=await db.query("UPDATE upload_session SET phase='finalizing' WHERE id=$1 AND expires_at>clock_timestamp()",[id]);
    if (!updated.rowCount) return transition();
    await emit(db,w,actor,id,'upload.finalizing');
  }
}
export async function persist(db:PoolClient,actor:string,w:string,id:string) {
  const row=await lookup(db,w,id,true);
  await writable(db,w);
  if (row.phase==='quarantined') return dto(row);
  if (row.phase!=='finalizing') return transition();
  const box:Buffer=(await db.query('SELECT part_box FROM upload_session WHERE id=$1',[id])).rows[0].part_box;
  try {
    await storage.send(new PutObjectCommand({Bucket:bucket,Key:w+'/'+id,Body:box,ContentType:'application/octet-stream',
      ChecksumSHA256:createHash('sha256').update(box).digest('base64')}),{abortSignal:AbortSignal.timeout(4000)});
  } catch {throw new Problem('PROVIDER_UNAVAILABLE');}
  // A lost ACK or SQL rollback leaves the durable finalizing row and identical sealed bytes for replay.
  await db.query("UPDATE upload_session SET phase='quarantined',part_box=NULL WHERE id=$1",[id]);
  await emit(db,w,actor,row.media_id,'media.quarantined');
  return uploadStatus(db,w,id);
}
