import test from "node:test";
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {DOCUMENTS,verifyFinancial,loadFinancial,renderFinancial} from "../src/financial-observatory.mjs";
const fixture=async s=>[await readFile(new URL("../data/"+s.file+".json",import.meta.url),"utf8"),JSON.parse(await readFile(new URL("../data/"+s.file+"-manifest.json",import.meta.url),"utf8"))];
test("all four immutable endpoints, actual documents",async()=>{
 const docs=await Promise.all(DOCUMENTS.map(async s=>verifyFinancial(...await fixture(s),s)));
 assert.equal(docs.flatMap(d=>d.rows).length,4);
 assert.equal(docs[2].rows[0].values.vol_regime,.088311250842);
 assert.equal(docs[2].rows[1].values.har_proxy,docs[1].rows[0].values.har_proxy);
 const html=renderFinancial(docs);
 assert.match(html,/Observatorio financiero/);
 assert.match(html,/8,83/);
 assert.match(html,/SIN RESOLVER/);
 assert.match(html,/no notarización independiente/);
});
test("tampered bytes or receipt fail closed",async()=>{
 for(const s of DOCUMENTS){
  const [raw,m]=await fixture(s);
  await assert.rejects(verifyFinancial(raw+" ",m,s));
  await assert.rejects(verifyFinancial(raw,{...m,document_published_at_utc:"2027-02-01T00:00:00Z"},s));
  await assert.rejects(verifyFinancial(raw,{...m,outcomes_resolved:1},s));
 }
});
test("missing January isolates failure without invented fallback",async()=>{
 const docs=await loadFinancial(async url=>{
  if(url.includes("jan2027"))return {ok:false};
  const text=await readFile(new URL("../"+url.slice(2),import.meta.url),"utf8");
  return {ok:true,text:async()=>text,json:async()=>JSON.parse(text)};
 });
 assert.equal(docs.flatMap(d=>d.rows).length,2);
 assert.equal(docs[2].unavailable,true);
 const html=renderFinancial(docs);
 assert.match(html,/sin verificar/);
 assert.doesNotMatch(html,/8,83/);
});
