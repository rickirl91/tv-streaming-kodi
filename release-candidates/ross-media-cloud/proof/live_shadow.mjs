// Supervised iMac proof only. No Cloudflare deployment, writes, grants or Kodi playback.
// Full catalogue response goes through a private anonymous pipe to the Python validator.
// Never run the live entry point interactively or persist its stdout.
import {spawnSync} from 'node:child_process';
import {randomBytes} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {resolve,dirname} from 'node:path';
import {pathToFileURL,fileURLToPath} from 'node:url';

// One D1 statement: all rows and revision are from the same SQLite read snapshot.
export const SQL=`WITH a AS (
 SELECT key,checked_at,item_json FROM ross_media_assessment ORDER BY key LIMIT 12001
), p AS (
 SELECT key,approved,blocked FROM ross_media_parent ORDER BY key LIMIT 12001
)
SELECT 'meta' AS record_type,NULL AS key,NULL AS checked_at,NULL AS item_json,NULL AS approved,NULL AS blocked,revision,unixepoch() AS observed_at FROM ross_media_revision WHERE id=1
UNION ALL SELECT 'assessment',key,checked_at,item_json,NULL,NULL,NULL,NULL FROM a
UNION ALL SELECT 'parent',key,NULL,NULL,approved,blocked,NULL,NULL FROM p`;
const key=/^(movie|tv):[1-9][0-9]{0,8}$/;
const check=(condition,code)=>{if(!condition)throw Error(code);};
const int=(x,min=0)=>Number.isSafeInteger(x)&&x>=min;
const catalogueQuery='SELECT key,checked_at,item_json FROM ross_media_assessment WHERE item_json IS NOT NULL AND checked_at>=? ORDER BY key LIMIT 6001';
const parentQuery='SELECT key,approved,blocked FROM ross_media_parent ORDER BY key LIMIT 12001';
const revisionQuery='SELECT revision FROM ross_media_revision WHERE id=1';

export function snapshot(result,localNow=Math.floor(Date.now()/1000)){
 check(Array.isArray(result)&&result.length===1&&result[0]?.success===true&&Array.isArray(result[0].results),'D1_RESPONSE');
 const rows=result[0].results;
 check(rows.length<=24003,'D1_CAPACITY');
 const metas=rows.filter(r=>r?.record_type==='meta');
 check(metas.length===1&&int(metas[0].revision)&&int(metas[0].observed_at,1)&&Math.abs(metas[0].observed_at-localNow)<=30,'D1_REVISION_OR_CLOCK');
 const {revision,observed_at:now}=metas[0],a=[],p=[],seenA=new Set(),seenP=new Set();
 for(const r of rows){
  if(r===metas[0])continue;
  check(r&&typeof r.key==='string'&&key.test(r.key),'D1_IDENTITY');
  if(r.record_type==='assessment'){
   check(!seenA.has(r.key)&&int(r.checked_at,1)&&r.checked_at<=now&&(r.item_json===null||typeof r.item_json==='string'&&r.item_json.length<=20000),'D1_ASSESSMENT');
   seenA.add(r.key);a.push({key:r.key,checked_at:r.checked_at,item_json:r.item_json});
  }else if(r.record_type==='parent'){
   check(!seenP.has(r.key)&&[0,1].includes(r.approved)&&[0,1].includes(r.blocked)&&!(r.approved&&r.blocked),'D1_DECISION');
   seenP.add(r.key);p.push({key:r.key,approved:r.approved,blocked:r.blocked});
  }else throw Error('D1_RECORD_TYPE');
 }
 check(a.length<=12000&&p.length<=12000,'D1_CAPACITY');
 const fresh=a.filter(r=>r.item_json!==null&&r.checked_at>=now-604800).sort((a,b)=>a.key<b.key?-1:a.key>b.key?1:0).slice(0,6001);
 p.sort((a,b)=>a.key<b.key?-1:a.key>b.key?1:0);
 // Fail on any SQL contract drift. This only replays the actual readCatalogue
 // transaction from the captured D1 snapshot; cannot write or issue arbitrary SQL.
 const db={
  prepare(sql){return {sql,bind(...args){return {sql,args};}};},
  async batch(statements){
   check(statements.length===3&&statements[0].sql===catalogueQuery&&statements[0].args?.length===1&&statements[0].args[0]===now-604800&&statements[1].sql===parentQuery&&statements[2].sql===revisionQuery,'WORKER_SQL_CONTRACT');
   return [{results:fresh},{results:p},{results:[{revision}]}];
  }
 };
 return {db,now,coverage:{total:a.length,reassessed:a.filter(r=>r.checked_at>1).length,assessed_items:a.filter(r=>r.item_json!==null).length,fresh_assessed_items:fresh.length,blocked_decisions:p.filter(r=>r.blocked===1).length,approved_decisions:p.filter(r=>r.approved===1).length,revision}};
}

export async function replay(result,reader,localNow=Math.floor(Date.now()/1000)){
 const {db,now,coverage}=snapshot(result,localNow);
 const readerSecret=randomBytes(32).toString('base64url');
 const req=(token,etag)=>new Request('https://example.invalid/v1/catalogue',{headers:{Authorization:'Bearer '+token,...etag&&{'If-None-Match':etag}}});
 const options={db,now,readerSecret};
 check((await reader(req(randomBytes(32).toString('base64url')),options)).status===401,'READER_AUTH');
 const res=await reader(req(readerSecret),options);
 check(res.status===200&&res.headers.get('Cache-Control')==='private, no-store','READER_RESPONSE');
 const headers=Object.fromEntries(['ETag','X-Catalogue-Revision','X-Catalogue-Epoch','X-Catalogue-Expires'].map(k=>[k,res.headers.get(k)]));
 check((await reader(req(readerSecret,headers.ETag),options)).status===304,'READER_ETAG');
 const body=await res.json();
 check(body.revision===coverage.revision&&body.generated_at===now&&headers.ETag==='"'+body.version+'"','READER_REVISION');
 return {body,headers,coverage};
}

function liveRows(config){
 // Match the dedicated Worker and known D1 binding, not Companion or YouTube policy.
 const cfg=readFileSync(config,'utf8');
 for(const [field,value] of Object.entries({name:'petflix-ross-content',binding:'petflix_ross_content',database_name:'petflix-ross-content',database_id:'68903f09-e8fc-42a2-9320-0d1dd42b4356'})){
  const matches=[...cfg.matchAll(new RegExp('^\\s*'+field+'\\s*=\\s*["\\\']([^"\\\']+)["\\\']\\s*(?:#.*)?$','gm'))];
  check(matches.length===1&&matches[0][1]===value,'WORKER_BINDING_CONFIG');
 }
 const run=spawnSync('npx',['--yes','wrangler@4.175.0','d1','execute','petflix-ross-content','--config',config,'--remote','--json','--command',SQL],{cwd:dirname(config),encoding:'utf8',timeout:120_000,maxBuffer:24_000_000,stdio:['ignore','pipe','pipe']});
 check(run.status===0&&!run.error,'D1_QUERY_FAILED');
 try{return JSON.parse(run.stdout);}catch{throw Error('D1_JSON_FAILED');}
}

if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 try{
  const args=process.argv.slice(2);
  check(args.length===2&&!process.stdout.isTTY,'USE_PYTHON_WRAPPER');
  const [worker,config]=args;
  const {mediaReader}=await import(pathToFileURL(resolve(worker,'ross-media-reader.mjs')).href);
  const out=await replay(liveRows(resolve(config)),mediaReader);
  // Only Python wrapper may consume this response, and it prints counts only.
  process.stdout.write(JSON.stringify(out));
 }catch(e){const code=typeof e?.message==='string'&&/^[A-Z_]{3,48}$/.test(e.message)?e.message:'SHADOW_ERROR';process.stderr.write(code+'\n');process.exitCode=1;}
}
