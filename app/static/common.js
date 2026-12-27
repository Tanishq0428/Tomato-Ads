const $=s=>document.querySelector(s);
const css=v=>getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const inr=x=>'₹'+(Math.abs(x)>=1e7?(x/1e7).toFixed(2)+' cr':Math.abs(x)>=1e5?(x/1e5).toFixed(2)+' L':Math.round(x).toLocaleString('en-IN'));
const pct=x=>(x*100).toFixed(2)+'%';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const charts={};
function draw(id,type,labels,series,opts={}){
  if(typeof Chart==='undefined')return;
  charts[id]?.destroy();
  Chart.defaults.color=css('--ink2');Chart.defaults.borderColor=css('--line');
  const cols=[css('--s1'),css('--s2')];
  charts[id]=new Chart(document.getElementById(id),{type,data:{labels,datasets:series.map((s,i)=>({
      label:s.label,data:s.data,borderColor:s.color||cols[i],backgroundColor:s.fill?css('--band'):(s.color||cols[i]),fill:s.fill||false,
      borderWidth:type==='line'?(s.band?0:2):0,pointRadius:s.band?0:2,borderRadius:type==='bar'?4:0,borderDash:s.dash||[]}))},
    options:{responsive:true,maintainAspectRatio:false,animation:false,interaction:{mode:'index',intersect:false},indexAxis:opts.horizontal?'y':'x',
      plugins:{legend:{display:series.filter(s=>!s.band).length>1,labels:{filter:i=>!/range/.test(i.text)}}},scales:{y:{beginAtZero:type==='bar'},x:{grid:{display:false}}}}});
}
function table(el,head,rows){el.innerHTML='<table><thead><tr>'+head.map(h=>`<th>${esc(h)}</th>`).join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(c=>`<td>${esc(c)}</td>`).join('')+'</tr>').join('')+'</tbody></table>'}
