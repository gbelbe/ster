// Runs ster/assets/reload_notice.js against a stub page: what the notice says, when it shows, when it stays silent.
/* global process, console */
// Called by test_reload_notice.py with the script path as its argument.
const fs=require('node:fs'), vm=require('node:vm');
const src=fs.readFileSync(process.argv[2],'utf8');
function run(cfg, top=true){
  const els=[]; const timers=[]; let es=null, reloaded=false;
  const mk=t=>({tag:t,children:[],style:{},attrs:{},listeners:{},set textContent(v){this._t=v},get textContent(){return this._t},
    appendChild(c){this.children.push(c)},setAttribute(k,v){this.attrs[k]=v},addEventListener(e,f){this.listeners[e]=f},
    remove(){const i=els.indexOf(this);if(i>=0)els.splice(i,1)}});
  const body=mk('body'); body.appendChild=c=>{els.push(c)};
  const document={getElementById:id=>els.find(e=>e.id===id)||null,createElement:mk,body};
  const win={__STER_RELOAD__:cfg,EventSource:function(u){es=this;this.url=u},location:{reload:()=>{reloaded=true}},
    document,setTimeout:(f,t)=>timers.push([f,t]),encodeURIComponent,JSON};
  win.self=win; win.top=top?win:{};
  vm.runInNewContext(src,win);
  return {els,es,timers,win,get reloaded(){return reloaded}};
}
const assert=require('node:assert');
let r=run({token:'t k',live:false});
assert.strictEqual(r.es.url,'/api/events?token=t%20k');
r.es.onmessage({data:'{"type":"updated"}'}); assert.strictEqual(r.els.length,0,'own edit: no toast');
r.es.onmessage({data:'not json'}); assert.strictEqual(r.els.length,0);
r.es.onmessage({data:'{"type":"updated","changed":["a.ttl","b.ttl"]}'});
assert.strictEqual(r.els.length,1); const box=r.els[0];
assert(/a\.ttl, b\.ttl/.test(box.children[0].textContent) && /old data/.test(box.children[0].textContent));
assert.deepStrictEqual(box.children.slice(1).map(b=>b.textContent),['Reload view','Close']);
box.children[1].listeners.click(); assert(r.reloaded);
box.children[2].listeners.click(); assert.strictEqual(r.els.length,0);
r.es.onmessage({data:'{"type":"updated","changed":["a.ttl"]}'}); r.es.onmessage({data:'{"type":"updated","changed":["c.ttl"]}'});
assert.strictEqual(r.els.length,1,'a second notice replaces the first');
r=run({token:'t',live:true}); r.es.onmessage({data:'{"type":"updated","changed":["a.ttl"]}'});
assert.deepStrictEqual(r.els[0].children.slice(1).map(b=>b.textContent),['Close']); assert.strictEqual(r.timers[0][1],8000);
assert.strictEqual(run({token:'t',live:true},false).es,null,'inside another page: silent');
assert.strictEqual(run({live:true}).es,null,'no token: silent');
console.log('toast behaviour ok');
