'use strict';
// Installation detection is browser-dependent. Standalone and appinstalled are authoritative;
// the local hint covers other browser tabs and is cleared if a new install prompt arrives.
let ecoInstallPrompt=null;let ecoInstallHint=false;
try{ecoInstallHint=localStorage.getItem('ecolift-installed')==='yes';}catch(e){}
const standalone=()=>matchMedia('(display-mode: standalone)').matches||matchMedia('(display-mode: fullscreen)').matches||navigator.standalone===true;
function updateInstall(){document.querySelectorAll('[data-install]').forEach(el=>el.hidden=standalone()||ecoInstallHint);}
function installed(value){ecoInstallHint=value;try{if(value)localStorage.setItem('ecolift-installed','yes');else localStorage.removeItem('ecolift-installed');}catch(e){}updateInstall();}
window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();ecoInstallPrompt=e;installed(false);});
window.addEventListener('appinstalled',()=>{ecoInstallPrompt=null;installed(true);});
window.addEventListener('storage',e=>{if(e.key==='ecolift-installed'){ecoInstallHint=e.newValue==='yes';updateInstall();}});
matchMedia('(display-mode: standalone)').addEventListener?.('change',updateInstall);
document.addEventListener('DOMContentLoaded',()=>{
 if(standalone())installed(true);else updateInstall();
 if(navigator.getInstalledRelatedApps)navigator.getInstalledRelatedApps().then(apps=>{if(apps.some(a=>a.platform==='webapp'))installed(true);}).catch(()=>{});
 document.addEventListener('click',async e=>{const btn=e.target.closest('[data-install]');if(!btn)return;if(ecoInstallPrompt){const p=ecoInstallPrompt;ecoInstallPrompt=null;try{await p.prompt();const choice=await p.userChoice;if(choice.outcome==='accepted'&&standalone())installed(true);}catch(err){document.querySelector('#install-help')?.showModal();}}else document.querySelector('#install-help')?.showModal();});
 const main=document.querySelector('#main[data-authenticated]');if(!main)return;
 // Only poll read-oriented portal pages; do not replace a tracking or booking form.
 const path=main.dataset.livePath||location.pathname;
 if(!(/^\/(dashboard|admin(?:\/operations|\/finance|\/support|\/worker-reports|\/logistics)?|worker(?:\/history|\/cash)?|account\/(orders|impact)|support|notifications|bookings\/\d+|payments\/\d+)\/?$/.test(path)))return;
 const note=document.createElement('div');note.className='live-indicator';note.setAttribute('role','status');note.textContent='● Live updates';main.prepend(note);
 let previous=main.dataset.revision||'',working=false,dirty=false,pending=false,failures=0,lastRefresh=Date.now();
 const mark=e=>{if(e.target.closest('#main form'))dirty=true;};document.addEventListener('input',mark);document.addEventListener('change',mark);
 function showPending(){note.replaceChildren(document.createTextNode('Updates available. Finish your current changes or '));const b=document.createElement('button');b.type='button';b.className='link-button';b.textContent='load updates';b.addEventListener('click',()=>{if(confirm('Discard unsaved form changes and load the latest records?')){dirty=false;refresh();}});note.append(b);}
 async function refresh(){if(working||document.hidden)return;working=true;try{const res=await fetch(location.href,{cache:'no-store',credentials:'same-origin'});if(!res.ok||res.redirected){if(res.redirected&&new URL(res.url).origin===location.origin)location.assign(res.url);return;}const doc=new DOMParser().parseFromString(await res.text(),'text/html'),next=doc.querySelector('#main[data-authenticated]');if(!next)return;if(dirty||main.contains(document.activeElement)&&document.activeElement.matches('input,select,textarea,button')){pending=true;showPending();return;}const oldFocus=document.activeElement;main.replaceChildren(...next.childNodes);main.prepend(note);note.textContent='● Live updates';pending=false;lastRefresh=Date.now();updateInstall();if(oldFocus===main)main.focus();}catch(e){note.textContent='Connection interrupted · retrying';}finally{working=false;}}
 async function tick(){if(working||document.hidden)return;try{working=true;const res=await fetch('/api/portal-revision',{cache:'no-store',credentials:'same-origin'});if(res.redirected){location.assign(res.url);return;}if(!res.ok)throw new Error();const data=await res.json();failures=0;const changed=previous!==data.revision;previous=data.revision;working=false;if(changed||(path==='/admin/logistics'&&Date.now()-lastRefresh>=20000))pending=true;if(pending){if(dirty){pending=true;showPending();}else await refresh();}else if(!dirty)note.textContent='● Live updates';}catch(e){failures++;note.textContent='Connection interrupted · retrying';}finally{working=false;}}
 async function loop(){await tick();setTimeout(loop,document.hidden?5000:Math.min(1000*(2**Math.min(failures,4)),16000));}
 loop();document.addEventListener('visibilitychange',()=>{if(!document.hidden)tick();});
});
