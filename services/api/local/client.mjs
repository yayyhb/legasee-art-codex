// Loopback-only reference client. Tokens never leave this server.
import http from 'node:http';
import { randomBytes } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import * as oidc from 'openid-client';

const port = Number(process.env.LEGASEE_CLIENT_PORT), origin = 'http://127.0.0.1:' + port;
const api = 'http://127.0.0.1:' + Number(process.env.LEGASEE_API_PORT);
const issuer = process.env.LEGASEE_ISSUER;
if (!/^http:\/\/127\.0\.0\.1:\d+\/realms\/legasee-local$/.test(issuer)) throw new Error('Expected local issuer');
const config = await oidc.discovery(new URL(issuer), 'legasee-local-client',
  process.env.LEGASEE_CLIENT_SECRET, undefined, {execute:[oidc.allowInsecureRequests,oidc.enableNonRepudiationChecks]});
const callback = origin + '/client/callback';
const browserJs = await readFile(new URL('./page.js',import.meta.url));
const browserCss = await readFile(new URL('./page.css',import.meta.url));
const sessions = new Map(), token = () => randomBytes(32).toString('base64url');
const cookie = 'legasee' + port;
function sessionCookie(res, id) {
  res.setHeader('Set-Cookie',cookie+'='+id+'; Path=/client; HttpOnly; SameSite=Lax; Max-Age='+(id ? '600':'0'));
}
setInterval(()=>{for(const [id,s] of sessions) if(s.until<=Date.now()) sessions.delete(id);},30000).unref();
const texts = {
  de:['Privates Archiv','Anmelden','Arbeitsbereich','Arbeitsbereich anlegen','Archivtitel','Name der Person',
      'Archiv für eine lebende Person anlegen','Meine Archive','Abmelden','Lokal · Nur synthetische Daten'],
  en:['Private archive','Sign in','Workspace','Create workspace','Archive title','Person’s name',
      'Create archive for a living person','My archives','Sign out','Local · Synthetic data only']
};
function page(lang,s) {
  const [title,login,w,newW,a,p,newA,list,logout,note]=texts[lang];
  return `<!doctype html><html lang="${lang}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
  <title>${title}</title><link rel="stylesheet" href="/client/page.css"><main><h1>${title}</h1><p>${note}</p><nav aria-label="Deutsch / English"><a href="?lang=de" lang="de">Deutsch</a> · <a href="?lang=en" lang="en">English</a></nav>
  ${s ? `<form id="new-workspace"><label>${w} <input name="name" required maxlength="200"></label><button>${newW}</button></form>
  <form id="new-archive"><label>${w} <select name="workspace" required></select></label>
  <label>${a} <input name="title" required maxlength="200"></label>
  <label>${p} <input name="person" required maxlength="200"></label><button>${newA}</button></form>
  <h2>${list}</h2><ul id="archives"></ul>
  <form id="upload"><label>${lang==='de'?'Zielarchiv':'Destination archive'} <select name="destination" required></select></label>
  <label>${lang==='de'?'Synthetische Datei (bis 1 MiB)':'Synthetic file (up to 1 MiB)'} <input name="file" type="file" required></label>
  <button>${lang==='de'?'In Quarantäne hochladen':'Upload to quarantine'}</button></form>
  <button type="button" id="check-upload" disabled>${lang==='de'?'Letzten Upload prüfen':'Check last upload'}</button>
  <section aria-labelledby="memory-heading"><h2 id="memory-heading">${lang==='de'?'Erinnerung festhalten':'Write a memory'}</h2>
  <form id="new-memory"><label>${lang==='de'?'Archiv für die Erinnerung':'Archive for this memory'} <select name="memoryArchive" required></select></label>
  <button type="button" id="guide-toggle" aria-expanded="false" aria-controls="guide" disabled>${lang==='de'?'Lebensfrage anzeigen':'Show a life question'}</button>
  <div id="guide" hidden>
  <p id="guide-question" tabindex="-1" aria-live="polite" aria-atomic="true" aria-describedby="guide-note"></p>
  <p id="guide-note">${lang==='de'?'Beim Speichern wird diese Frage mit deiner Schilderung verknüpft.':'Saving your memory links this question to your recollection.'}</p>
  <button type="button" id="skip-question">${lang==='de'?'Frage überspringen':'Skip question'}</button></div>
  <label>${lang==='de'?'Titel der Erinnerung':'Memory title'} <input name="memoryTitle" maxlength="200" required></label>
  <label>${lang==='de'?'Ungefähres Jahr (optional)':'Approximate year (optional)'} <input name="year" type="number" min="1" max="9999" step="1"></label>
  <label>${lang==='de'?'Meine Schilderung':'My recollection'} <textarea name="recollection" rows="4" maxlength="2000" required aria-describedby="memory-note"></textarea></label>
  <label>${lang==='de'?'Sprache der Schilderung':'Language of recollection'} <select name="bodyLanguage"><option value="de"${lang==='de'?' selected':''}>Deutsch</option><option value="en"${lang==='en'?' selected':''}>English</option></select></label>
  <p id="memory-note">${lang==='de'?'Dein Text wird verschlüsselt gespeichert. In der Zeitleiste siehst du Titel, Jahr und Urheberschaft.':'Your text is stored encrypted. The timeline shows the title, year and authorship.'}</p>
  <button>${lang==='de'?'Erinnerung speichern':'Save memory'}</button></form></section>
  <section aria-labelledby="timeline-heading"><h2 id="timeline-heading">${lang==='de'?'Zeitleiste':'Timeline'}</h2>
  <form id="title-search" method="post" role="search"><label>${lang==='de'?'Erinnerungstitel durchsuchen':'Search memory titles'} <input name="q" type="search" maxlength="200" autocomplete="off" disabled></label>
  <fieldset id="year-filters" disabled><legend>${lang==='de'?'Zeitraum (optional)':'Year range (optional)'}</legend>
  <label>${lang==='de'?'Von Jahr':'From year'} <input name="fromYear" type="number" min="1" max="9999" step="1"></label>
  <label>${lang==='de'?'Bis Jahr':'Through year'} <input name="toYear" type="number" min="1" max="9999" step="1"></label>
  <div class="undated-choice"><input id="undated" name="undated" type="checkbox"><label for="undated">${lang==='de'?'Nur Erinnerungen ohne Jahresangabe':'Only memories with an unknown year'}</label></div></fieldset>
  <fieldset id="perspective-filters" disabled><legend>${lang==='de'?'Schilderung (optional)':'Recollection (optional)'}</legend>
  <label>${lang==='de'?'Textsprache':'Text language'} <select name="language">
    <option value="">${lang==='de'?'Alle Sprachen':'All languages'}</option>
    <option value="de">${lang==='de'?'Deutsch':'German'}</option>
    <option value="en">${lang==='de'?'Englisch':'English'}</option>
  </select></label>
  <label>${lang==='de'?'Lebensfrage':'Life question'} <select name="question">
    <option value="">${lang==='de'?'Alle Erinnerungen':'All memories'}</option>
    <option value="guided">${lang==='de'?'Mit Lebensfrage':'With a life question'}</option>
    <option value="free">${lang==='de'?'Ohne Lebensfrage':'Without a life question'}</option>
  </select></label></fieldset>
  <button type="submit" disabled>${lang==='de'?'Suchen':'Search'}</button>
  <button type="button" id="clear-search" hidden>${lang==='de'?'Alle Erinnerungen anzeigen':'Show all memories'}</button></form>
  <p id="search-summary" aria-live="polite" aria-atomic="true"></p>
  <p id="timeline-empty" hidden>${lang==='de'?'Noch keine Erinnerungen in diesem Archiv.':'No memories in this archive yet.'}</p>
  <ol id="timeline" data-reader="${process.env.LEGASEE_MEMORY_READ==='1'?'on':'off'}"></ol><button id="more-memories" type="button" hidden>${lang==='de'?'Weitere Erinnerungen laden':'Load more memories'}</button></section>
  ${process.env.LEGASEE_MEMORY_READ==='1'?`<p id="export-note">${lang==='de'?'Die ZIP-Datei enthält deine eigenen Texterinnerungen aus dem gewählten Archiv. Wer die Datei hat, kann die Texte offline lesen.':'The ZIP contains your own text memories from the selected archive. Anyone with the file can read the texts offline.'}</p>
  <button type="button" id="export-texts" aria-describedby="export-note" disabled>${lang==='de'?'Eigene Texte als ZIP herunterladen':'Download my texts as ZIP'}</button>
  <a id="export-checksum" download="legasee-texts.zip.sha256" hidden>${lang==='de'?'Prüfsumme für diesen Download speichern':'Save checksum for this download'}</a>`:''}
  <p role="status" id="status"></p><form method="post" action="/client/logout">
  <input type="hidden" name="csrf" value="${s.csrf}"><button>${logout}</button></form><script src="/client/page.js" defer></script>`
  : `<p><a href="/client/login?lang=${lang}">${login}</a></p>`}</main></html>`;
}
async function body(req,limit=8192,binary=false) {
  const chunks=[]; let bytes=0;
  for await (const chunk of req) { bytes+=chunk.length; if(bytes>limit) throw new Error(); chunks.push(chunk); }
  const data=Buffer.concat(chunks,bytes);
  return binary?data:data.toString('utf8');
}
const paths = /^\/v1\/(?:me|question-prompts|workspaces(?:\/[a-f0-9-]{36}(?:\/archives(?:\/[a-f0-9-]{36}(?:\/(?:uploads|memories(?:\/[a-f0-9-]{36}\/perspectives\/[a-f0-9-]{36}\/body)?|timeline|search|exports\/self-authored-text\.zip))?)?|\/uploads\/[a-f0-9-]{36}(?:\/parts\/1|\/complete)?)?)?)$/;
http.createServer(async(req,res)=>{
  const lang = req.headers['accept-language']?.startsWith('en')?'en':'de';
  const fail=(n)=>{res.statusCode=n; res.end(lang==='de'?'Anfrage nicht verfügbar':'Request unavailable');};
  res.setHeader('Cache-Control','no-store');
  res.setHeader('Referrer-Policy','no-referrer');
  res.setHeader('X-Content-Type-Options','nosniff');
  res.setHeader('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'");
  const redirect=(to)=>{res.writeHead(303,{Location:to});res.end();};
  try {
    if(req.headers.host!==new URL(origin).host) return fail(400);
    const url=new URL(req.url,origin), path=url.pathname;
    const id=req.headers.cookie?.split('; ').find(x=>x.startsWith(cookie+'='))?.slice(cookie.length+1);
    let s=sessions.get(id);
    if(s && s.until<=Date.now()){sessions.delete(id);s=undefined;}
    const locale=url.searchParams.get('lang')==='en'?'en':url.searchParams.get('lang')==='de'?'de':s?.lang??lang;
    if(req.method==='GET' && path==='/client/') {
      res.setHeader('content-type','text/html; charset=utf-8');return res.end(page(locale,s?.tokens?s:null));
    }
    if(req.method==='GET' && path==='/client/page.js') {
      res.setHeader('content-type','text/javascript; charset=utf-8');return res.end(browserJs);
    }
    if(req.method==='GET' && path==='/client/page.css') {
      res.setHeader('content-type','text/css; charset=utf-8');return res.end(browserCss);
    }
    if(req.method==='GET' && path==='/client/login'){
      if(sessions.size>=500) return fail(429);
      if(id) sessions.delete(id);
      const state=oidc.randomState(),nonce=oidc.randomNonce(),verifier=oidc.randomPKCECodeVerifier(),key=token();
      const target=oidc.buildAuthorizationUrl(config,{redirect_uri:callback,response_type:'code',scope:'openid email',
        state,nonce,code_challenge:await oidc.calculatePKCECodeChallenge(verifier),code_challenge_method:'S256',ui_locales:locale});
      sessions.set(key,{state,nonce,verifier,lang:locale,until:Date.now()+180000});
      sessionCookie(res,key);return redirect(target.href);
    }
    if(req.method==='GET' && path==='/client/callback'){
      if(!s?.verifier) return fail(401);
      sessions.delete(id);
      const tokens=await oidc.authorizationCodeGrant(config,url,{expectedState:s.state,expectedNonce:s.nonce,pkceCodeVerifier:s.verifier,idTokenExpected:true});
      const key=token();
      sessions.set(key,{tokens,lang:s.lang,csrf:token(),until:Date.now()+Math.min(tokens.expires_in??60,600)*1000});
      sessionCookie(res,key);return redirect('/client/?lang='+s.lang);
    }
    if(!s?.tokens) return fail(401);
    if(['POST','PUT','DELETE'].includes(req.method) && req.headers.origin!==origin) return fail(403);
    if(req.method==='POST' && path==='/client/logout'){
      if(new URLSearchParams(await body(req)).get('csrf')!==s.csrf) return fail(403);
      sessions.delete(id);sessionCookie(res,'');
      if(s.tokens.refresh_token) await fetch(issuer+'/protocol/openid-connect/logout',{method:'POST',redirect:'error',
        signal:AbortSignal.timeout(4000),body:new URLSearchParams({client_id:'legasee-local-client',client_secret:process.env.LEGASEE_CLIENT_SECRET,refresh_token:s.tokens.refresh_token})});
      return redirect('/client/?lang='+locale);
    }
    const upstream=path.slice('/client/api'.length);
    if(!path.startsWith('/client/api/') || !paths.test(upstream) || !['GET','POST','PUT','DELETE'].includes(req.method)) return fail(404);
    const headers={Authorization:'Bearer '+s.tokens.access_token,'Accept-Language':lang};
    const textExport=upstream.endsWith('/exports/self-authored-text.zip');
    if(textExport && (req.method!=='GET' || req.headers['x-csrf-token']!==s.csrf)) return fail(403);
    let data;
    if(req.method!=='GET'){
      if(req.headers['x-csrf-token']!==s.csrf) return fail(403);
      if(req.method==='PUT') {
        if(!upstream.endsWith('/parts/1') || req.headers['content-type']!=='application/octet-stream' || req.headers['content-encoding']) return fail(422);
        const length=Number(req.headers['content-length']);
        if(!Number.isSafeInteger(length) || length<1) return fail(422);
        if(length>1048576) return fail(413);
        headers['Content-Type']='application/octet-stream';data=await body(req,length,true);
      } else if(req.method==='POST') {
        headers['Idempotency-Key']=req.headers['idempotency-key']??''; headers['Content-Type']='application/json';
        data=await body(req,upstream.endsWith('/memories')?32768:8192);
      }
    }
    const timeout=textExport?50000:upstream.endsWith('/body')?16000:8000;
    const r=await fetch(api+upstream+url.search,{method:req.method,headers,body:data,redirect:'error',signal:AbortSignal.timeout(timeout)});
    const responseBody=Buffer.from(await r.arrayBuffer());
    if((textExport || upstream.endsWith('/body') || upstream.endsWith('/search')) && (sessions.get(id)!==s || s.until<=Date.now())) {
      responseBody.fill(0);
      return fail(401);
    }
    for(const k of ['content-type','content-language','content-disposition','etag','location']) if(r.headers.has(k)) res.setHeader(k,r.headers.get(k));
    if(textExport && r.status===200 && r.headers.has('content-digest')) res.setHeader('Content-Digest',r.headers.get('content-digest'));
    res.statusCode=r.status;res.end(responseBody);
  } catch (e) {
    // Keep diagnostics to library error codes. Messages can contain private URLs or tokens.
    const code=typeof e.code==='string' && /^(?:OAUTH|ERR)_[A-Z_]{1,60}$/.test(e.code)?e.code:'REQUEST_FAILED';
    const reason=['invalid_client','invalid_grant','unauthorized_client','invalid_request'].includes(e.error)?e.error:'';
    console.error('Local client:',code,reason);
    if(!res.headersSent) fail(400); else res.end();
  }
}).listen(port,'127.0.0.1');
