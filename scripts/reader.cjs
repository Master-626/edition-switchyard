// Browser oracle for our own generated guide, never for an imported documentation site.
const {chromium}=require('playwright-core'),fs=require('node:fs'),assert=require('node:assert/strict');
(async()=>{
 const spec=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
 const b=await chromium.launch(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{});
 try {
  const c=await b.newContext({javaScriptEnabled:false,serviceWorkers:'block'});
  const origins=Object.values(spec.origins);assert(origins.every(o=>/^http:\/\/127\.0\.0\.1:\d+$/.test(o)));
  await c.route('**/*',r=>origins.includes(new URL(r.request().url()).origin)?r.continue():r.abort());
  const p=await c.newPage();
  for(const [name,base] of Object.entries(spec.origins)){
   for (const [i,[source,id]] of spec.cases.entries()){
    const r=await p.goto(base+source);assert.equal(r.status(),200);
    const [target,frag,exists]=spec.expected[name][i];
    if(id.startsWith('@')){
     const link=p.locator('head link[rel=alternate][hreflang="'+id.slice(1)+'"]');
     const u=new URL(await link.getAttribute('href'),p.url());assert.equal(u.origin,base);
     const dst=await p.goto(u.href);assert.equal(dst.status(),200);
    }else{
     const anchor=p.locator('a#'+id);
     if(!target){assert.equal(await anchor.count(),0);continue;}
     assert(await anchor.isVisible());const dest=new URL(await anchor.getAttribute('href'),p.url());assert.equal(dest.origin,base);
     await anchor.click();await p.waitForURL(dest.href);
    }
    assert.equal(await p.locator('main').getAttribute('data-doc-id'),target);
    assert.equal(await p.locator('html').getAttribute('lang'),target.slice(0,2));
    assert.equal(new URL(p.url()).hash.slice(1),frag);
    if(frag)assert.equal(await p.locator('[id="'+frag+'"]').count(),exists?1:0);
   }
  }
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
