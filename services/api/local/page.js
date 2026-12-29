let lang = document.documentElement.lang;
const ws = document.querySelector('#new-workspace');
const archive = document.querySelector('#new-archive');
const select = archive.elements.workspace;
const list = document.querySelector('#archives');
const upload = document.querySelector('#upload');
const status = document.querySelector('#status');
const checkUpload = document.querySelector('#check-upload');
const memoryForm = document.querySelector('#new-memory');
const memoryArchive = memoryForm.elements.memoryArchive;
const guide = document.querySelector('#guide');
const guideToggle = document.querySelector('#guide-toggle');
const questionText = document.querySelector('#guide-question');
let questions=[], questionIndex=0, guideGeneration=0;
const timeline = document.querySelector('#timeline');
const emptyTimeline = document.querySelector('#timeline-empty');
const searchForm = document.querySelector('#title-search');
const clearSearchButton = document.querySelector('#clear-search');
const searchSummary = document.querySelector('#search-summary');
let appliedSearch=null;
const moreMemories = document.querySelector('#more-memories');
const exportButton = document.querySelector('#export-texts');
const checksumLink = document.querySelector('#export-checksum');
let activeExport=null;
let timelineLoad=0, archiveLoad=0, nextMemoryPage=null;
let lastUpload;
const pendingKeys = new Map();
async function api(path, body, method=body?'POST':'GET', requestKey) {
  const headers = {'Accept-Language': lang};
  const zip=path.endsWith('/exports/self-authored-text.zip');
  if(zip) headers['X-CSRF-Token']=document.querySelector('[name=csrf]').value;
  const contents=method==='POST'?JSON.stringify(body):undefined;
  if (method==='POST') {
    if(!path.endsWith('/search')) {
      const pending=pendingKeys.get(path);
      const key=requestKey ?? (pending?.contents===contents ? pending.key : crypto.randomUUID());
      pendingKeys.set(path,{contents,key});
      headers['Idempotency-Key']=key;
    }
    Object.assign(headers, {'Content-Type':'application/json',
      'X-CSRF-Token':document.querySelector('[name=csrf]').value});
  }
  if (method==='PUT') Object.assign(headers,{'Content-Type':'application/octet-stream','X-CSRF-Token':document.querySelector('[name=csrf]').value});
  let r;
  try {r=await fetch('/client/api/v1/' + path,{method,headers,body:method==='PUT'?body:contents});}
  catch {throw new Error(lang==='de'?'Verbindung unterbrochen. Bitte erneut versuchen.':'Connection interrupted. Please try again.');}
  if (!r.ok) {
    const issue = await r.json().catch(()=>({}));
    throw new Error(issue.title || (lang==='de'?'Anfrage fehlgeschlagen':'Request failed'));
  }
  const result=zip?r:await r.json();
  if(body) pendingKeys.delete(path);
  return result;
}
async function refreshArchives() {
  const w = select.value, generation=++archiveLoad, previousArchive=memoryArchive.value;
  list.replaceChildren();
  upload.elements.destination.replaceChildren();
  memoryArchive.replaceChildren();
  cancelExport();
  clearTimeline();
  if (!w) return;
  const memoryOptions=[];
  let cursor = null;
  do {
    const page = await api('workspaces/'+w+'/archives'+(cursor?'?cursor='+encodeURIComponent(cursor):''));
    if (generation !== archiveLoad) return;
    for (const a of page.items) {
      const li=document.createElement('li');
      li.textContent=a.title+(a.person?' · '+a.person.displayName:''); list.append(li);
      upload.elements.destination.add(new Option(a.title,a.id));
      memoryOptions.push(new Option(a.title,a.id));
    }
    cursor=page.nextCursor;
  } while (cursor);
  memoryArchive.replaceChildren(...memoryOptions);
  if (memoryOptions.some(o=>o.value===previousArchive)) memoryArchive.value=previousArchive;
  else if(previousArchive) {clearDraft();resetSearch();}
  await loadTimeline();
}
function clearTimeline() {
  timelineLoad++;
  nextMemoryPage=null;
  timeline.replaceChildren();
  moreMemories.hidden=true;
  emptyTimeline.hidden=true;
  searchSummary.textContent='';
  searchForm.elements.q.disabled=!memoryArchive.value;
  for(const group of searchForm.querySelectorAll('fieldset')) group.disabled=!memoryArchive.value;
  searchForm.querySelector('[type=submit]').disabled=!memoryArchive.value;
  guideToggle.disabled=!memoryArchive.value;
}
function cancelExport() {
  activeExport=null;
  if(exportButton) exportButton.disabled=true;
  clearChecksum();
}
function clearChecksum() {
  if(!checksumLink?.hasAttribute('href')) return;
  URL.revokeObjectURL(checksumLink.href);
  checksumLink.removeAttribute('href');
  checksumLink.hidden=true;
}
exportButton?.addEventListener('click',async()=>{
  const request={};
  clearChecksum();
  activeExport=request;
  const path='workspaces/'+select.value+'/archives/'+memoryArchive.value+'/exports/self-authored-text.zip';
  exportButton.disabled=true;
  status.textContent=lang==='de'?'ZIP-Datei wird erstellt.':'Preparing ZIP file.';
  try {
    const response=await api(path);
    const bytes=await response.arrayBuffer();
    const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
    if(activeExport!==request) return;
    const expectedHeader='sha-256=:'+btoa(String.fromCharCode(...digest))+':';
    if(response.headers.get('Content-Digest')!==expectedHeader) {
      throw new Error(lang==='de'?'ZIP-Prüfsumme konnte nicht bestätigt werden. Bitte erneut herunterladen.':'Could not verify the ZIP checksum. Please download again.');
    }
    const link=document.createElement('a');
    const url=URL.createObjectURL(new Blob([bytes],{type:'application/zip'}));
    try {
      link.href=url;
      link.download='legasee-texts.zip';
      link.click();
    } finally {setTimeout(()=>URL.revokeObjectURL(url),1000);}
    checksumLink.href=URL.createObjectURL(new Blob([hex(digest)+'  legasee-texts.zip\n'],{type:'text/plain'}));
    checksumLink.hidden=false;
    status.textContent=lang==='de'?'Download gestartet.':'Download started.';
  } catch(error) {
    if(activeExport===request) status.textContent=error.message;
  } finally {
    if(activeExport===request) {activeExport=null;exportButton.disabled=false;}
  }
});
function addReadControl(item, entry) {
  const button=document.createElement('button'), body=document.createElement('p');
  const openLabel=lang==='de'?'Schilderung lesen':'Read recollection';
  const closeLabel=lang==='de'?'Schilderung schließen':'Close recollection';
  body.hidden=true;
  body.lang=entry.perspective.language;
  body.id='body-'+entry.perspective.id;
  body.className='recollection';
  button.type='button';
  button.textContent=openLabel;
  button.setAttribute('aria-label',openLabel+' · '+entry.title);
  button.setAttribute('aria-controls',body.id);
  button.setAttribute('aria-expanded','false');
  button.addEventListener('click',async()=>{
    if(!body.hidden) {
      body.replaceChildren();
      body.hidden=true;
      button.textContent=openLabel;
      button.setAttribute('aria-label',openLabel+' · '+entry.title);
      button.setAttribute('aria-expanded','false');
      return;
    }
    if(button.getAttribute('aria-busy')==='true') return;
    button.setAttribute('aria-busy','true');
    try {
      const path='workspaces/'+entry.workspaceId+'/archives/'+entry.archiveId+'/memories/'+entry.id+
        '/perspectives/'+entry.perspective.id+'/body';
      const result=await api(path);
      if(!item.isConnected) return;
      body.textContent=result.body;
      body.hidden=false;
      button.setAttribute('aria-expanded','true');
      button.textContent=closeLabel;
      button.setAttribute('aria-label',closeLabel+' · '+entry.title);
      status.textContent=lang==='de'?'Schilderung geöffnet.':'Recollection opened.';
    } catch(error) {
      if(item.isConnected) status.textContent=error.message;
    } finally {button.removeAttribute('aria-busy');}
  });
  item.append(' ',button,body);
}
function updateYearFields() {
  const {fromYear,toYear,undated}=searchForm.elements;
  fromYear.disabled=undated.checked;
  toYear.disabled=undated.checked;
}
searchForm.elements.undated.addEventListener('change',updateYearFields);
function resetSearch() {
  appliedSearch=null;
  searchForm.reset();
  updateYearFields();
  clearSearchButton.hidden=true;
}
function searchMessage(shown,{q,years,language,hasQuestion}) {
  const de=lang==='de';
  let yearLabel='';
  if(years==='unknown') yearLabel=de?'Jahr unbekannt':'unknown year';
  else if(years?.from && years.to) yearLabel=years.from===years.to?String(years.from):years.from+'–'+years.to;
  else if(years?.from) yearLabel=(de?'ab ':'from ')+years.from;
  else if(years?.to) yearLabel=(de?'bis ':'through ')+years.to;
  const labels=yearLabel?[yearLabel]:[];
  const {language:languages,question}=searchForm.elements;
  if(language) labels.push(languages.querySelector('option[value="'+language+'"]').textContent);
  if(hasQuestion!==undefined) labels.push(question.querySelector(hasQuestion?'[value="guided"]':'[value="free"]').textContent);
  const range=labels.length?' ('+labels.join(', ')+')':'';
  const title=q?(de?' für „'+q+'“':' for “'+q+'”'):'';
  if(shown) return de ? shown+' Treffer'+title+' angezeigt'+range+'.'
    : shown+(shown===1?' match':' matches')+' shown'+title+range+'.';
  const none=labels.length?(de?'Keine passenden Erinnerungen':'No matching memories'):(de?'Keine passenden Titel':'No matching titles');
  return none+title+range+'.';
}
window.addEventListener('pagehide',()=>{clearDraft();resetSearch();cancelExport();clearTimeline();});
window.addEventListener('pageshow',event=>{
  if(event.persisted) refresh(select.value).catch(error=>{status.textContent=error.message;});
});
async function loadTimeline(append=false) {
  if(!append) clearTimeline();
  const id=memoryArchive.value;
  if(!id) return;
  const generation=++timelineLoad;
  moreMemories.disabled=true;
  try {
    const root='workspaces/'+select.value+'/archives/'+id;
    const page=appliedSearch
      ? await api(root+'/search',{...appliedSearch,...(append?{cursor:nextMemoryPage}:{})})
      : await api(root+'/timeline'+(append?'?cursor='+encodeURIComponent(nextMemoryPage):''));
    if(generation!==timelineLoad) return;
    if(exportButton && !activeExport) exportButton.disabled=false;
    for(const entry of page.items) {
      const item=document.createElement('li');
      const year=entry.occurredStart?.slice(0,4);
      const when=year?(lang==='de'?'etwa ':'around ')+year:(lang==='de'?'Jahr unbekannt':'Year unknown');
      item.textContent=[entry.title,when,...(entry.perspective?[lang==='de'?'Von mir':'By me']:[])].join(' · ');
      if(entry.perspective?.questionPrompt) {
        const prompt=document.createElement('p');
        prompt.textContent=entry.perspective.questionPrompt[lang];
        item.append(prompt);
      }
      if(entry.perspective && timeline.dataset.reader==='on') addReadControl(item,entry);
      timeline.append(item);
    }
    nextMemoryPage=page.nextCursor;
    moreMemories.hidden=!nextMemoryPage;
    const shown=timeline.childElementCount;
    emptyTimeline.hidden=!!appliedSearch || shown>0;
    if(appliedSearch) searchSummary.textContent=searchMessage(shown,appliedSearch);
  } catch(error) {
    if(generation===timelineLoad) {clearTimeline();throw error;}
  } finally {if(generation===timelineLoad) moreMemories.disabled=false;}
}
function renderGuide() {
  guideToggle.setAttribute('aria-expanded',String(!guide.hidden));
  guideToggle.textContent=guide.hidden
    ? (lang==='de'?'Lebensfrage anzeigen':'Show a life question')
    : (lang==='de'?'Lebensfragen pausieren':'Pause life questions');
  questionText.textContent=guide.hidden?'':questions[questionIndex][lang];
}
guideToggle.addEventListener('click',async()=>{
  const generation=++guideGeneration;
  if(guide.hidden && !questions.length) {
    try {
      const result=await api('question-prompts');
      if(generation!==guideGeneration || !memoryArchive.value) return;
      questions=result.items;
      if(!questions.length) {
        status.textContent=lang==='de'?'Derzeit sind keine Lebensfragen verfügbar.':'No life questions are currently available.';
        return;
      }
    } catch(error) {
      if(generation===guideGeneration) status.textContent=error.message;
      return;
    }
  }
  guide.hidden=!guide.hidden;
  status.textContent='';
  renderGuide();
  if(!guide.hidden) questionText.focus();
});
document.querySelector('#skip-question').addEventListener('click',()=>{
  questionIndex=(questionIndex+1)%questions.length;
  renderGuide();
});
function clearDraft() {
  guideGeneration++;
  questionIndex=0;
  guide.hidden=true;
  renderGuide();
  memoryForm.elements.memoryTitle.value='';
  memoryForm.elements.recollection.value='';
  memoryForm.elements.year.value='';
  memoryForm.elements.bodyLanguage.value=lang;
}
memoryArchive.addEventListener('change',()=>{
  clearDraft();
  resetSearch();
  cancelExport();
  loadTimeline().catch(error=>{status.textContent=error.message;});
});
searchForm.addEventListener('submit',event=>{
  event.preventDefault();
  const {q,fromYear,toYear,undated,language,question}=searchForm.elements;
  const filters={};
  if(q.value.trim()) filters.q=q.value.trim();
  if(language.value) filters.language=language.value;
  if(question.value) filters.hasQuestion=question.value==='guided';
  if(undated.checked) filters.years='unknown';
  else if(fromYear.value || toYear.value) {
    if(fromYear.valueAsNumber>toYear.valueAsNumber) {
      status.textContent=lang==='de'?'Das Endjahr muss gleich oder später als das Anfangsjahr sein.':'The end year must be the same as or later than the start year.';
      toYear.focus();
      return;
    }
    filters.years={};
    if(fromYear.value) filters.years.from=fromYear.valueAsNumber;
    if(toYear.value) filters.years.to=toYear.valueAsNumber;
  }
  appliedSearch=Object.keys(filters).length?filters:null;
  clearSearchButton.hidden=!appliedSearch;
  status.textContent='';
  loadTimeline().catch(error=>{status.textContent=error.message;});
});
clearSearchButton.addEventListener('click',()=>{
  resetSearch();
  status.textContent='';
  searchForm.elements.q.focus();
  loadTimeline().catch(error=>{status.textContent=error.message;});
});
moreMemories.addEventListener('click',()=>loadTimeline(true).catch(error=>{status.textContent=error.message;}));
async function refresh(preferred) {
  const self = await api('me');
  select.replaceChildren(...self.workspaces.map(w=>new Option(w.name,w.id)));
  if (preferred) select.value=preferred;
  await refreshArchives();
}
function handle(form, operation) {
  form.addEventListener('submit',async e=>{
    e.preventDefault(); const btn=e.submitter ?? form.querySelector('button:not([type=button])'); btn.disabled=true;
    try { const message=await operation(); status.textContent=message || (lang==='de'?'Gespeichert.':'Saved.'); }
    catch(err){status.textContent=err.message;} finally {btn.disabled=false;}
  });
}
handle(ws,async()=>{const w=await api('workspaces',{name:ws.elements.name.value});ws.reset();await refresh(w.id);});
handle(archive,async()=>{
  await api('workspaces/'+select.value+'/archives',{title:archive.elements.title.value,
    person:{displayName:archive.elements.person.value,lifeStatus:'living'}});
  archive.elements.title.value='';archive.elements.person.value='';await refreshArchives();
});
handle(memoryForm,async()=>{
  const w=select.value, id=memoryArchive.value, fields=memoryForm.elements;
  const year=fields.year.value?String(fields.year.valueAsNumber).padStart(4,'0'):null;
  const input={title:fields.memoryTitle.value, datePrecision:year?'year':'unknown',
    perspective:{body:fields.recollection.value,language:fields.bodyLanguage.value}};
  if(!guide.hidden) input.perspective.questionPromptId=questions[questionIndex].id;
  if(year) {input.occurredStart=year+'-01-01';input.occurredEnd=year+'-12-31';}
  await api('workspaces/'+w+'/archives/'+id+'/memories',input);
  if(w===select.value && id===memoryArchive.value) {clearDraft();await loadTimeline();}
  return lang==='de'?'Erinnerung gespeichert.':'Memory saved.';
});
select.addEventListener('change',()=>{
  clearDraft();
  resetSearch();
  lastUpload=undefined;
  checkUpload.disabled=true;
  status.textContent='';
  refreshArchives().catch(e=>{status.textContent=e.message;});
});
function validationMessage(result) {
  const messages={
    pcm_match:['WAV-Struktur bestätigt. Die Datei bleibt in Quarantäne.','WAV structure confirmed. The file remains in quarantine.'],
    unsupported:['Dateiformat nicht unterstützt. Die Datei bleibt in Quarantäne.','Unsupported file format. The file remains in quarantine.'],
    pending:['In Quarantäne gespeichert. Noch kein Prüfergebnis.','Stored in quarantine. No validation result yet.']
  };
  return messages[result.validation || 'pending'][lang==='de'?0:1];
}
checkUpload.addEventListener('click',async()=>{
  const path=lastUpload;
  if(!path) return;
  try {
    const result=await api(path);
    if(path===lastUpload) status.textContent=validationMessage(result);
  } catch(err){if(path===lastUpload) status.textContent=err.message;}
});
function hex(bytes) {
  return Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('');
}
async function digestHex(bytes) {
  return hex(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)));
}
handle(upload,async()=>{
  const file=upload.elements.file.files[0], w=select.value, a=upload.elements.destination.value;
  if (!file || file.size<1 || file.size>1048576) throw new Error(lang==='de'?'Bitte eine Datei von 1 Byte bis 1 MiB wählen.':'Choose a file between 1 byte and 1 MiB.');
  const sha256=await digestHex(await file.arrayBuffer());
  const root='workspaces/'+w, request={filename:file.name,byteSize:file.size,mime:file.type||'application/octet-stream',sha256};
  // Only opaque retry tokens survive a tab reload. Reselecting the same file resumes intake.
  const salt=sessionStorage.getItem('upload-salt') || crypto.randomUUID();
  sessionStorage.setItem('upload-salt',salt);
  const marker='upload-'+await digestHex(new TextEncoder().encode(JSON.stringify([salt,w,a,request])));
  const admission=root+'/archives/'+a+'/uploads';
  let key=sessionStorage.getItem(marker) || crypto.randomUUID();
  sessionStorage.setItem(marker,key);
  let session=await api(admission,request,'POST',key);
  if(['expired','cancelled'].includes(session.state)) {
    key=crypto.randomUUID();
    sessionStorage.setItem(marker,key);
    session=await api(admission,request,'POST',key);
  }
  const path=root+'/uploads/'+session.id;
  if(session.state==='reserved') await api(path+'/parts/1',file,'PUT');
  const result=await api(path+'/complete',{partManifest:[1],sha256});
  sessionStorage.removeItem(marker);
  upload.elements.file.value='';
  lastUpload=path;
  checkUpload.disabled=false;
  return validationMessage(result);
});
// Translate labels in place so unsaved synthetic input stays only in this page.
document.querySelector('nav').addEventListener('click',async e=>{
  const link=e.target.closest('a[lang]');
  if(!link || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  try {
    const response=await fetch(link.href);
    const translated=new DOMParser().parseFromString(await response.text(),'text/html');
    if(!translated.querySelector('#new-workspace')) {location.assign(link.href);return;}
    for (const selector of ['h1','main > p:first-of-type','h2','button:not(#timeline button)','label','legend','#perspective-filters option','#guide-note','#memory-note','#timeline-empty','#export-note','#export-checksum']) {
      const current=document.querySelectorAll(selector), next=translated.querySelectorAll(selector);
      current.forEach((element,i)=>{element.firstChild.nodeValue=next[i].firstChild.nodeValue;});
    }
    lang=translated.documentElement.lang;
    renderGuide();
    document.documentElement.lang=lang;
    document.title=translated.title;
    status.textContent='';
    history.replaceState(null,'',link.href);
    await loadTimeline();
  } catch {status.textContent=lang==='de'?'Sprachwechsel fehlgeschlagen':'Language change failed';}
});
refresh().catch(e=>{status.textContent=e.message;});
