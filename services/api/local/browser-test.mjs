import { launchLocalBrowser, checkOfflineTextPages } from './offline-text-test.mjs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

// Credentials enter and the two synthetic sessions leave only through anonymous pipes.
// Never print a Playwright trace: its URLs may contain a one-time authorization code.
let input='';
for await (const chunk of process.stdin) input+=chunk;
const {origin,issuer,users,custody,textOnly=false,exportDir,python,workspaceLabel='UI fixture'}=JSON.parse(input);
const archiveLabel=custody?workspaceLabel+' archive':'UI archive';
const allowed=new Set([origin,new URL(issuer).origin]);
const browser=await launchLocalBrowser();
let step='initialization';
let lastApiStatus=0;
async function waitForVerdict(page,button,text) {
  const end=Date.now()+(custody?180000:45000);
  do {
    await page.getByRole('button',{name:button}).press('Enter');
    try {await page.getByRole('status').filter({hasText:text}).waitFor({timeout:400});return;}
    catch { /* The lease may still be running. */ }
  } while(Date.now()<end);
  throw new Error('Missing structural verdict');
}
try {
  const sessions=[];
  for(const [index,[username,,password]] of users.entries()){
    const ctx=await browser.newContext({locale:index===0?'de-DE':'en-US'});
    await ctx.route('**/*',r=>allowed.has(new URL(r.request().url()).origin)?r.continue():r.abort());
    const page=await ctx.newPage();
    page.on('response',response=>{
      if(new URL(response.url()).pathname.startsWith('/client/api/')) lastApiStatus=response.status();
    });
    page.setDefaultTimeout(15000);
    step='sign-in link';
    await page.goto(origin+'/client/?lang='+(index===0?'de':'en'));
    await page.getByRole('link',{name:index===0?'Anmelden':'Sign in',exact:true}).focus();
    await page.keyboard.press('Enter');
    step='issuer form';
    await page.locator('#username').fill(username);
    await page.locator('#password').fill(password);
    await page.locator('#password').press('Enter');
    step='OIDC callback and application session';
    await page.locator('#new-workspace').waitFor();
    if(index===0){
      step='German workspace form';
      await page.locator('#new-workspace').getByRole('textbox',{name:'Arbeitsbereich'}).fill(workspaceLabel);
      await page.getByRole('button',{name:'Arbeitsbereich anlegen'}).click();
      await page.waitForFunction(label=>document.querySelector('#new-archive select')?.selectedOptions[0]?.text===label,workspaceLabel);
      step='German archive form and English readback';
      await page.getByRole('textbox',{name:'Archivtitel'}).fill(archiveLabel);
      await page.getByRole('textbox',{name:'Name der Person'}).fill('UI subject');
      await page.getByRole('button',{name:'Archiv für eine lebende Person anlegen'}).click();
      await page.getByRole('listitem').filter({hasText:archiveLabel}).waitFor();
      if(!textOnly){
        step='German file intake and keyboard submission';
        await page.getByLabel('Zielarchiv').selectOption({label:archiveLabel});
        const source={name:'fixture.wav',mimeType:'audio/wav',
          buffer:Buffer.from('524946462600000057415645666d74201000000001000100401f0000803e00000200100064617461020000000000','hex')};
        const sessionsUsed=[];
        page.on('request',req=>{
          const path=new URL(req.url()).pathname;
          if(path.endsWith('/complete')) sessionsUsed.push(path);
        });
        await page.route('**/uploads/*/complete',route=>route.abort(),{times:1});
        await page.getByLabel('Synthetische Datei (bis 1 MiB)').setInputFiles(source);
        await page.getByRole('button',{name:'In Quarantäne hochladen'}).focus();
        step='Interrupted upload notification';
        await page.keyboard.press('Enter');
        await page.getByRole('status').filter({hasText:'Verbindung unterbrochen'}).waitFor();
        step='Reload after interrupted upload';
        await page.reload();
        if(custody){
          const workspaces=page.locator('#new-archive select');
          await page.waitForFunction(()=>document.querySelector('#new-archive select')?.value);
          if(await workspaces.locator('option:checked').textContent()!==workspaceLabel){
            await workspaces.selectOption({label:workspaceLabel});
          }
        }
        await page.getByLabel('Zielarchiv').selectOption({label:archiveLabel});
        await page.getByLabel('Synthetische Datei (bis 1 MiB)').setInputFiles(source);
        step='Resume interrupted upload';
        await page.getByRole('button',{name:'In Quarantäne hochladen'}).press('Enter');
        await page.getByRole('status').filter({hasText:'In Quarantäne gespeichert'}).waitFor();
        step='Reused upload session';
        if(sessionsUsed.length!==2 || sessionsUsed[0]!==sessionsUsed[1]) throw new Error();
        if(custody!=='pending'){
          step='German confined WAV verdict';
          await waitForVerdict(page,'Letzten Upload prüfen','WAV-Struktur bestätigt');
        }
      }
      if(!custody){
        step='German memory draft and language switch';
        await page.getByLabel('Archiv für die Erinnerung').selectOption({label:archiveLabel});
        await page.getByLabel('Titel der Erinnerung').fill('Sommer <1984>');
        await page.getByLabel('Ungefähres Jahr (optional)').fill('1984');
        await page.getByLabel('Meine Schilderung').fill('Ein synthetischer Text.');
        step='Optional life questions, keyboard skip and pause';
        const show=page.getByRole('button',{name:'Lebensfrage anzeigen'});
        await page.route('**/question-prompts',route=>route.abort(),{times:1});
        await show.press('Enter');
        await page.getByRole('status').filter({hasText:'Verbindung unterbrochen'}).waitFor();
        await show.press('Enter');
        await page.getByText('An welchen Ort aus deiner Kindheit erinnerst du dich?',{exact:true}).waitFor();
        let guideRequests=0;
        const countGuideRequest=()=>guideRequests++;
        page.on('request',countGuideRequest);
        await page.getByRole('button',{name:'Frage überspringen'}).press('Enter');
        const musicDe='Welche Musik erinnert dich an einen bestimmten Moment?';
        const musicEn='What music reminds you of a particular moment?';
        await page.getByText(musicDe,{exact:true}).waitFor();
        await page.getByRole('button',{name:'Lebensfragen pausieren'}).press('Enter');
        if(await show.getAttribute('aria-expanded')!=='false' || await page.locator('#guide').isVisible()) throw new Error();
        await show.press('Enter');
        await page.getByText(musicDe,{exact:true}).waitFor();
        page.off('request',countGuideRequest);
        if(guideRequests) throw new Error();
        await page.getByRole('textbox',{name:'Archivtitel'}).fill('Unsaved fixture');
        await page.getByRole('link',{name:'English',exact:true}).click();
        await page.getByRole('heading',{name:'My archives'}).waitFor();
        await page.getByText(musicEn,{exact:true}).waitFor();
        if(await page.getByRole('textbox',{name:'Archive title'}).inputValue()!=='Unsaved fixture') throw new Error();
        if(await page.getByLabel('My recollection').inputValue()!=='Ein synthetischer Text.' ||
           await page.getByLabel('Language of recollection').inputValue()!=='de') throw new Error();
        step='English keyboard memory submission and timeline';
        await page.getByRole('button',{name:'Save memory'}).focus();
        await page.keyboard.press('Enter');
        await page.getByRole('status').filter({hasText:'Memory saved.'}).waitFor();
        await page.getByRole('region',{name:'Timeline'}).getByRole('listitem').filter({hasText:'Sommer <1984> · around 1984 · By me'}).waitFor();
        await page.locator('#timeline').getByText(musicEn,{exact:true}).waitFor();
        step='English explicit keyboard read';
        const open=page.getByRole('button',{name:'Read recollection · Sommer <1984>'});
        if(await open.getAttribute('aria-expanded')!=='false' ||
           (await page.locator('#timeline').textContent()).includes('Ein synthetischer Text.')) throw new Error();
        await open.focus();
        await page.keyboard.press('Enter');
        await page.locator('#timeline p[lang="de"]').filter({hasText:'Ein synthetischer Text.'}).waitFor();
        const close=page.getByRole('button',{name:'Close recollection · Sommer <1984>'});
        if(await close.getAttribute('aria-expanded')!=='true') throw new Error();
        step='English keyboard title search';
        const englishSearch=page.getByRole('searchbox',{name:'Search memory titles'});
        await englishSearch.fill('synthetischer');
        const [request]=await Promise.all([page.waitForRequest(req=>new URL(req.url()).pathname.endsWith('/search')),
          englishSearch.press('Enter')]);
        if(request.method()!=='POST' || new URL(request.url()).search || request.postDataJSON().q!=='synthetischer') throw new Error();
        await page.getByText('No matching titles for “synthetischer”.',{exact:true}).waitFor();
        if(await page.locator('#timeline li').count()!==0) throw new Error();
        await page.getByRole('link',{name:'Deutsch',exact:true}).click();
        await page.getByText('Keine passenden Titel für „synthetischer“.',{exact:true}).waitFor();
        step='German title search and keyboard reset';
        const germanSearch=page.getByRole('searchbox',{name:'Erinnerungstitel durchsuchen'});
        await germanSearch.fill('OMMER');
        await germanSearch.press('Enter');
        await page.getByText('1 Treffer für „OMMER“ angezeigt.',{exact:true}).waitFor();
        await page.getByRole('button',{name:'Alle Erinnerungen anzeigen'}).press('Enter');
        if(await germanSearch.inputValue() || !await germanSearch.evaluate(el=>el===document.activeElement)) throw new Error();
        await page.getByRole('region',{name:'Zeitleiste'}).getByRole('listitem').filter({hasText:'etwa 1984 · Von mir'}).waitFor();
        step='German reopen and close';
        const germanOpen=page.getByRole('button',{name:'Schilderung lesen · Sommer <1984>'});
        await germanOpen.press('Enter');
        await page.getByRole('button',{name:'Schilderung schließen · Sommer <1984>'}).press('Enter');
        if(await page.locator('#timeline').textContent().then(t=>t.includes('Ein synthetischer Text.'))) throw new Error();
        step='Archive export while filtering the timeline';
        const zipButton=page.getByRole('button',{name:'Eigene Texte als ZIP herunterladen'});
        const pendingZip=Promise.withResolvers();
        await page.route('**/exports/self-authored-text.zip',route=>pendingZip.resolve(route),{times:1});
        await zipButton.press('Enter');
        const zipRoute=await pendingZip.promise;
        await germanSearch.fill('unbekannter Titel');
        await germanSearch.press('Enter');
        await page.getByText('Keine passenden Titel für „unbekannter Titel“.',{exact:true}).waitFor();
        if(!await zipButton.isDisabled()) throw new Error();
        step='German ZIP download and disconnected viewer';
        const [download]=await Promise.all([page.waitForEvent('download'),zipRoute.continue()]);
        if(download.suggestedFilename()!=='legasee-texts.zip') throw new Error();
        await download.saveAs(path.join(exportDir,'browser.zip'));
        const checksumLink=page.getByRole('link',{name:'Prüfsumme für diesen Download speichern'});
        const [checksum]=await Promise.all([page.waitForEvent('download'),checksumLink.press('Enter')]);
        if(checksum.suggestedFilename()!=='legasee-texts.zip.sha256') throw new Error();
        await checksum.saveAs(path.join(exportDir,'browser.sha256'));
        const verifier=fileURLToPath(new URL('../../../tools/test_text_export.py',import.meta.url));
        execFileSync(python,['-I','-B',verifier,exportDir,'--checksum'],{stdio:'ignore',timeout:15000});
        await checkOfflineTextPages(browser,exportDir);
        step='Damaged download and stale checksum link';
        let unexpectedDownload=false;
        const recordDownload=()=>{unexpectedDownload=true;};
        page.on('download',recordDownload);
        for(const headers of [{},{'content-digest':'sha-256=:'+'A'.repeat(43)+'=:'}]) {
          await page.route('**/exports/self-authored-text.zip',route=>route.fulfill({
            status:200,contentType:'application/zip',headers,body:'synthetic damaged transfer'
          }),{times:1});
          await zipButton.press('Enter');
          await page.getByRole('status').filter({hasText:'ZIP-Prüfsumme konnte nicht bestätigt werden'}).waitFor();
          if(await page.locator('#export-checksum').isVisible() || unexpectedDownload) throw new Error();
        }
        page.off('download',recordDownload);
        step='Saving a free memory while questions are paused';
        await show.press('Enter');
        await page.getByRole('button',{name:'Lebensfragen pausieren'}).press('Enter');
        await page.getByLabel('Titel der Erinnerung').fill('Freie Erinnerung');
        await page.getByLabel('Meine Schilderung').fill('A free recollection.');
        await page.getByLabel('Sprache der Schilderung').selectOption('en');
        const [saved]=await Promise.all([page.waitForResponse(r=>new URL(r.url()).pathname.endsWith('/memories')),
          page.getByRole('button',{name:'Erinnerung speichern'}).press('Enter')]);
        if(saved.status()!==201 || (await saved.json()).perspective.questionPrompt) throw new Error();
        await page.getByRole('status').filter({hasText:'Erinnerung gespeichert.'}).waitFor();
        step='Free recollections by language, keyboard and translated filters';
        await germanSearch.fill('');
        const textLanguage=page.getByRole('combobox',{name:'Textsprache'});
        const questionFilter=page.getByRole('combobox',{name:'Lebensfrage'});
        await textLanguage.press('End');
        await questionFilter.press('End');
        const [filterRequest]=await Promise.all([page.waitForRequest(req=>new URL(req.url()).pathname.endsWith('/search')),
          page.getByRole('button',{name:'Suchen',exact:true}).press('Enter')]);
        const filters=filterRequest.postDataJSON();
        if(filterRequest.method()!=='POST' || new URL(filterRequest.url()).search ||
           filters.language!=='en' || filters.hasQuestion!==false) throw new Error();
        await page.getByText('1 Treffer angezeigt (Englisch, Ohne Lebensfrage).',{exact:true}).waitFor();
        await page.locator('#timeline li').filter({hasText:'Freie Erinnerung'}).waitFor();
        await page.getByRole('link',{name:'English',exact:true}).press('Enter');
        await page.getByText('1 match shown (English, Without a life question).',{exact:true}).waitFor();
        const englishQuestion=page.getByRole('combobox',{name:'Life question'});
        if(await englishQuestion.inputValue()!=='free' || await page.getByLabel('Text language').inputValue()!=='en') throw new Error();
        await englishQuestion.press('ArrowUp');
        await englishSearch.press('Enter');
        await page.getByText('No matching memories (English, With a life question).',{exact:true}).waitFor();
        if(await page.locator('#timeline li').count()) throw new Error();
        await page.getByLabel('Text language').press('ArrowUp');
        await englishSearch.press('Enter');
        await page.getByText('1 match shown (German, With a life question).',{exact:true}).waitFor();
        await page.locator('#timeline').getByText(musicEn,{exact:true}).waitFor();
        await page.getByRole('button',{name:'Show all memories'}).press('Enter');
        await page.locator('#timeline li').nth(1).waitFor();
        if(await englishQuestion.inputValue() || await page.getByLabel('Text language').inputValue()) throw new Error();
        await page.getByRole('link',{name:'Deutsch',exact:true}).press('Enter');
        await textLanguage.waitFor();
        step='Year range search and keyboard validation';
        await page.getByLabel('Von Jahr').fill('1985');
        const through=page.getByLabel('Bis Jahr');
        await through.fill('1984');
        await through.press('Enter');
        await page.getByRole('status').filter({hasText:'Das Endjahr'}).waitFor();
        if(!await through.evaluate(el=>el===document.activeElement)) throw new Error();
        await page.getByLabel('Von Jahr').fill('1984');
        const [yearRequest]=await Promise.all([page.waitForRequest(req=>new URL(req.url()).pathname.endsWith('/search')),
          through.press('Enter')]);
        const submitted=yearRequest.postDataJSON();
        if(new URL(yearRequest.url()).search || yearRequest.method()!=='POST' || 'q' in submitted ||
           submitted.years.from!==1984 || submitted.years.to!==1984) throw new Error();
        await page.getByText('1 Treffer angezeigt (1984).',{exact:true}).waitFor();
        await page.locator('#timeline li').filter({hasText:'Sommer <1984>'}).waitFor();
        await page.getByRole('link',{name:'English',exact:true}).click();
        await page.getByRole('heading',{name:'Timeline'}).waitFor();
        await page.getByText('1 match shown (1984).',{exact:true}).waitFor();
        if(await page.getByLabel('Through year').inputValue()!=='1984') throw new Error();
        step='Unknown-year search and reset';
        const unknownYear=page.getByRole('checkbox',{name:'Only memories with an unknown year'});
        await unknownYear.press('Space');
        if(!await page.getByLabel('From year').isDisabled()) throw new Error();
        await page.getByRole('button',{name:'Search',exact:true}).press('Enter');
        await page.getByText('1 match shown (unknown year).',{exact:true}).waitFor();
        await page.locator('#timeline li').filter({hasText:'Freie Erinnerung'}).waitFor();
        if(await page.locator('#timeline li').count()!==1) throw new Error();
        await page.getByRole('button',{name:'Show all memories'}).press('Enter');
        await page.locator('#timeline li').filter({hasText:'Sommer <1984>'}).waitFor();
        if(await unknownYear.isChecked() || await page.getByLabel('From year').inputValue() ||
           !await page.getByLabel('Through year').isEnabled() || await page.locator('#timeline li').count()!==2) throw new Error();
        if(!textOnly){
          await page.getByLabel('Synthetic file (up to 1 MiB)').setInputFiles({
            name:'second.txt',mimeType:'text/plain',buffer:Buffer.from('second fixture')});
          await page.getByRole('button',{name:'Upload to quarantine'}).press('Enter');
          await page.getByRole('status').filter({hasText:'Stored in quarantine'}).waitFor();
          step='English unsupported format verdict';
          await waitForVerdict(page,'Check last upload','Unsupported file format');
        }
        step='English archive list after validation';
        await page.getByRole('listitem').filter({hasText:'UI archive'}).waitFor();
      }
    }
    const csrf=await page.locator('[name=csrf]').inputValue();
    const cookie=(await ctx.cookies(origin+'/client/')).find(c=>c.name.startsWith('legasee'));
    if(!cookie?.httpOnly) throw new Error();
    sessions.push({cookie:cookie.name+'='+cookie.value,csrf});
    await ctx.close();
  }
  process.stdout.write(JSON.stringify(sessions));
} catch (error) {
  const reason=error.name==='TimeoutError'?'timeout':'failure';
  console.error('Browser acceptance '+reason+' at '+step+' (last API status '+lastApiStatus+')');
  process.exitCode=1;
} finally { await browser.close(); }
