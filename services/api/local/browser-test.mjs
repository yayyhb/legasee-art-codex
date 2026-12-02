import { chromium } from 'playwright-core';
import { existsSync } from 'node:fs';
import path from 'node:path';

// Credentials enter and the two synthetic sessions leave only through anonymous pipes.
// Never print a Playwright trace: its URLs may contain a one-time authorization code.
let input='';
for await (const chunk of process.stdin) input+=chunk;
const {origin,issuer,users}=JSON.parse(input);
const allowed=new Set([origin,new URL(issuer).origin]);
const executable=[path.join(process.env['ProgramFiles(x86)'],'Microsoft/Edge/Application/msedge.exe'),
  path.join(process.env.ProgramFiles,'Google/Chrome/Application/chrome.exe')].find(existsSync);
if(!executable) throw new Error('Local Edge or Chrome required for browser acceptance.');
const browser=await chromium.launch({executablePath:executable,headless:true,args:['--disable-background-networking']});
let step='initialization';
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
      await page.locator('#new-workspace').getByRole('textbox',{name:'Arbeitsbereich'}).fill('UI fixture');
      await page.getByRole('button',{name:'Arbeitsbereich anlegen'}).click();
      await page.waitForFunction(()=>document.querySelector('select')?.value);
      step='German archive form and English readback';
      await page.getByRole('textbox',{name:'Archivtitel'}).fill('UI archive');
      await page.getByRole('textbox',{name:'Name der Person'}).fill('UI subject');
      await page.getByRole('button',{name:'Archiv für eine lebende Person anlegen'}).click();
      await page.getByRole('listitem').filter({hasText:'UI archive'}).waitFor();
      await page.getByRole('textbox',{name:'Archivtitel'}).fill('Unsaved fixture');
      await page.getByRole('link',{name:'English',exact:true}).click();
      await page.getByRole('heading',{name:'My archives'}).waitFor();
      if(await page.getByRole('textbox',{name:'Archive title'}).inputValue()!=='Unsaved fixture') throw new Error();
      await page.getByRole('listitem').filter({hasText:'UI archive'}).waitFor();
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
