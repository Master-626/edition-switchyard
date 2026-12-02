/**
 * A real-Chromium release acceptance probe. Run in a fresh Harbor demo.
 * LOCAL_URL EVIDENCE_DIR [before|after]. See scripts/browser.md.
 * The fallback test disables ONLY animations via Chrome's inspector stylesheet.
 * The keyboard flow uses only keyboard events after opening a fresh page.
 */
const {chromium}=require('playwright-core'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const [url,dir,mode='after']=process.argv.slice(2);
if(!url||!dir||!['before','after'].includes(mode)||!['127.0.0.1','localhost','[::1]'].includes(new URL(url).hostname))throw Error('Usage: node scripts/visual.cjs LOCAL_DEMO_URL EVIDENCE_DIR [before|after]');
fs.mkdirSync(dir,{recursive:true});
const json=(name,v)=>fs.writeFileSync(path.join(dir,name),JSON.stringify(v,null,2));
const pause=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{const b=await chromium.launch(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{});
const evidence={browser:b.version(),mode,views:{},motion:{},keyboard:null,exceptions:[]},artifacts=[];
async function page(w=1440,h=900,opts={}){
 const c=await b.newContext({viewport:{width:w,height:h},deviceScaleFactor:1,reducedMotion:'no-preference',...opts});const p=await c.newPage();
 p.on('pageerror',e=>evidence.exceptions.push(e.message));p.setDefaultTimeout(4500);await p.goto(url,{waitUntil:'networkidle'});await p.locator('#status').waitFor();return {p,c};}
async function screenshot(p,name){await p.screenshot({path:path.join(dir,name)});artifacts.push(name);}
async function start(p){await p.locator('#status').selectOption('errors');await p.locator('.check[data-id="switch-edition"]').click();await p.waitForTimeout(80);}
const dim=p=>p.evaluate(()=>({width:innerWidth,height:innerHeight,documentWidth:document.documentElement.scrollWidth,bodyWidth:document.body.scrollWidth}));
async function metrics(p){const v=await dim(p);assert(v.documentWidth<=v.width+1&&v.bodyWidth<=v.width+1,JSON.stringify(v));return v;}
async function focus(p){return p.evaluate(()=>{const a=document.activeElement,s=getComputedStyle(a);return {id:a.id,tag:a.tagName,text:(a.innerText||a.getAttribute('aria-label')||a.value||'').slice(0,64),dataId:a.dataset.id||null,visible:a.matches(':focus-visible'),outline:s.outlineStyle,outlineWidth:s.outlineWidth,outlineColor:s.outlineColor,selector:a.matches('#toggle-edit')?'#toggle-edit':null};});}
try{
 const {p,c}=await page();await start(p);evidence.views.desktop=await metrics(p);
 await screenshot(p,mode+'-desktop.png');evidence.views.desktop.hasTrace=!!await p.locator('#journey-trace').count();
 if(mode==='before'){await c.close();json('before.json',{...evidence,artifacts});return;}
 assert(evidence.views.desktop.hasTrace);await c.close();
 for(const [label,width,height] of [['phone',390,844],['narrow',320,680]]){
  const {p,c}=await page(width,height,{isMobile:true,hasTouch:true});await start(p);const v={proof:await metrics(p)};
  await p.evaluate(()=>scrollTo(0,0));await screenshot(p,label+'-overview.png');
  const t=p.locator('#journey-trace');await t.locator('summary').tap();await p.waitForTimeout(1200);
  await t.locator('.trace-step[data-state="mismatch"]').first().scrollIntoViewIfNeeded();v.trace=await metrics(p);v.mismatchVisible=await t.locator('.trace-step[data-state="mismatch"]').first().isVisible();assert(v.mismatchVisible);
  await screenshot(p,label+'-trace.png');await p.locator('#tab-release').tap();await p.getByRole('heading',{name:'Candidate edition',exact:true}).waitFor();v.release=await metrics(p);assert.match(await p.locator('h1').innerText(),/Candidate edition/i);
  await screenshot(p,label+'-candidate.png');evidence.views[label]=v;await c.close();
 }
 for(const label of ['normal','reduced','static']){
  const {p,c}=await page(1440,900,{reducedMotion:label==='reduced'?'reduce':'no-preference'});await start(p);
  if(label==='static'){
   const cdp=await c.newCDPSession(p);await cdp.send('DOM.enable');await cdp.send('CSS.enable');const {frameTree}=await cdp.send('Page.getFrameTree');const {styleSheetId}=await cdp.send('CSS.createStyleSheet',{frameId:frameTree.frame.id});
   await cdp.send('CSS.setStyleSheetText',{styleSheetId,text:'*, *::before, *::after { animation: none !important; transition: none !important; }'});
  }
  const t=p.locator('#journey-trace');await t.locator('summary').click();await t.locator('.trace-step[data-segment="language"][data-state="mismatch"]').waitFor();
  if(await p.locator('#replay-trace').isVisible()) await p.locator('#replay-trace').click();
  const snap=()=>p.evaluate(()=>({preferReduced:matchMedia('(prefers-reduced-motion: reduce)').matches,steps:[...document.querySelectorAll('#journey-trace .trace-step')].map(el=>({segment:el.dataset.segment,state:el.dataset.state,text:el.innerText,animationName:getComputedStyle(el).animationName})),animations:document.getAnimations().filter(a=>a.animationName==='proof-segment-scan').map(a=>{const t=a.effect.getTiming(),computed=a.effect.getComputedTiming();return {name:a.animationName,segment:a.effect.target.dataset.segment,duration:t.duration,delay:t.delay,progress:computed.progress,phase:a.playState};})}));
  await p.waitForTimeout(35);const first=await snap();await screenshot(p,'trace-'+label+'.png');await p.waitForTimeout(155);const second=await snap();await p.waitForTimeout(1150);const final=await snap();
  assert.equal(first.preferReduced,label==='reduced');assert.deepEqual(first.steps.map(s=>s.segment),['edition','language','topic','section']);assert(first.steps.some(s=>s.segment==='language'&&s.state==='mismatch'));
  if(label==='normal'){assert(first.animations.length>0,'No observed route animation in normal mode');assert(first.animations.some(a=>a.duration>0));assert.notDeepEqual(first.animations.map(a=>a.progress),second.animations.map(a=>a.progress));}
  else {assert.equal(first.animations.length,0,label+' mode must not animate');assert(first.steps.every(s=>s.animationName==='none'));}
  const detail='trace-'+label+'-detail.png';await t.screenshot({path:path.join(dir,detail)});artifacts.push(detail);
  await t.locator('summary').click();await p.locator('.check[data-id="switch-language"]').click();await t.locator('summary').click();assert(await t.locator('.trace-step[data-segment="section"][data-state="mismatch"]').isVisible(),'Section trace unusable in '+label);
  evidence.motion[label]={first,second,final,secondProof:'switch-language/section mismatch'};await c.close();
 }
 const semantics=x=>x.first.steps.map(({segment,state,text})=>({segment,state,text}));
 assert.deepEqual(semantics(evidence.motion.normal),semantics(evidence.motion.reduced));assert.deepEqual(semantics(evidence.motion.normal),semantics(evidence.motion.static));
 {
  const {p,c}=await page(1280,820,{reducedMotion:'reduce'});const trail=[],keys=[];
  const key=async name=>{await p.keyboard.press(name);keys.push(name);};
  const savingKey=async name=>{await Promise.all([p.waitForResponse(r=>r.request().method()==='POST'&&r.status()===200,{timeout:4500}),key(name)]);await p.waitForTimeout(100);};
  const act=async(s)=>{await p.waitForFunction(s=>document.activeElement?.matches(s),s,{timeout:3500});const f=await focus(p);trail.push({target:s,...f});return f;};
  const seek=async(s,reverse=false)=>{for(let i=0;i<65;i++){if(await p.evaluate(s=>document.activeElement?.matches(s),s))return act(s);await key(reverse?'Shift+Tab':'Tab');}throw Error('Tab order never reached '+s);};
  await seek('#tab-release');await key('Enter');await p.getByRole('heading',{name:'Candidate edition',exact:true}).waitFor();await seek('#tab-proof',true);await key('Enter');await p.locator('#status').waitFor();
  await seek('#status');const index=await p.locator('#status').evaluate(s=>[...s.options].findIndex(o=>o.value==='errors'));assert(index>=0);
  await key('Home');for(let i=0;i<index;i++){await key('ArrowDown');await act('#status');}
  assert.equal(await p.locator('#status').inputValue(),'errors');await seek('.check[data-id="switch-edition"]');await key('Enter');await act('.check[data-id="switch-edition"]');
  await seek('.check[data-id="switch-language"]');await key('Enter');await act('.check[data-id="switch-language"]');assert.match(await p.locator('#check-proof').innerText(),/Switch language/i);
  await screenshot(p,'keyboard-check-choice.png');await key('Tab');const next=await focus(p);assert(next.tag!=='BODY'&&next.dataId!=='switch-edition','Tab returned to the first check');
  trail.push({target:'NEXT AFTER switch-language',...next});await seek('.check[data-id="switch-edition"]',true);await key('Enter');await act('.check[data-id="switch-edition"]');
  await seek('#journey-trace summary');await key('Enter');assert(await p.locator('#journey-trace').evaluate(t=>t.open));await act('#journey-trace summary');await screenshot(p,'keyboard-trace-focus.png');
  await key('Space');assert(!await p.locator('#journey-trace').evaluate(t=>t.open));
  const checkFocus=await seek('#toggle-edit');assert(checkFocus.visible&&checkFocus.outline!=='none'&&parseFloat(checkFocus.outlineWidth)>0,'No visible keyboard indicator on checkbox');
  await savingKey('Space');await p.waitForFunction(()=>document.querySelector('#toggle-edit')?.checked);await act('#toggle-edit');await screenshot(p,'keyboard-selection-focus.png');
  await seek('#tab-release',true);await key('Enter');await p.locator('.pick-edit').first().waitFor();
  const pick='.pick-edit[data-id="switch-edition"]';await seek(pick);assert(await p.locator(pick).isChecked());await savingKey('Space');await p.waitForFunction(s=>!document.querySelector(s).checked,pick);await act(pick);
  await savingKey('Space');await p.waitForFunction(s=>document.querySelector(s).checked,pick);await act(pick);
  await seek('#export-name');await key('Control+a');await p.keyboard.type('keyboard-proof');keys.push('TYPE keyboard-proof');await seek('#export');await key('Enter');await act('#recheck-heading');
  await screenshot(p,'keyboard-export-focus.png');await seek('#download-zip');const [d]=await Promise.all([p.waitForEvent('download'),key('Enter')]);const bytes=fs.readFileSync(await d.path());assert.equal(bytes.subarray(0,2).toString(),'PK');
  const live=await p.locator('[role="status"]').first().innerText();evidence.keyboard={keys,trail,live,download:{name:d.suggestedFilename(),size:bytes.length,sha256:require('crypto').createHash('sha256').update(bytes).digest('hex')}};await c.close();
 }
 assert.equal(evidence.exceptions.length,0);json('tested.json',{...evidence,artifacts});console.log('PASS real desktop, phone, narrow, native keyboard, measured animation, reduced motion, CSS-disabled animation fallback.');
}finally{await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1});




