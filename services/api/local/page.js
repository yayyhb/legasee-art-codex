let lang = document.documentElement.lang;
const ws = document.querySelector('#new-workspace');
const archive = document.querySelector('#new-archive');
const select = archive.elements.workspace;
const list = document.querySelector('#archives');
const status = document.querySelector('#status');
const pendingKeys = new Map();
async function api(path, body) {
  const headers = {'Accept-Language': lang};
  const contents=body && JSON.stringify(body);
  if (body) {
    const pending=pendingKeys.get(path);
    const key=pending?.contents===contents ? pending.key : crypto.randomUUID();
    pendingKeys.set(path,{contents,key});
    Object.assign(headers, {'Content-Type':'application/json','Idempotency-Key':key,
      'X-CSRF-Token':document.querySelector('[name=csrf]').value});
  }
  const r = await fetch('/client/api/v1/' + path,{method:body?'POST':'GET',headers,body:body && JSON.stringify(body)});
  if (!r.ok) {
    const issue = await r.json().catch(()=>({}));
    throw new Error(issue.title || (lang==='de'?'Anfrage fehlgeschlagen':'Request failed'));
  }
  const result=await r.json();
  if(body) pendingKeys.delete(path);
  return result;
}
async function refreshArchives() {
  const w = select.value;
  list.replaceChildren();
  if (!w) return;
  let cursor = null;
  do {
    const page = await api('workspaces/'+w+'/archives'+(cursor?'?cursor='+encodeURIComponent(cursor):''));
    if (w !== select.value) return;
    for (const a of page.items) {
      const li=document.createElement('li');
      li.textContent=a.title+(a.person?' · '+a.person.displayName:''); list.append(li);
    }
    cursor=page.nextCursor;
  } while (cursor);
}
async function refresh(preferred) {
  const self = await api('me');
  select.replaceChildren(...self.workspaces.map(w=>new Option(w.name,w.id)));
  if (preferred) select.value=preferred;
  await refreshArchives();
}
function handle(form, operation) {
  form.addEventListener('submit',async e=>{
    e.preventDefault(); const btn=form.querySelector('button'); btn.disabled=true;
    try { await operation(); status.textContent=lang==='de'?'Gespeichert.':'Saved.'; }
    catch(err){status.textContent=err.message;} finally {btn.disabled=false;}
  });
}
handle(ws,async()=>{const w=await api('workspaces',{name:ws.elements.name.value});ws.reset();await refresh(w.id);});
handle(archive,async()=>{
  await api('workspaces/'+select.value+'/archives',{title:archive.elements.title.value,
    person:{displayName:archive.elements.person.value,lifeStatus:'living'}});
  archive.elements.title.value='';archive.elements.person.value='';await refreshArchives();
});
select.addEventListener('change',()=>refreshArchives().catch(e=>{status.textContent=e.message;}));
// Translate labels in place so unsaved synthetic input stays only in this page.
document.querySelector('nav').addEventListener('click',async e=>{
  const link=e.target.closest('a[lang]');
  if(!link || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  try {
    const response=await fetch(link.href);
    const translated=new DOMParser().parseFromString(await response.text(),'text/html');
    if(!translated.querySelector('#new-workspace')) {location.assign(link.href);return;}
    for (const selector of ['h1','main > p:first-of-type','h2','form button','label']) {
      const current=document.querySelectorAll(selector), next=translated.querySelectorAll(selector);
      current.forEach((element,i)=>{element.firstChild.nodeValue=next[i].firstChild.nodeValue;});
    }
    lang=translated.documentElement.lang;
    document.documentElement.lang=lang;
    document.title=translated.title;
    status.textContent='';
    history.replaceState(null,'',link.href);
  } catch {status.textContent=lang==='de'?'Sprachwechsel fehlgeschlagen':'Language change failed';}
});
refresh().catch(e=>{status.textContent=e.message;});
