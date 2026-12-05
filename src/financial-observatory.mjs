/** FIN-OBS-01: read-only, hash-pinned prospective financial forecasts. */
export const DOCUMENTS=[
 {id:"dec-risk",file:"forecast-fin-dic2026",sha:"ff8cd766d67b2f1f124c540c4941a7b6b534bdda7b5bc97ac63218a439a63f6a",month:"2026-12",run:"46019614340",commit:"6f3e2e35a394305356a433298955845005591f0c",runTime:"2026-11-27T14:52:24Z",published:"2026-11-27T14:52:45Z",kind:"risk",lag:3},
 {id:"dec-vol",file:"forecast-fin-vol-dec2026",sha:"a6ed3a9b38099b98b5d137aa60de48a123d580e499f0ed24afbe5e0cbefc75b2",month:"2026-12",run:"46267979483",commit:"3f55b5754da511c8ae04e8b200b462b1d7b58512",runTime:"2026-11-29T13:34:37Z",published:"2026-11-29T14:10:04Z",kind:"vol",lag:3},
 {id:"jan",file:"forecast-fin-jan2027-early",sha:"bc3f6fe1f9ee28731edf7dd8f1b989957121c0643ddf4a5f7786e1ac58f15fd7",month:"2027-01",run:"47515131051",commit:"3592adbe17ae4024e3ae78a09f5caeb6db81b8bc",runTime:"2026-12-05T11:34:20Z",published:"2026-12-05T11:43:24Z",kind:"both",lag:4}
];
const RISK={global:"Frecuencia histórica",recent:"Frecuencia reciente",normal_vol:"Distribución normal",vol_regime:"Régimen de volatilidad",joint_regime:"Régimen conjunto"};
const VOL={global:"Varianza histórica",trailing12:"Media móvil de 12 meses",last_month:"Último mes",ewma94:"EWMA",har_proxy:"HAR proxy"};
const pct=x=>new Intl.NumberFormat("es-ES",{style:"percent",minimumFractionDigits:2,maximumFractionDigits:2}).format(x);
const esc=x=>String(x).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
function exactKeys(v,keys){return v&&Object.keys(v).sort().join("|")===Object.keys(keys).sort().join("|");}
export async function verifyFinancial(raw,m,spec){
 if(!DOCUMENTS.includes(spec)||typeof raw!=="string"||raw.length>20000||!globalThis.crypto?.subtle)throw Error("Documento no admitido");
 const sha=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(raw)))).map(x=>x.toString(16).padStart(2,"0")).join("");
 const deadline=spec.month+"-01T00:00:00Z";
 const runTime=m?.first_public_candidate_at_utc??m?.successful_public_run_updated_at_utc;
 if(sha!==spec.sha||m?.candidate_sha256!==spec.sha||m.candidate_file!=="data/"+spec.file+".json"||m.status!=="ISSUED_EXPERIMENTAL_UNRESOLVED"||m.candidate_run_id!==spec.run||m.first_document_commit!==spec.commit||runTime!==spec.runTime||m.document_published_at_utc!==spec.published||m.publication_deadline_utc!==deadline||!(runTime<=spec.published&&spec.published<deadline)||m.independently_notarized!==false||m.outcomes_resolved!==0||m.demonstrated_predictive_skill!==false)throw Error("Emisión no autenticada");
 const d=JSON.parse(raw);
 if(d.target_start!==spec.month+"-01"||d.target_end!==spec.month+"-31"||d.feature_last_month!=="2026-09"||d.feature_lag_months!==spec.lag||d.outcomes_resolved!==0||d.previous_forecasts_modified!==0||d.publication_deadline_utc!==deadline)throw Error("Alcance no válido");
 const rows=[];
 if(spec.kind!=="vol"){
  const x=spec.kind==="both"?d.downside:d;
  if(x.primary_model!=="vol_regime"||x.primary_reference!=="recent"||!exactKeys(x.probabilities,RISK)||Object.values(x.probabilities).some(p=>!(p>0&&p<1)))throw Error("Probabilidades inválidas");
  rows.push({kind:"risk",primary:x.primary_model,reference:x.primary_reference,values:x.probabilities});
 }
 if(spec.kind!=="risk"){
  const x=spec.kind==="both"?d.volatility:d;
  if(x.primary_model!=="har_proxy"||x.primary_reference!=="trailing12"||!exactKeys(x.variance_forecasts,VOL)||!exactKeys(x.monthly_volatility_forecasts,VOL)||Object.keys(VOL).some(k=>!(x.variance_forecasts[k]>0)||!Number.isFinite(x.monthly_volatility_forecasts[k])||Math.abs(Math.sqrt(x.variance_forecasts[k])-x.monthly_volatility_forecasts[k])>1e-12))throw Error("Varianza inválida");
  rows.push({kind:"vol",primary:x.primary_model,reference:x.primary_reference,values:x.monthly_volatility_forecasts});
 }
 return {spec,rows};
}
export async function loadFinancial(fetcher=fetch){
 return Promise.all(DOCUMENTS.map(async spec=>{
  try{
   const [r,m]=await Promise.all([fetcher("./data/"+spec.file+".json",{cache:"no-store"}),fetcher("./data/"+spec.file+"-manifest.json",{cache:"no-store"})]);
   if(!r.ok||!m.ok)throw Error("No disponible");
   return await verifyFinancial(await r.text(),await m.json(),spec);
  }catch{return {spec,rows:[],unavailable:true};}
 }));
}
export function renderFinancial(documents=[]){
 const count=documents.reduce((n,d)=>n+d.rows.length,0);
 const header='<header class="section-head"><div class="eyebrow">PREDICCIONES · FINANZAS</div><h2>Observatorio financiero</h2><p>Mercado amplio de renta variable de Estados Unidos. Emisiones experimentales prospectivas; no señales de inversión.</p></header>';
 const stats='<div class="prospective-stats">'+[[count,"Predicciones verificadas"],[0,"Resultados resueltos"],["—","Habilidad prospectiva"]].map(([v,l])=>'<div><strong>'+v+'</strong><span>'+l+'</span></div>').join("")+'</div>';
 const body=DOCUMENTS.map(spec=>{
  const doc=documents.find(d=>d.spec===spec);
  if(!doc||doc.unavailable)return '<section class="panel"><h3>'+esc(spec.month)+' · '+esc(spec.id)+'</h3><p class="notice alert">Documento no disponible o sin verificar. No se muestran cifras de respaldo.</p></section>';
  return doc.rows.map(row=>{
   const risk=row.kind==="risk",labels=risk?RISK:VOL;
   return '<section class="panel"><div class="eyebrow">'+esc(spec.month)+' · SIN RESOLVER</div><h3>'+(risk?"Probabilidad de caída mensual ≥5 %":"Volatilidad mensual prevista")+'</h3><div class="prospective-stats"><div><strong>'+pct(row.values[row.primary])+'</strong><span>'+esc(labels[row.primary])+' · modelo primario</span></div><div><strong>'+pct(row.values[row.reference])+'</strong><span>'+esc(labels[row.reference])+' · referencia</span></div></div><details><summary>Todos los modelos</summary><div class="prospective-table-wrap"><table class="prospective-table"><thead><tr><th>Modelo</th><th>Predicción</th></tr></thead><tbody>'+Object.entries(labels).map(([k,label])=>'<tr><td>'+esc(label)+'</td><td>'+pct(row.values[k])+'</td></tr>').join("")+'</tbody></table></div></details><p class="tiny">Corte de información: septiembre de 2026 · desfase '+spec.lag+' meses · publicación: '+esc(spec.published)+' · evaluación: '+(risk?"Brier y Log Loss":"QLIKE sobre varianza y error absoluto sobre volatilidad")+'. Resultado pendiente de la primera edición oficial completa revisada.</p><p><a href="./data/'+spec.file+'.json">Documento original</a> · <a href="./data/'+spec.file+'-manifest.json">Manifiesto</a> · <a href="https://github.com/idealab2026/psicohistoria/actions/runs/'+spec.run+'">Ejecución</a></p></section>';
  }).join("");
 }).join("");
 return header+stats+body+'<p class="notice info">Enero y diciembre comparten el mismo corte informativo; la volatilidad prevista es idéntica. No hay resultados futuros verificados ni habilidad prospectiva demostrada. Evidencia temporal de GitHub, no notarización independiente. Las cuatro predicciones no son cuatro observaciones independientes.</p>';
}
