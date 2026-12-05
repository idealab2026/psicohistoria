// Publicly reproducible retrospective country-year Markov trees (UCDP CC BY 4.0).
// No private archive, user file uploads, personal repositories, or emissions.
import {COUNTRY_MODELS,validateCountryCatalog,historicalCountryTrajectory} from "./country-comparison.mjs";
import {renderVerifiedGeometry} from "./markov-svg.mjs?v=0bc31bb49659";
const catalogues=new Map();
let sourceNote="";
const esc=x=>String(x??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const pct=x=>new Intl.NumberFormat("es-ES",{style:"percent",maximumFractionDigits:2}).format(x);
const QUESTIONS=[
 ["atleast25","25 o más muertes",[1,3],year=>`¿25 o más muertes en ${year}?`],
 ["below25","Menos de 25 muertes",[0,2],year=>`¿Menos de 25 muertes en ${year}?`],
 ["entry","Alcanzar el umbral",[1],year=>`¿Alcanza el umbral en ${year}?`],
 ["exit","Bajar del umbral",[2],year=>`¿Baja del umbral en ${year}?`],
 ["persistence","Mantenerse en 25 o más",[3],year=>`¿Se mantiene en 25 o más en ${year}?`],
 ["stable_low","Mantenerse por debajo de 25",[0],year=>`¿Sigue por debajo de 25 en ${year}?`]
];
const BRANCHES=[
 ["Menos de 25",["Sigue por debajo","Alcanza el umbral"]],
 ["25 o más",["Baja del umbral","Sigue en 25 o más"]]
];
export function getHistoricalCatalog(origin){return catalogues.get(Number(origin))||null;}
export function setCountrySourceError(message){sourceNote=String(message||"Fuente oficial temporalmente no disponible").slice(0,180);}
export function acceptPublicCountryCatalogs(input){
 if(input?.schema!=="idealab.psico.public_official_country_markov.v1"||
   input.forecastsIssued!==0||input.prospectiveSkillVerified!==false||
   input.source?.dataset!=="UCDP OrganizedViolenceCY 26.1"||
   input.source?.license!=="CC BY 4.0"||input.source?.rowCount!==7132||
   !/^[0-9a-f]{64}$/i.test(input.source?.sha256||"")||
   !Array.isArray(input.catalogs)||input.catalogs.length!==2)
   throw Error("CATALOGO_PUBLICO_NO_ACREDITADO");
 const tmp=new Map();
 for(const c of input.catalogs){
   if(c.sourceClass!=="PUBLIC_OFFICIAL_INDEPENDENT_RECONSTRUCTION"||
     c.sourceSha256!==input.source.sha256||
     (c.origin!==2016&&c.origin!==2020)||tmp.has(c.origin))
     throw Error("COHORTE_PUBLICA_INCONSISTENTE");
   validateCountryCatalog(c);tmp.set(c.origin,c);
 }
 if(tmp.size!==2||![2016,2020].every(y=>tmp.has(y)))
   throw Error("ORIGENES_INCOMPLETOS");
 for(const [id,c] of tmp)catalogues.set(id,c);
 sourceNote="";
 return [...tmp.values()].map(c=>({origin:c.origin,countries:c.countries.length}));
}
export function renderHistoricalTree(state){
 const c=catalogues.get(Number(state.countryTreeOrigin))||catalogues.get(2020)||catalogues.get(2016);
 if(!c){
   return '<section class="panel historical-country-tree" aria-label="Árbol histórico por país">'+
     '<p class="notice info" role="status">'+esc(sourceNote||"Cargando países y modelos oficiales…")+'</p></section>';
 }
 const country=c.countries.find(x=>String(x.id)===String(state.countryTreeId))||
    c.countries.find(x=>x.name.toLowerCase().includes("spain"))||
    [...c.countries].sort((a,b)=>a.name.localeCompare(b.name,"es"))[0];
 const model=COUNTRY_MODELS.some(x=>x.id===state.countryTreeModel)?state.countryTreeModel:"country_shrinkage";
 const answer=QUESTIONS.find(x=>x[0]===state.countryTreeQuestion)||QUESTIONS[0];
 const timeline=historicalCountryTrajectory(c,country.id,model);
 const year=Number.isSafeInteger(state.countryTreeYear)&&state.countryTreeYear>=c.origin&&state.countryTreeYear<=2025?
   state.countryTreeYear:2025;
 const masses=timeline.levels[year-c.cutoff].distribution;
 const p=answer[2].reduce((v,s)=>v+masses[s],0);
 const options=(items,choice)=>items.map(([id,label])=>'<option value="'+esc(id)+'"'+
   (String(id)===String(choice)?' selected':'')+'>'+esc(label)+'</option>').join("");
 const names=[...c.countries].sort((a,b)=>a.name.localeCompare(b.name,"es")).map(x=>[x.id,x.name]);
 const models=COUNTRY_MODELS.map(x=>[x.id,x.label]);
 const origins=[...catalogues.values()].sort((a,b)=>a.origin-b.origin).map(x=>[x.origin,String(x.origin)]);
 const years=Array.from({length:c.maxHorizon},(_,i)=>[c.origin+i,String(c.origin+i)]);
 const branches=BRANCHES.map(([start,outcomes],group)=>`
  <li class="historic-branch-group">
   <strong>${year-1} · ${start}</strong>
   <ul aria-label="Estimaciones para ${year}">
    ${outcomes.map((label,offset)=>{
     const index=group*2+offset;
     const selected=answer[2].includes(index);
     return `<li class="historic-branch${selected?' selected':''}">
      <span>${label}${selected?'<span class="historic-branch-label"> · Sí</span>':''}</span>
      <strong>${pct(masses[index])}</strong>
     </li>`;
    }).join("")}
   </ul>
  </li>`).join("");
 const graph=renderVerifiedGeometry(timeline,year-c.origin+1,state.countryTreeSelection,false,true);
 return `<section class="panel historical-country-tree" data-country-tree aria-label="Árbol histórico por país">
  <div class="historic-country-controls">
   <label>País<select id="tree-country-select" aria-label="País">${options(names,country.id)}</select></label>
   <label>Año estudiado<select id="tree-country-year" aria-label="Año estudiado">${options(years,year)}</select></label>
  </div>
  <div class="historic-tree-summary">
   <h2>${answer[3](year)}</h2>
   <dl aria-label="Probabilidades estimadas por el modelo">
    <div><dt>Sí</dt><dd>${pct(p)}</dd></div>
    <div><dt>No</dt><dd>${pct(1-p)}</dd></div>
   </dl>
  </div>
  <section class="historic-branch-section" aria-labelledby="historic-branches-title">
   <h2 id="historic-branches-title">De ${year-1} a ${year}</h2>
   <p>Las ramas «Sí» suman la probabilidad mostrada.</p>
   <ul class="historic-branches">${branches}</ul>
  </section>
  <details id="tree-country-options" class="historic-details"${state.countryTreeOptionsOpen?' open':''}>
   <summary>Cambiar pregunta, origen o modelo</summary>
   <div class="historic-country-controls historic-advanced-controls">
    <label>Pregunta<select id="tree-country-question" aria-label="Pregunta">${options(QUESTIONS.map(q=>[q[0],q[1]]),answer[0])}</select></label>
    <label>Primer año estimado<select id="tree-country-origin" aria-label="Primer año estimado">${options(origins,c.origin)}</select></label>
    <label>Modelo<select id="tree-country-model" aria-label="Modelo">${options(models,model)}</select></label>
   </div>
  </details>
  <details id="tree-country-graph" class="historic-details"${state.countryTreeGraphOpen?' open':''}>
   <summary>Ver gráfico completo · ${c.origin}–2025</summary>
   <p>Último año de datos usados por el modelo: ${c.cutoff}. El gráfico puede desplazarse en horizontal.</p>
   <div class="future-graph-scroll" data-real-markov tabindex="0" role="region" aria-label="Gráfico histórico de ${esc(country.name)} desde ${c.cutoff} hasta 2025">${graph}</div>
  </details>
  <p class="historic-source">Fuente: <a href="https://ucdp.uu.se/downloads/" target="_blank" rel="noopener noreferrer">UCDP OrganizedViolenceCY 26.1</a> (CC BY 4.0). La edición de 2026 contiene datos revisados. Estar por debajo del umbral admite que haya violencia registrada.</p>
 </section>`;
}
