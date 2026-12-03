import { chromium } from 'playwright-core';
import { existsSync } from 'node:fs';
import path from 'node:path';

// Credentials enter and the two synthetic sessions leave only through anonymous pipes.
// Never print a Playwright trace: its URLs may contain a one-time authorization code.
let input='';
for await (const chunk of process.stdin) input+=chunk;
const {origin,issuer,users,custody,workspaceLabel='UI fixture'}=JSON.parse(input);
const archiveLabel=custody?workspaceLabel+' archive':'UI archive';
const allowed=new Set([origin,new URL(issuer).origin]);
const executable=[path.join(process.env['ProgramFiles(x86)'],'Microsoft/Edge/Application/msedge.exe'),
  path.join(process.env.ProgramFiles,'Google/Chrome/Application/chrome.exe')].find(existsSync);
if(!executable) throw new Error('Local Edge or Chrome required for browser acceptance.');
const browser=await chromium.launch({executablePath:executable,headless:true,args:['--disable-background-networking']});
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
        await page.getByRole('textbox',{name:'Archivtitel'}).fill('Unsaved fixture');
        await page.getByRole('link',{name:'English',exact:true}).click();
        await page.getByRole('heading',{name:'My archives'}).waitFor();
        if(await page.getByRole('textbox',{name:'Archive title'}).inputValue()!=='Unsaved fixture') throw new Error();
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
