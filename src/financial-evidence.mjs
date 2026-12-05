/** FIN-OBS-02: retrospective aggregate evidence, separate from issued forecasts. */
const esc=x=>String(x).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt=x=>new Intl.NumberFormat("es-ES",{minimumFractionDigits:6,maximumFractionDigits:6}).format(x);
const pct=x=>new Intl.NumberFormat("es-ES",{style:"percent",minimumFractionDigits:2,maximumFractionDigits:2}).format(x);
const repo="https://github.com/idealab2026/psicohistoria";
export function validateFactorEvidence(d){
 if(d?.schema!=="idealab.psico.fin_factor_evidence.v1"||d.status!=="RETROSPECTIVE_EXPLORATORY_NOT_PROSPECTIVE"||d.independent_holdout!==false||d.demonstrated_prospective_skill!==false||!Array.isArray(d.studies)||d.studies.length!==8)throw Error("Registro histórico no válido");
 for(const [i,s] of d.studies.entries()){
  const alpha=i===1,expectedOrigins=i<3?416:i<5?385:301;
  if(s.id!=="FIN-FACTOR-"+String(i+1).padStart(2,"0")||s.issue!==199+i||s.origins!==expectedOrigins||s.portfolio_origins!==(alpha?null:25*expectedOrigins)||s.horizon_months!==(i<3?1:12)||s.block_years!==(i<3?3:5)||s.direction!==(alpha?"higher":"lower")||s.metric!==(alpha?"Alpha anual (decimal)":"Diferencia de Brier")||!Number.isFinite(s.estimate)||!Array.isArray(s.ci95)||s.ci95.length!==2||!s.ci95.every(Number.isFinite)||s.ci95[0]>0||s.ci95[1]<0||s.ci95[0]>s.estimate||s.ci95[1]<s.estimate)throw Error("Contraste histórico no válido");
  if(![s.title,s.comparison,s.conclusion,s.start,s.end].every(x=>typeof x==="string"&&x.length>0&&x.length<300)||!/^data\/fin-factor0[1-8]-[a-z]+\.json$/.test(s.source?.path)||!s.source.path.startsWith("data/fin-factor"+String(i+1).padStart(2,"0")+"-")||!(/^[a-f0-9]{40}$/).test(s.source.commit)||!(/^[a-f0-9]{40}$/).test(s.source.blob)||!Number.isSafeInteger(s.source.run_id)||s.source.run_id<=0)throw Error("Procedencia histórica no válida");
 }
 return d;
}
export async function loadFactorEvidence(fetcher=fetch){
 try{
  const r=await fetcher("./data/fin-factor-evidence.json",{cache:"no-store"});
  if(!r.ok)throw Error("No disponible");
  const raw=await r.text();
  if(raw.length>50000)throw Error("Registro demasiado grande");
  return validateFactorEvidence(JSON.parse(raw));
 }catch{return null;}
}
export function renderFactorEvidence(d){
 const header='<header class="section-head"><div class="eyebrow">FINANZAS · CONTRASTE RETROSPECTIVO</div><h2>Evidencia histórica de factores</h2><p>Ocho investigaciones originales. Resultados de experimentos históricos, no predicciones emitidas ni rentabilidades futuras.</p></header>';
 if(!d)return header+'<p class="notice alert">Registro histórico no disponible o inválido. No se muestran resultados de respaldo.</p>';
 try{validateFactorEvidence(d);}catch{return header+'<p class="notice alert">Registro histórico inválido.</p>';}
 const stats='<div class="prospective-stats"><div><strong>8</strong><span>Investigaciones</span></div><div><strong>0</strong><span>Mejoras primarias robustas</span></div><div><strong>0</strong><span>Validaciones prospectivas</span></div></div>';
 const body=d.studies.map(s=>{
  const format=s.direction==="higher"?pct:fmt;
  const detail=s.portfolio_origins===null?s.origins+" rentabilidades mensuales agregadas":s.origins+" orígenes mensuales · "+s.portfolio_origins+" etiquetas cartera-origen (dependientes)";
  return '<tr><td><strong>'+esc(s.id)+'</strong><br>'+esc(s.title)+'</td><td>'+esc(s.comparison)+'<br><small>'+esc(s.metric)+'</small></td><td>'+format(s.estimate)+'</td><td>['+format(s.ci95[0])+'; '+format(s.ci95[1])+']</td><td>'+esc(s.conclusion)+'<details><summary>Ficha y procedencia</summary><p>'+esc(s.start)+' – '+esc(s.end)+' · horizonte '+s.horizon_months+' mes(es) · '+esc(detail)+' · bootstrap por bloques de '+s.block_years+' años.</p><p><a href="'+repo+'/blob/'+s.source.commit+'/'+s.source.path+'">Informe original congelado</a> · <a href="'+repo+'/actions/runs/'+s.source.run_id+'">Ejecución original</a> · <a href="'+repo+'/issues/'+s.issue+'">Protocolo</a></p><p class="tiny">Git blob: '+esc(s.source.blob)+'</p></details></td></tr>';
 }).join("");
 return header+stats+'<section class="panel"><h3>Contrastes principales e intervalos del 95 %</h3><div class="prospective-table-wrap"><table class="prospective-table"><thead><tr><th>Investigación</th><th>Contraste</th><th>Estimación</th><th>IC 95 %</th><th>Conclusión</th></tr></thead><tbody>'+body+'</tbody></table></div></section><p class="notice info">Una diferencia de Brier negativa favorece al primer modelo; un alpha positivo favorece a la estrategia. Las métricas no se ordenan entre estudios: cambian horizontes, muestras y referencias. Los ocho intervalos incluyen cero. Los datos se reutilizan y las ventanas solapadas son dependientes. No se ha demostrado una ventaja predictiva prospectiva ni se deduce rentabilidad neta invertible.</p>';
}
