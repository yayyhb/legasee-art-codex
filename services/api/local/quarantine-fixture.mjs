// Disposable acceptance fixture. Only the test supervisor can invoke the readback;
// keys and synthetic bytes use anonymous pipes. Never print an SDK exception.
import { createDecipheriv, generateKeyPairSync, privateDecrypt } from 'node:crypto';
import { CreateBucketCommand, GetObjectCommand, S3Client } from '@aws-sdk/client-s3';

let input='';
for await (const chunk of process.stdin) input+=chunk;
const fixture=JSON.parse(input);
const bucket='quarantine';
function client(credentials) {
  return new S3Client({endpoint:'http://127.0.0.1:'+fixture.port,region:'us-east-1',forcePathStyle:true,credentials,maxAttempts:1});
}
async function mustDeny(operation) {
  try {await operation;} catch(e) {if(e.$metadata?.httpStatusCode===403) return; throw e;}
  throw new Error('expected denial');
}
function openEnvelope(envelope,context) {
  if(envelope[0]!==1) throw new Error('version');
  const key=privateDecrypt({key:fixture.privateKey,oaepHash:'sha256'},envelope.subarray(1,385));
  try {
    const cipher=createDecipheriv('aes-256-gcm',key,envelope.subarray(385,397));
    cipher.setAAD(Buffer.from(context));
    cipher.setAuthTag(envelope.subarray(397,413));
    return Buffer.concat([cipher.update(envelope.subarray(413)),cipher.final()]);
  } finally {key.fill(0);}
}
try {
  if (fixture.action==='init' || fixture.action==='bucket' || fixture.action==='init-memory') {
    if (fixture.action!=='init-memory') await client(fixture.admin).send(new CreateBucketCommand({Bucket:bucket}));
    if (fixture.action==='bucket') process.exit(0);
    const keys=generateKeyPairSync('rsa',{modulusLength:3072,
      publicKeyEncoding:{type:'spki',format:'pem'},privateKeyEncoding:{type:'pkcs8',format:'pem'}});
    process.stdout.write(JSON.stringify(keys));
  } else if (fixture.action==='verify-memory') {
    const context=[fixture.workspace,fixture.archive,fixture.memory,fixture.perspective,'body-v1'].join('/');
    const envelope=Buffer.from(fixture.box,'hex');
    if(!openEnvelope(envelope,context).equals(Buffer.from(fixture.body,'utf8'))) throw new Error('body mismatch');
    let rejected=false;
    try {openEnvelope(envelope,context+'/different');} catch {rejected=true;}
    if(!rejected) throw new Error('context');
    process.stdout.write('verified');
  } else if (fixture.action==='verify') {
    const Key=fixture.workspace+'/'+fixture.id, get=()=>new GetObjectCommand({Bucket:bucket,Key});
    const anon=await fetch('http://127.0.0.1:'+fixture.port+'/'+bucket+'/'+Key);
    if (anon.status!==403) throw new Error('anonymous read');
    await mustDeny(client(fixture.writer).send(get()));
    const response=await client(fixture.reader).send(get());
    const box=Buffer.from(await response.Body.transformToByteArray());
    const expected=Buffer.from(fixture.bytes,'base64');
    const open=(envelope,purpose)=>openEnvelope(envelope,Key+'/'+purpose);
    if (!open(box,'source').equals(expected)) throw new Error('source mismatch');
    const metadata=JSON.parse(open(Buffer.from(fixture.metadata,'hex'),'metadata'));
    if (metadata.filename!==fixture.filename || metadata.mime!==fixture.mime) throw new Error('metadata mismatch');
    const corrupt=Buffer.from(box);
    corrupt[corrupt.length-1]^=1;
    let rejected=false;
    try {open(corrupt,'source');} catch {rejected=true;}
    if(!rejected) throw new Error('tag');
    process.stdout.write('verified');
  } else throw new Error('unknown fixture operation');
} catch(e) {
  console.error('Quarantine fixture failed',fixture.action,e.$metadata?.httpStatusCode??'local',
    /^[a-zA-Z0-9_]{1,60}$/.test(e.name)?e.name:'Error');
  process.exitCode=1;
}
