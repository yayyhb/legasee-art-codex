import { launchLocalBrowser, checkOfflineTextPages } from './offline-text-test.mjs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

// Credentials enter and the two synthetic sessions leave only through anonymous pipes.
// Never print a Playwright trace: its URLs may contain a one-time authorization code.
let input='';
for await (const chunk of process.stdin) input+=chunk;
const {origin,issuer,users,custody,exportDir,python,workspaceLabel='UI fixture'}=JSON.parse(input);
const archiveLabel=custody?workspaceLabel+' archive':'UI archive';
const allowed=new Set([origin,new URL(issuer).origin]);
const browser=await launchLocalBrowser();
let step='initialization';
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
      await page.keyboard.press('Enter');
      await page.getByRole('status').filter({hasText:'Verbindung unterbrochen'}).waitFor();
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
      await page.getByRole('button',{name:'In Quarantäne hochladen'}).press('Enter');
      await page.getByRole('status').filter({hasText:'In Quarantäne gespeichert'}).waitFor();
      if(sessionsUsed.length!==2 || sessionsUsed[0]!==sessionsUsed[1]) throw new Error();
      if(custody!=='pending'){
        step='German confined WAV verdict';
        await waitForVerdict(page,'Letzten Upload prüfen','WAV-Struktur bestätigt');
      }
      if(!custody){
        step='German memory draft and language switch';
        await page.getByLabel('Archiv für die Erinnerung').selectOption({label:archiveLabel});
        await page.getByLabel('Titel der Erinnerung').fill('Sommer <1984>');
        await page.getByLabel('Ungefähres Jahr (optional)').fill('1984');
        await page.getByLabel('Meine Schilderung').fill('Ein synthetischer Text.');
        await page.getByRole('textbox',{name:'Archivtitel'}).fill('Unsaved fixture');
        await page.getByRole('link',{name:'English',exact:true}).click();
        await page.getByRole('heading',{name:'My archives'}).waitFor();
        if(await page.getByRole('textbox',{name:'Archive title'}).inputValue()!=='Unsaved fixture') throw new Error();
        if(await page.getByLabel('My recollection').inputValue()!=='Ein synthetischer Text.' ||
           await page.getByLabel('Language of recollection').inputValue()!=='de') throw new Error();
        step='English keyboard memory submission and timeline';
        await page.getByRole('button',{name:'Save memory'}).focus();
        await page.keyboard.press('Enter');
        await page.getByRole('status').filter({hasText:'Memory saved.'}).waitFor();
        await page.getByRole('region',{name:'Timeline'}).getByRole('listitem').filter({hasText:'Sommer <1984> · around 1984 · By me'}).waitFor();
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
        const verifier=fileURLToPath(new URL('../../../tools/test_text_export.py',import.meta.url));
        execFileSync(python,['-I','-B',verifier,exportDir],{stdio:'ignore',timeout:15000});
        await checkOfflineTextPages(browser,exportDir);
        await page.getByRole('link',{name:'English',exact:true}).click();
        await page.getByRole('heading',{name:'Timeline'}).waitFor();
        await page.getByLabel('Synthetic file (up to 1 MiB)').setInputFiles({
          name:'second.txt',mimeType:'text/plain',buffer:Buffer.from('second fixture')});
        await page.getByRole('button',{name:'Upload to quarantine'}).press('Enter');
        await page.getByRole('status').filter({hasText:'Stored in quarantine'}).waitFor();
        step='English unsupported format verdict';
        await waitForVerdict(page,'Check last upload','Unsupported file format');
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
} catch {
  console.error('Browser acceptance failed at '+step);
  process.exitCode=1;
} finally { await browser.close(); }
