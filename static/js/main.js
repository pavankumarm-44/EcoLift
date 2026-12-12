'use strict';
if('serviceWorker' in navigator)window.addEventListener('load',()=>navigator.serviceWorker.register('/sw.js').catch(()=>{}));
document.addEventListener('DOMContentLoaded',()=>{
 const nav=document.querySelector('#site-nav'), menu=document.querySelector('.menu-toggle');
 menu?.addEventListener('click',()=>{const open=nav.classList.toggle('open');menu.setAttribute('aria-expanded',String(open));});
 document.addEventListener('submit',e=>{if(e.target.matches('form[data-confirm]')&&!window.confirm(e.target.dataset.confirm))e.preventDefault();});
 const f=document.querySelector('#booking-form');if(!f)return;
 const $=id=>document.getElementById(id),fmt=n=>new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR'}).format(n);
 const categories=[...f.querySelectorAll('input[name="waste_types"]')], service=$('service-type'),unit=$('quantity-unit'),value=$('quantity-value'),rec=$('recurrence'),occ=$('occurrences'),slot=$('slot'),day=$('pickup-date');
 const round=n=>Math.round((n+Number.EPSILON)*100)/100;
 const chosen=()=>categories.filter(el=>el.checked);
 let validQuote=false;
 function price(){
  const cs=chosen(),s=service.selectedOptions[0],u=unit.selectedOptions[0];if(!s||!u)return;
  const q=Number(value.value),kg=round(round(q)*Number(u.dataset.factor)),cents=Math.round(kg*100),n=cs.length,fee=Number(s.dataset.fee),repeat=rec&&rec.value!=='once';if(occ)occ.disabled=!repeat;
  const count=repeat?Number(occ.value):1,valid=n>0&&n<=4&&Number.isFinite(q)&&q>0&&kg>0&&cents>=n&&kg<=(service.value==='bulk'?1000:100);
  const needsReview=cs.some(c=>['ewaste','bulky'].includes(c.value))&&service.value==='standard';validQuote=valid&&!needsReview;
  let subtotal=0;const lines=[];if(valid){cs.forEach((c,i)=>{const weight=(Math.floor(cents/n)+(i<cents%n?1:0))/100,charge=Math.floor((Math.round(weight*100)*Math.round(Number(c.dataset.rate)*100)+50)/100)/100;subtotal+=charge;const p=document.createElement('p');p.textContent=`${c.dataset.name} · ${weight.toFixed(2)} kg · ${fmt(charge)}`;lines.push(p);});}
  const total=round(Math.max(Number(f.dataset.minimum),subtotal+fee));
  if($('wizard-next')&&!$('wizard-next').hidden&&$('wizard-label').textContent==='Step 1 of 3')$('wizard-next').disabled=!validQuote;
  $('quote-breakdown').replaceChildren(...lines);$('quote-categories').textContent=n;$('quote-total').textContent=valid?fmt(total):'—';$('quote-weight').textContent=valid?kg.toFixed(2)+' kg':'—';$('quote-subtotal').textContent=valid?fmt(subtotal):'—';$('quote-fee').textContent=fmt(fee);$('quote-series').textContent=valid&&count>0?fmt(total*count):'—';
  $('quote-warning').textContent=!valid?'Select 1–4 categories and a supported weight.':needsReview?'Select special or bulk service for this category.':'Estimate only; staff review may be required.';
  $('category-note').textContent=cs.length?cs.map(c=>c.dataset.note).filter(Boolean).join(' · '):'Separate waste safely. Sanitary or hazardous materials are not currently accepted.';
  f.querySelectorAll('[data-size-kg]').forEach(btn=>btn.setAttribute('aria-pressed',String(unit.value==='kg'&&Number(btn.dataset.sizeKg)===q)));
 }
 categories.forEach(c=>c.addEventListener('change',()=>{if(chosen().length>4){c.checked=false;alert('Choose up to four categories.');}price();}));
 [service,unit,value,rec,occ].filter(Boolean).forEach(el=>{el.addEventListener('input',price);el.addEventListener('change',price);});
 f.querySelectorAll('[data-size-kg]').forEach(btn=>btn.addEventListener('click',()=>{unit.value='kg';value.value=btn.dataset.sizeKg;price();}));price();
 let availabilitySeq=0;async function availability(){const seq=++availabilitySeq;const note=$('availability-note'),selected=slot.value;note.textContent='Checking availability…';try{const endpoint=new URL(f.dataset.availability,location.origin);endpoint.searchParams.set('date',day.value);if(f.dataset.editId)endpoint.searchParams.set('exclude',f.dataset.editId);const res=await fetch(endpoint,{cache:'no-store',credentials:'same-origin'});if(!res.ok)throw new Error();const data=await res.json();if(seq!==availabilitySeq)return;slot.replaceChildren();data.slots.forEach(item=>{const opt=new Option(`${item.slot} · ${item.remaining?item.remaining+' available':'Unavailable'}`,item.slot);opt.disabled=!item.remaining;slot.add(opt);});if(Array.from(slot.options).some(o=>o.value===selected&&!o.disabled))slot.value=selected;else{const next=Array.from(slot.options).find(o=>!o.disabled);if(next)slot.value=next.value;else slot.selectedIndex=-1;}note.textContent=slot.selectedIndex<0?'No slots available. Choose another date.':'Availability is confirmed again when you submit.';}catch(e){if(seq!==availabilitySeq)return;note.textContent='Availability could not be loaded. The server will validate your slot.';}}
 day.addEventListener('change',availability);availability();
 const photos=$('photos'),previews=$('photo-previews');let urls=[];photos.addEventListener('change',()=>{urls.forEach(URL.revokeObjectURL);urls=[];previews.replaceChildren();const files=Array.from(photos.files);if(files.length>3||files.some(x=>x.size===0||x.size>4*1024*1024||!['image/jpeg','image/png','image/webp'].includes(x.type))){photos.setCustomValidity('Choose up to 3 JPEG, PNG or WebP photos, each 1 byte–4 MB.');photos.reportValidity();return;}photos.setCustomValidity('');files.forEach(file=>{const img=document.createElement('img'),url=URL.createObjectURL(file);urls.push(url);img.src=url;img.alt='Selected waste photo';previews.append(img);});});
 let step=1;const steps=[...f.querySelectorAll('[data-step]')],back=$('wizard-back'),next=$('wizard-next'),submit=$('submit-booking');
 function show(n,scroll=true){step=n;steps.forEach(el=>el.hidden=Number(el.dataset.step)!==n);back.hidden=n===1;next.hidden=n===3;next.disabled=n===1&&!validQuote;submit.hidden=n!==3;$('wizard-label').textContent=`Step ${n} of 3`;$('wizard-name').textContent=['Waste & quantity','Pickup location','Date & time'][n-1];f.querySelectorAll('.wizard-bars span').forEach((el,i)=>el.classList.toggle('active',i<n));if(scroll)f.scrollIntoView({block:'start',behavior:'smooth'});}
 function validStep(n){if(n===1&&!validQuote){$('quote-warning').scrollIntoView({block:'center'});alert($('quote-warning').textContent);return false;}if(n===2&&service.value!=='standard'&&f.elements.special_instructions.value.trim().length<5){f.elements.special_instructions.focus();alert('Describe special or bulk materials in the collection instructions.');return false;}const invalid=[...steps[n-1].querySelectorAll('input,select,textarea')].find(el=>!el.checkValidity());if(invalid){invalid.reportValidity();return false;}return true;}
 f.noValidate=true;next.addEventListener('click',()=>{if(validStep(step))show(step+1);});back.addEventListener('click',()=>show(step-1));f.addEventListener('submit',e=>{if(step!==3){e.preventDefault();if(validStep(step))show(step+1);return;}for(let n=1;n<=3;n++){show(n,false);if(!validStep(n)){e.preventDefault();return;}}show(3,false);submit.disabled=true;});show(1,false);
});
