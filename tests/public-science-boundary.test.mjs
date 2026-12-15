import test from "node:test";
import assert from "node:assert/strict";
import {readFile,stat} from "node:fs/promises";
import {fileURLToPath} from "node:url";

const ROOT=fileURLToPath(new URL("../",import.meta.url));
const path=name=>fileURLToPath(new URL("../"+name,import.meta.url));
const ABSENT=["data/scientific-workbook.json","src/scientific-archive.mjs"];
test("Only aggregate historical counts, never source rows, enter public Pages",async()=>{
 for(const name of ABSENT){
  await assert.rejects(stat(path(name)),{code:"ENOENT"});
 }
 const code=await readFile(path("src/site.mjs"),"utf8");
 assert.doesNotMatch(code,/scientific-workbook\.json|scientificArchiveTable|verifyScientificArchive/);
 assert.match(code,/PUBLIC_RECORD_COUNTS/);
 const match=code.match(/const PUBLIC_RECORD_COUNTS=Object\.freeze\(\[([\s\S]*?)\]\);/);
 assert.ok(match,"Public aggregate inventory must remain explicit");
 const counts=[...match[1].matchAll(/\["[^"]+",(\d+)\]/g)].map(x=>Number(x[1]));
 assert.equal(counts.length,11);
 assert.equal(counts.reduce((a,b)=>a+b,0),1835);
});
test("Published package must never copy raw cells or source reader",async()=>{
 const workflow=await readFile(path(".github/workflows/pages.yml"),"utf8");
 const lines=workflow.split("\n").filter(line=>/^\s+cp /.test(line));
 assert.ok(lines.length>=3);
 for(const line of lines){
  assert.doesNotMatch(line,/scientific-workbook\.json|scientific-archive\.mjs/);
 }
 const audit=await readFile(path("scripts/audit_public.py"),"utf8");
 assert.match(audit,/BLOCKED/);
 assert.match(audit,/Private scientific source must not exist in public checkout/);
});

test("Predictive tree links to local country comparison without publishing private catalogues",async()=>{
 const site=await readFile(path("src/site.mjs"),"utf8");
 const ui=await readFile(path("trabajo.html"),"utf8");
 const controller=await readFile(path("src/country-comparison-view.mjs"),"utf8");
 assert.match(site,/renderHistoricalTree\(state\)/);
 assert.match(site,/loadPublicTree\(/);
 assert.doesNotMatch(site,/catálogo privado local/);
 assert.match(ui,/connect-src 'none'/);
 assert.match(ui,/comparison-chart/);
 const mainTree=await readFile(path("src/main-country-tree.mjs"),"utf8");
 assert.match(mainTree,/tree-country-select/);
 assert.match(mainTree,/País<select/);
 assert.doesNotMatch(mainTree,/tree-private-file|type="file"/);
 assert.match(site,/Reconstrucción histórica\.<\/strong> El modelo se aplicó después, con datos revisados/);
 assert.doesNotMatch(controller,/fetch\(|XMLHttpRequest|sendBeacon/);
});

test("Home links evaluated employment cases, unresolved cohorts and the historical tree separately",async()=>{
 const html=await readFile(path("index.html"),"utf8");
 const overview=html.match(/<section id="home-overview"[\s\S]*?<\/section>/)?.[0];
 assert.ok(overview);
 const headings=[...overview.matchAll(/<h2>([^<]+)<\/h2>/g)].map(match=>match[1]);
 assert.deepEqual(headings,["Evaluadas","Pendientes","Árbol histórico"]);
 for(const target of ["#resultados-empleo","./?view=evaluationRegister","./?view=dec2026","./?view=financial","./?view=futures"]){
  assert.ok(overview.includes('href="'+target+'"'),target);
 }
 assert.match(overview,/Paro de noviembre/);
 assert.match(overview,/Solicitudes iniciales de prestación por desempleo/);
 assert.match(overview,/piloto de pronósticos semanales está en pausa/);
 assert.doesNotMatch(overview,/ICSA/);
 assert.match(html,/<section id="resultados-empleo"[^>]+data-home-only/);
});

test("The claims series is explained separately from the pilot and the draft notebook",async()=>{
 const [home,privacy,notebook]=await Promise.all(
  ["index.html","privacidad-icsa.html","trabajo.html"].map(name=>readFile(path(name),"utf8"))
 );
 const claims=home.match(/<article aria-labelledby="employment-icsa-title">[\s\S]*?<\/article>/)?.[0];
 assert.ok(claims);
 for(const section of [claims,privacy]){
  assert.match(section,/solicitudes iniciales de prestación por desempleo/i);
  assert.match(section,/ICSA/);
  assert.match(section,/FRED/);
  assert.match(section,/semanal/);
  assert.match(section,/estacionalidad/);
 }
 assert.match(claims,/sigue en pausa/);
 assert.match(home,/href="\.\/privacidad-icsa\.html">Privacidad del piloto semanal/);
 assert.doesNotMatch(home+privacy,/piloto ICSA|privacidad de (la conexión )?ICSA/i);
 assert.doesNotMatch(notebook,/ICSA/);
 assert.match(notebook,/borradores y quedan fuera del registro certificado/);
});
