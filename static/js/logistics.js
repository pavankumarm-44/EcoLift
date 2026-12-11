/* Explicit foreground-only device location sharing. No coordinates are fabricated. */
(() => {
  const root = document.querySelector('[data-gps-root]');
  if (!root) return;
  const start = root.querySelector('[data-gps-start]');
  const stop = root.querySelector('[data-gps-stop]');
  const consent = root.querySelector('[data-gps-consent]');
  const status = root.querySelector('[data-gps-status]');
  let active = false, token = '', timer = null, generation = 0;
  const say = (message) => { status.textContent = message; };
  const send = async (action, fields = {}, keepalive = false) => {
    const body = new URLSearchParams({ csrf_token: root.dataset.csrf, action, ...fields });
    const controller = new AbortController();
    const timeout = keepalive ? null : setTimeout(() => controller.abort(), 12000);
    let response;
    try { response = await fetch(root.dataset.endpoint, { method: 'POST', body, credentials: 'same-origin', cache: 'no-store', keepalive, signal: controller.signal }); }
    finally { if(timeout)clearTimeout(timeout); }
    if (!response.headers.get('content-type')?.includes('application/json')) throw new Error('Sign in again or refresh this page.');
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Location sharing is unavailable.');
    return data;
  };
  const revoke = async (shareToken) => {
    if (!shareToken) return true;
    try { await send('stop', { token: shareToken }, true); return true; }
    catch { return false; }
  };
  const end = async (message = 'Sharing stopped.', quiet = false) => {
    active = false; generation++; clearTimeout(timer); timer = null;
    const previous = token; token = '';
    start.disabled = false; stop.disabled = true; consent.disabled = false; consent.checked = false;
    if (!quiet) say(message);
    const revoked = await revoke(previous);
    if (!quiet && !revoked && !active) say('Updates stopped. The server could not confirm removal; the old reading will become unavailable after two minutes.');
  };
  const getPosition = () => new Promise((resolve, reject) => {
    navigator.geolocation.getCurrentPosition(resolve, reject, { enableHighAccuracy: true, maximumAge: 0, timeout: 15000 });
  });
  const sample = async (id) => {
    if (!active || id !== generation) return;
    // Never request a reading in a background/hidden document.
    if (document.hidden) { await end('Sharing stopped when the page became hidden.'); return; }
    try {
      const position = await getPosition();
      if (!active || id !== generation || document.hidden) return;
      const data = await send(token ? 'update' : 'start', {
        token, consent: 'yes', lat: String(position.coords.latitude), lon: String(position.coords.longitude),
        accuracy: String(position.coords.accuracy), captured_ms: String(position.timestamp)
      });
      if (!active || id !== generation) { if (data.token) await revoke(data.token); return; }
      if (data.token) token = data.token;
      say(data.skipped ? 'Sharing active; waiting for the next fresh reading.' : `Sharing active · last device reading ${new Date(position.timestamp).toLocaleTimeString()}.`);
      timer = setTimeout(() => sample(id), 25000);
    } catch (error) {
      if (!active || id !== generation) return;
      await end(error?.message ? `Sharing stopped: ${error.message}` : 'Sharing stopped: device location unavailable.');
    }
  };
  start.addEventListener('click', () => {
    if (active) return;
    if (!consent.checked) { say('Please read and check the consent statement first.'); return; }
    if (!window.isSecureContext || !navigator.geolocation) { say('Location sharing requires HTTPS and a supported device browser.'); return; }
    active = true; generation++; start.disabled = true; stop.disabled = false; consent.disabled = true;
    say('Requesting device location permission…'); sample(generation);
  });
  stop.addEventListener('click', () => end());
  document.addEventListener('visibilitychange', () => { if (document.hidden && active) end('Sharing stopped when the page became hidden.'); });
  window.addEventListener('pagehide', () => { if (active) end('Sharing stopped.', true); });
})();

// Poll only the authorized tracking snapshot. Clear the stale display on errors.
(() => {
  const root = document.querySelector('[data-tracking-root]');
  if (!root) return;
  const state=root.querySelector('[data-tracking-state]'), eta=root.querySelector('[data-tracking-eta]'), estimate=root.querySelector('[data-tracking-estimate]'), map=root.querySelector('[data-tracking-map]'), mapWrap=root.querySelector('[data-tracking-map-wrap]');
  let running=false, serial=0, expiryTimer=null;
  const clear=(message) => {
    clearTimeout(expiryTimer);
    state.textContent=message; eta.hidden=true; eta.textContent=''; estimate.hidden=true;
    if(map){mapWrap.hidden=true;map.removeAttribute('href');}
  };
  const expireAfter=(seconds) => {
    clearTimeout(expiryTimer);
    expiryTimer=setTimeout(()=>clear('The previous reading expired. Waiting for a fresh location.'),Math.max(0,Math.min(120,Number(seconds)||0)*1000-1000));
  };
  if(Number(root.dataset.freshFor)>0)expireAfter(root.dataset.freshFor);else clear('No fresh shared worker position. An ETA is unavailable.');
  const refresh=async () => {
    if(document.hidden||running)return;
    running=true; const id=++serial;
    const controller=new AbortController(); const timeout=setTimeout(()=>controller.abort(),10000);
    try {
      const response=await fetch(root.dataset.statusUrl,{cache:'no-store',credentials:'same-origin',signal:controller.signal});
      if(!response.ok)throw new Error();
      const data=await response.json();
      if(document.hidden||id!==serial)return;
      if(!data.live){clear('No fresh shared worker position. An ETA is unavailable.');return;}
      state.textContent=`Fresh device reading captured ${data.sample_time} UTC.`;
      eta.hidden=!data.eta; estimate.hidden=!data.eta; eta.textContent=data.eta?`${data.eta.low}–${data.eta.high} min`:'';
      if(!data.eta)state.textContent+=' ETA unavailable until pickup coordinates are confirmed.';
      if(map){if(typeof data.location_link==='string'&&data.location_link.startsWith('https://www.google.com/maps/search/?')){map.href=data.location_link;mapWrap.hidden=false;}else{mapWrap.hidden=true;map.removeAttribute('href');}}
      expireAfter(data.fresh_for_seconds);
    }catch{if(!document.hidden&&id===serial)clear('Unable to refresh. Location and ETA are unavailable.');}
    finally{clearTimeout(timeout);running=false;}
  };
  document.addEventListener('visibilitychange',()=>{if(document.hidden){serial++;clear('Tracking paused while the page is hidden.');}else refresh();});
  refresh();setInterval(refresh,20000);
})();
