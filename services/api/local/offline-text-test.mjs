import { chromium } from 'playwright-core';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

export function launchLocalBrowser() {
  const executablePath=[
    path.join(process.env['ProgramFiles(x86)'],'Microsoft/Edge/Application/msedge.exe'),
    path.join(process.env.ProgramFiles,'Google/Chrome/Application/chrome.exe')
  ].find(existsSync);
  if(!executablePath) throw new Error('Local Edge or Chrome required for browser acceptance.');
  return chromium.launch({executablePath,headless:true,args:['--disable-background-networking']});
}

export async function checkOfflineTextPages(browser, directory) {
  const offline=await browser.newContext({offline:true,javaScriptEnabled:false});
  try {
    const page=await offline.newPage();
    let remote=false;
    page.on('request',req=>{if(!req.url().startsWith('file:')) remote=true;});
    for(const location of ['index.html','rebuilt/index.html','restored/viewer/index.html']) {
      await page.goto(pathToFileURL(path.join(directory,location)).href);
      await page.getByRole('heading',{name:'Sommer <1984>',exact:true}).waitFor();
      await page.getByText('Ein synthetischer Text.',{exact:true}).waitFor();
      await page.getByText('Welche Musik erinnert dich an einen bestimmten Moment?',{exact:true}).waitFor();
      await page.getByText(/Ungefähres Jahr 1984.*Vom exportierenden Konto verfasst/).waitFor();
      await page.getByRole('link',{name:'English'}).press('Enter');
      await page.getByText(/Approximate year 1984.*Written by the exporting account/).waitFor();
      await page.getByText('What music reminds you of a particular moment?',{exact:true}).waitFor();
      await page.getByText('Ein synthetischer Text.',{exact:true}).waitFor();
      if(remote || await page.locator('.body').getAttribute('lang')!=='de') throw new Error('Offline text check failed');
    }
  } finally {await offline.close();}
}

if(process.argv[1] && path.resolve(process.argv[1])===fileURLToPath(import.meta.url)) {
  const browser=await launchLocalBrowser();
  try {
    await checkOfflineTextPages(browser,process.argv[2]);
    console.log('PASS offline browser, original, rebuilt and restored text selections');
  } finally {await browser.close();}
}
