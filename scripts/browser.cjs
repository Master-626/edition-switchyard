/**
 * Browser-only QA for a fresh Harbor handbook demo. See browser.md.
 * No route interception, mocks or database calls. ZIPs are downloaded through the UI.
 */
const {chromium}=require('playwright-core'),fs=require('fs'),path=require('path'),assert=require('node:assert/strict'),crypto=require('crypto');
const [url,out,fixtures]=process.argv.slice(2);
if(!url||!out||!fixtures)throw Error('Usage: node scripts/browser.cjs LOOPBACK_URL NEW_EVIDENCE_DIR DEMO_FIXTURES');
if(!['127.0.0.1','localhost','[::1]'].includes(new URL(url).hostname))throw Error('A local demo workspace is required.');
const origin=new URL(url).origin,record=process.env.RECORD_VIDEO==='1',viewport={width:1440,height:900};
fs.mkdirSync(out,{recursive:true});if(fs.existsSync(path.join(out,'e2e.json')))throw Error('Use a fresh evidence directory.');
const fixture=n=>path.resolve(fixtures,n);
for(const n of ['old.zip','new.zip','corrected.zip','contract.json'])if(!fs.existsSync(fixture(n)))throw Error('Missing demo fixture '+n);
const sha=x=>crypto.createHash('sha256').update(x).digest('hex');
(async()=>{const browser=await chromium.launch(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{});
const c=await browser.newContext({viewport,deviceScaleFactor:1,reducedMotion:record?'no-preference':'reduce',...(record?{recordVideo:{dir:out,size:viewport}}:{})});
let p;const t0=performance.now()/1000,scenes=[],shots=[],exceptions=[],external=[],exports=[];
const time=()=>+(performance.now()/1000-t0).toFixed(3);
try{
 p=await c.newPage();p.setDefaultTimeout(6500);p.on('pageerror',e=>exceptions.push(e.message));p.on('request',r=>{if(new URL(r.url()).origin!==origin)external.push(r.url());});
 const q=s=>p.locator(s),hold=t=>p.waitForTimeout(record?Math.round(t*1.32):100);
 const scene=(title,caption)=>{scenes.push({start:scenes.length?time():0,title,caption});console.log(title);};
 const click=async s=>{await (typeof s==='string'?q(s):s).click();await hold(600);};
 const snap=async name=>{await hold(1350);await p.screenshot({path:path.join(out,name+'.png')});shots.push({name,at:time(),text:await q('body').innerText()});};
 const list=async filter=>{await q('#status').selectOption(filter);await hold(450);return q('.check').count();};
 const choose=async id=>{await click(q('.check[data-id="'+id+'"]'));return q('#check-proof').innerText();};
 const pick=async id=>{await choose(id);await q('#toggle-edit').check();await hold(900);};
 const download=async s=>{const [d]=await Promise.all([p.waitForEvent('download'),q(s).click()]);return {name:d.suggestedFilename(),bytes:fs.readFileSync(await d.path())};};
 const build=async name=>{await click('#tab-release');await q('#export-name').fill(name);await hold(900);await click('#export');await q('#post-checks').waitFor();await q('#download-zip').waitFor();const zip=await download('#download-zip'),report=await download('#download-report'),parsed=JSON.parse(report.bytes.toString('utf8'));
   assert(zip.bytes.subarray(0,2).equals(Buffer.from('PK')));assert.equal(parsed.protocol,'edition-switchyard/export-v1');assert.equal(parsed.selected.length,name==='one-switch'?1:2);assert(JSON.stringify(parsed.receipt).includes(sha(zip.bytes)),'Downloaded ZIP hash missing from receipt');exports.push({name,zip:{filename:zip.name,sha256:sha(zip.bytes),size:zip.bytes.length},report:{filename:report.name,sha256:sha(report.bytes),size:report.bytes.length,proof:parsed}});
   return {name:'reviewed-candidate.zip',mimeType:'application/zip',buffer:zip.bytes};};
 const reopen=async candidate=>{await click('#new-audit');await q('#zip-old').setInputFiles(fixture('old.zip'));await q('#zip-new').setInputFiles(candidate);await q('#contract-file').setInputFiles(fixture('contract.json'));await hold(1000);await click('#open-files');await q('#open-files').waitFor({state:'hidden'});await click('#tab-proof');};
 scene('Open the release proof','Compare two original offline documentation ZIPs against seven expected reader journeys and alternate-language declarations.');
 await p.goto(url,{waitUntil:'networkidle'});await q('#tab-proof').waitFor();await hold(1500);assert.equal(await list('errors'),4);
 // Real keyboard regression: enter a non-current check, keep its focus, then Tab forward.
 const tabCheck=async(id)=>{for(let n=0;n<55;n++){if(await p.evaluate(id=>document.activeElement?.matches('.check')&&document.activeElement.dataset.id===id,id))return;await p.keyboard.press('Tab');}throw Error('Cannot tab to '+id);};
 await tabCheck('switch-edition');await p.keyboard.press('Enter');await p.waitForFunction(()=>document.activeElement?.matches('.check[data-id="switch-edition"]'));
 await tabCheck('switch-language');await p.keyboard.press('Enter');
 await p.waitForFunction(()=>document.activeElement?.matches('.check[data-id="switch-language"]')&&/Switch language/i.test(document.querySelector('#check-proof').innerText),{},{timeout:3500});
 const focusAfterEnter=await p.evaluate(()=>document.activeElement.dataset.id);await p.keyboard.press('Tab');
 const focusAfterTab=await p.evaluate(()=>({tag:document.activeElement.tagName,id:document.activeElement.id,checkId:document.activeElement.dataset.id||null,notFirst:document.activeElement!==document.querySelector('.check')}));
 assert.equal(focusAfterEnter,'switch-language');assert(focusAfterTab.notFirst&&focusAfterTab.tag!=='BODY','Tab jumped back to the start of the check list');
 const keyboardRegression={from:'switch-edition',focusAfterEnter,focusAfterTab};
 scene('Inspect a misrouted switch','The page opens, but the French version switch lands on the English installation guide. Trace the intended and actual destination.');
 const journey=await choose('switch-edition');assert(/fr20\.install|fr\/2\.0\/setup/.test(journey));assert(/en20\.install|en\/2\.0\/setup/.test(journey));await snap('journey');
 scene('Locate the mismatching segment','Read the trace in order: edition, language, topic and section. Language is the mismatch, even after the motion stops.');
 const trace=q('#journey-trace');await click(trace.locator('summary'));await hold(1150);if(await q('#replay-trace').isVisible())await click('#replay-trace');
 await trace.locator('.trace-step[data-segment="language"][data-state="mismatch"]').waitFor();await hold(1050);await snap('trace');await click(trace.locator('summary'));await q('#toggle-edit').check();await hold(1250);
 scene('Inspect the section anchor','The same-edition English link reaches a real page but asks for binaries instead of packages. Leave it unselected for the first patch.');
 const anchor=await choose('switch-language');assert(anchor.includes('binaries')&&anchor.includes('packages'));await snap('anchor');
 scene('Recognize a permitted fallback','There is no French authentication page in the new edition. The contract explicitly permits that edition’s French homepage.');
 assert.equal(await list('permitted_fallback'),1);await choose('auth-home-fallback');await snap('fallback');
 scene('Build a one-link candidate','Export only the selected version-switch href. Download the actual new ZIP and JSON report; unaffected faults must remain visible.');
 const one=await build('one-switch');await snap('patch');
 scene('Reopen the downloaded ZIP','Use the downloaded bytes as the next candidate. Three issues remain, proving that an unchecked change was not silently applied.');
 await reopen(one);assert.equal(await list('errors'),3);await hold(1500);await pick('switch-language');
 scene('Inspect an alternate declaration','The English alternate still points into version 2.0 instead of 1.4. Fix its href without adding a missing switcher.');
 const alternate=await choose('head-lts-en');assert(/en14\.install|en\/1\.4\/install/.test(alternate)&&/en20\.install|en\/2\.0\/setup/.test(alternate));await snap('alternate');await q('#toggle-edit').check();await hold(1000);
 scene('Separate edits from missing markup','Repair the remaining two hrefs, then re-import that ZIP. A missing return switcher cannot be repaired by changing a URL.');
 const hrefs=await build('hrefs-only');await reopen(hrefs);assert.equal(await list('errors'),1);await choose('return-to-lts');await snap('remaining');
 scene('Recheck the corrected release','Import the independently corrected archive. All seven checks are now acceptable, including the explicitly permitted home fallback.');
 await reopen(fixture('corrected.zip'));assert.equal(await list('all'),7);assert.equal(await list('errors'),0);assert.equal(await list('exact'),6);assert.equal(await list('permitted_fallback'),1);await list('all');
 await choose('switch-edition');await hold(1250);await snap('recheck');await hold(1600);
 assert.equal(exceptions.length,0);assert.equal(external.length,0);
 fs.writeFileSync(path.join(out,'chapters.json'),JSON.stringify({scenes,end:time()},null,2));
 fs.writeFileSync(path.join(out,'e2e.json'),JSON.stringify({result:'passed',browser:browser.version(),viewport,shots,exports,keyboardRegression,exceptions,external},null,2));
 console.log('PASS: documented fallback; re-imported workbench failure counts 4 → 3 → 1 → 0; real ZIPs downloaded and re-imported.');
}catch(e){if(p){await p.screenshot({path:path.join(out,'failure.png')}).catch(()=>{});fs.writeFileSync(path.join(out,'failure.txt'),await p.locator('body').innerText().catch(()=>''));}throw e;}
finally{await c.close();if(record&&p)console.log('Raw video:',await p.video().path());await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});





