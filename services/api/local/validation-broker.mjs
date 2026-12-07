// Trusted, loopback-only broker. Configuration and fixture secrets arrive on stdin.
import { createDecipheriv, createHash, createPrivateKey, createPublicKey, generateKeyPairSync, privateDecrypt } from 'node:crypto';
import { mkdtempSync, readFileSync, rmdirSync, rmSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawn, spawnSync } from 'node:child_process';
import { setTimeout as delay } from 'node:timers/promises';
import { GetObjectCommand, S3Client } from '@aws-sdk/client-s3';
import pg from 'pg';
import { CompactEncrypt, importJWK } from 'jose';

function dpapi(operation, bytes) {
  const shell=path.join(process.env.SystemRoot,'System32/WindowsPowerShell/v1.0/powershell.exe');
  const script="$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.Security; "+
    "$b=[Convert]::FromBase64String([Console]::In.ReadToEnd()); "+
    "$r=[Security.Cryptography.ProtectedData]::"+operation+"($b,$null,'CurrentUser'); "+
    "[Console]::Write([Convert]::ToBase64String($r))";
  const r=spawnSync(shell,['-NoProfile','-NonInteractive','-Command',script],{
    input:bytes.toString('base64'),timeout:6000,windowsHide:true,maxBuffer:16384
  });
  if(r.status!==0) throw new Error('profile');
  return Buffer.from(r.stdout.toString('ascii'),'base64');
}
function publicPem(key) {return createPublicKey(key).export({format:'pem',type:'spki'});}

function initialize(file, fixturePem) {
  const key=fixturePem ? createPrivateKey(fixturePem) : generateKeyPairSync('rsa',{modulusLength:3072}).privateKey;
  const der=key.export({format:'der',type:'pkcs8'});
  try {writeFileSync(file,dpapi('Protect',der),{flag:'wx'});}
  finally {der.fill(0);}
  return publicPem(key);
}
function loadWrappingKey(cfg) {
  const der=dpapi('Unprotect',readFileSync(cfg.keyFile));
  let key;
  try {key=createPrivateKey({key:der,format:'der',type:'pkcs8'});}
  finally {der.fill(0);}
  if(publicPem(key)!==cfg.publicKey) throw new Error('key version');
  return key;
}
function openEnvelope(cfg, box, context, key=loadWrappingKey(cfg)) {
  if(box[0]!==1) throw new Error('version');
  const dataKey=privateDecrypt({key,oaepHash:'sha256'},box.subarray(1,385));
  try {
    const cipher=createDecipheriv('aes-256-gcm',dataKey,box.subarray(385,397));
    cipher.setAAD(Buffer.from(context));
    cipher.setAuthTag(box.subarray(397,413));
    const bytes=cipher.update(box.subarray(413));
    try {cipher.final();return bytes;} catch(error) {bytes.fill(0);throw error;}
  } finally {dataKey.fill(0);}
}
function exportBytes(cfg,job) {
  const key=loadWrappingKey(cfg);
  const decoder=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true});
  const items=job.items.map(({box,context,...metadata})=>{
    const bytes=openEnvelope(cfg,Buffer.from(box,'base64'),context,key);
    try {return {...metadata,body:decoder.decode(bytes)};} finally {bytes.fill(0);}
  });
  const script=fileURLToPath(new URL('../../../tools/portable_text.py',import.meta.url));
  const input=Buffer.from(JSON.stringify({title:job.title,locale:job.locale,items}));
  try {
    const result=spawnSync(cfg.python,['-I','-B',script],{input,windowsHide:true,timeout:10000,
      maxBuffer:12*1024*1024,stdio:['pipe','pipe','ignore']});
    if(result.status!==0 || !result.stdout?.length) throw new Error('export');
    return result.stdout;
  } finally {input.fill(0);}
}
function openSource(cfg, box, src, objectKey) {
  const data=openEnvelope(cfg,box,objectKey+'/source');
  if(data.length!==src.byte_size || createHash('sha256').update(data).digest('hex')!==src.sha256) {
    data.fill(0);
    throw new Error('integrity');
  }
  return data;
}

async function serveMemoryReads(cfg) {
  const db=new pg.Client({host:'127.0.0.1',port:cfg.dbPort,user:'legasee_worker',password:cfg.dbPassword,
    database:'postgres',connectionTimeoutMillis:3000,statement_timeout:5000,idle_in_transaction_session_timeout:25000});
  await db.connect();
  try {
    while(true) {
      let worked=false;
      for (const kind of ['memory_read','text_export']) {
        await db.query('BEGIN');
        const job=(await db.query('SELECT * FROM legasee.next_'+kind+'()')).rows[0];
        if(job) {
          worked=true;
          let reply=null;
          try {
            const key=await importJWK(job.pub,'ECDH-ES');
            const bytes=kind==='text_export' ? exportBytes(cfg,job) : openEnvelope(cfg,job.box,job.context);
            try {
              reply=await new CompactEncrypt(bytes).setProtectedHeader({alg:'ECDH-ES',enc:'A256GCM',kid:job.id}).encrypt(key);
            } finally {bytes.fill(0);}
          } catch { /* Missing key or invalid envelope yields a neutral unavailable result. */ }
          try {
            await db.query('SELECT legasee.finish_'+kind+'($1,$2)',[job.id,reply]);
          } catch(error) {
            // A failed receipt and its outbox event must roll back together.
            // Let the other queue run while this live request awaits a retry.
            await db.query('ROLLBACK');
            if(!['23514','40001','40P01'].includes(error.code)) throw error;
            await delay(250);
            continue;
          }
        }
        await db.query('COMMIT');
      }
      if(!worked) await delay(250);
    }
  } finally {await db.end();}
}

async function fetchBox(storage, objectKey, size) {
  if(!Number.isInteger(size) || size<1 || size>1048576) throw new Error('size');
  const expected=size+413;
  const response=await storage.send(new GetObjectCommand({Bucket:'quarantine',Key:objectKey}),
    {abortSignal:AbortSignal.timeout(4000)});
  const chunks=[];
  let length=0;
  try {
    if(response.ContentLength!==expected) throw new Error('size');
    for await(const chunk of response.Body) {
      length+=chunk.length;
      if(length>expected) throw new Error('size');
      chunks.push(chunk);
    }
    if(length!==expected) throw new Error('truncated');
    return Buffer.concat(chunks,length);
  } finally {response.Body.destroy();}
}
function parseInSandbox(cfg, data, operation) {
  const stage=mkdtempSync(path.join(cfg.work,'attempt-'));
  try {
    const parser=spawnSync(cfg.python,['-E','-s','-B',cfg.launcher,stage,operation],{
      input:data,timeout:14000,windowsHide:true,stdio:['pipe','ignore','ignore']
    });
    return parser.status;
  } finally {
    // The broker also cleans up when it has to terminate the trusted launcher.
    rmSync(path.join(stage,'input.bin'),{force:true});
    rmSync(path.join(stage,'validate.exe'),{force:true});
    rmSync(path.join(stage,'ffmpeg.exe'),{force:true});
    rmdirSync(stage);
  }
}
async function scanInSandbox(cfg, data) {
  const stage=mkdtempSync(path.join(cfg.work,'screen-'));
  try {
    const child=spawn(cfg.python,['-E','-s','-B',cfg.scanLauncher,stage],{
      timeout:120000,windowsHide:true,stdio:['pipe','ignore','ignore']
    });
    const result=new Promise((resolve,reject)=>{
      child.once('error',reject);
      child.once('close',code=>resolve(code));
    });
    // A launcher that rejects the snapshot may exit before reading the pipe.
    let pipeFailed=false;
    child.stdin.on('error',()=>{pipeFailed=true;});
    child.stdin.end(data);
    const code=await result;
    return pipeFailed?null:code;
  } finally {
    rmSync(path.join(stage,'input.bin'),{force:true});
    rmdirSync(stage);
  }
}
async function processOne(cfg, screening=false) {
  const db=new pg.Client({host:'127.0.0.1',port:cfg.dbPort,user:'legasee_worker',password:cfg.dbPassword,
    database:'postgres',connectionTimeoutMillis:3000,statement_timeout:5000,idle_in_transaction_session_timeout:25000});
  const storage=new S3Client({endpoint:'http://127.0.0.1:'+cfg.storePort,region:'us-east-1',forcePathStyle:true,
    credentials:cfg.reader,maxAttempts:1});
  await db.connect();
  try {
    const queue=screening?'screening':'validation';
    const job=(await db.query('SELECT * FROM legasee.claim_'+queue+'()')).rows[0];
    if(!job) return 'idle';
    const attempt=[job.event_id,job.attempt];
    await db.query('BEGIN');
    const src=(await db.query('SELECT * FROM legasee.'+queue+'_source($1,$2)',attempt)).rows[0];
    if(!src) {await db.query('COMMIT'); return 'stale';}
    const objectKey=src.workspace_id+'/'+src.upload_id;
    const box=await fetchBox(storage,objectKey,src.byte_size);
    const live=async()=> (await db.query('SELECT legasee.renew_'+queue+'($1,$2) AS ok',attempt)).rows[0].ok;
    if(!await live()) {await db.query('COMMIT'); return 'stale';}
    const data=openSource(cfg,box,src,objectKey);
    let status;
    try {
      if(!await live()) {await db.query('COMMIT'); return 'stale';}
      if(screening) {
        // Start under the authority locks. Release them during the bounded
        // scan so revocations can commit before the final scope check.
        const [scan,commit]=await Promise.allSettled([scanInSandbox(cfg,data),db.query('COMMIT')]);
        if(commit.status==='rejected' || scan.status==='rejected') throw new Error('screening unavailable');
        const code=scan.value;
        const verdict=code===43?'no_detection':code===44?'detected':null;
        if(!verdict) return 'unavailable';
        const receipt=await db.query('SELECT legasee.finish_screening($1,$2,$3,$4,$5) AS ok',
          [...attempt,verdict,cfg.signatures.daily,cfg.signatures.databaseSha256]);
        return receipt.rows[0].ok?'completed':'stale';
      }
      status=parseInSandbox(cfg,data,'structure');
      if(status===0) {
        if(!await live()) {await db.query('COMMIT'); return 'stale';}
        if(parseInSandbox(cfg,data,'decode')!==42) throw new Error('PCM decode not verified');
      } else if(status!==40) {
        throw new Error('validator unavailable');
      }
    } finally {data.fill(0);}
    // Release the execution locks. A revocation racing completion is checked again.
    await db.query('COMMIT');
    const finish=status===0?'SELECT legasee.finish_pcm_decode($1,$2) AS ok':
      "SELECT legasee.finish_validation($1,$2,'unsupported') AS ok";
    const result=await db.query(finish,attempt);
    return result.rows[0].ok?'completed':'stale';
  } finally {storage.destroy(); await db.end();}
}
try {
  const cfg=JSON.parse(readFileSync(0,'utf8'));
  if(cfg.action==='init') process.stdout.write(initialize(cfg.keyFile,cfg.fixturePem));
  else if(cfg.action==='read') await serveMemoryReads(cfg);
  else if(cfg.action==='run' || cfg.action==='scan') process.stdout.write(await processOne(cfg,cfg.action==='scan'));
  else throw new Error('mode');
} catch {
  // SDK, DB, process and crypto exception details must never enter service logs.
  console.error('Validation operation failed');
  process.exitCode=1;
}
