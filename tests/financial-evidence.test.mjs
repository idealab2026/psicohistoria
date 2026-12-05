import test from "node:test";
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {validateFactorEvidence,renderFactorEvidence,loadFactorEvidence} from "../src/financial-evidence.mjs";
const raw=await readFile(new URL("../data/fin-factor-evidence.json",import.meta.url),"utf8");
const doc=()=>JSON.parse(raw);
test("eight source-pinned contrasts, distinct estimands and no demonstrated skill",()=>{
 const d=validateFactorEvidence(doc());
 assert.equal(d.studies.length,8);
 assert.equal(d.studies[1].portfolio_origins,null);
 assert.equal(d.studies[4].estimate,-0.004499316255469704);
 assert.equal(d.studies[7].estimate,0.005436366567590611);
 assert.ok(d.studies.every(s=>s.ci95[0]<=0&&s.ci95[1]>=0));
 const html=renderFactorEvidence(d);
 assert.match(html,/Evidencia histórica de factores/);
 assert.match(html,/FIN-FACTOR-08/);
 assert.match(html,/no predicciones emitidas/);
 assert.match(html,/Informe original congelado/);
});
test("reject malformed or misleading historical evidence",()=>{
 for(const change of [
  d=>d.demonstrated_prospective_skill=true,
  d=>d.studies.pop(),
  d=>d.studies[1].portfolio_origins=10400,
  d=>d.studies[4].ci95=[-.02,-.001],
  d=>d.studies[0].source.commit="invalid",
  d=>d.studies[1].source.path="../private.json"
 ]){
  const d=doc();change(d);
  assert.throws(()=>validateFactorEvidence(d));
 }
});
test("missing and corrupt documents fail closed",async()=>{
 assert.equal(await loadFactorEvidence(async()=>({ok:false})),null);
 assert.equal(await loadFactorEvidence(async()=>({ok:true,text:async()=>"{bad"})),null);
 assert.match(renderFactorEvidence(null),/no disponible/);
 assert.equal((await loadFactorEvidence(async()=>({ok:true,text:async()=>raw}))).studies.length,8);
});
