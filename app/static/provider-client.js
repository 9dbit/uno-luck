"use strict";
(() => {
 const original=window.fetch.bind(window),pendingKey='softtech_uno_launch',sessionKey='xdplay:uno-luck:session-id';
 let sessionId=sessionStorage.getItem(sessionKey)||'';sessionStorage.removeItem(pendingKey);
 const params=new URLSearchParams(location.hash.slice(1)),launch=params.get('xdplay_launch')||params.get('softtech_launch');
 if(launch){sessionId='';sessionStorage.removeItem(sessionKey);params.delete('xdplay_launch');params.delete('softtech_launch');history.replaceState(null,'',location.pathname+location.search+(params.size?'#'+params:''));localStorage.removeItem('uno_orbit_pending_v08');}
 let phase=1,roundId=null,display=null,bindDisplay=null;

 let walletFitInstalled=false,walletFitQueued=false;
 function fitWalletBalance(){
  if(!display)return;
  const balance=document.getElementById('wallet-balance'),readout=balance?.parentElement,plus=document.querySelector('#wallet-open .chip-plus');
  if(!balance||!readout||!plus)return;
  balance.title=balance.textContent;
  balance.style.removeProperty('font-size');
  const baseFont=parseFloat(window.getComputedStyle(balance).fontSize),box=readout.getBoundingClientRect();
  const available=Math.min(box.width-2,plus.getBoundingClientRect().left-box.left-4);
  if(!Number.isFinite(baseFont)||baseFont<=0||available<=0)return;
  const range=document.createRange();range.selectNodeContents(balance);
  const width=range.getBoundingClientRect().width;
  if(width>available)balance.style.setProperty('font-size',Math.max(1,Math.floor(baseFont*available/width*.98*10)/10)+'px','important');
 }
 function scheduleWalletFit(){
  if(walletFitQueued)return;
  walletFitQueued=true;requestAnimationFrame(()=>{walletFitQueued=false;fitWalletBalance();});
 }
 function enableWalletFit(){
  if(walletFitInstalled)return;
  const balance=document.getElementById('wallet-balance'),pill=document.getElementById('wallet-open');
  if(!balance||!pill)return;
  walletFitInstalled=true;document.documentElement.classList.add('xdplay-v2-display');
  new MutationObserver(scheduleWalletFit).observe(balance,{childList:true,subtree:true,characterData:true});
  if(typeof ResizeObserver==='function'){
   const observer=new ResizeObserver(scheduleWalletFit);observer.observe(pill);observer.observe(balance.parentElement);
  }
  window.addEventListener('resize',scheduleWalletFit);
  window.addEventListener('uno:boot-finished',scheduleWalletFit);
  document.fonts?.ready.then(scheduleWalletFit);
  document.fonts?.addEventListener('loadingdone',scheduleWalletFit);
  scheduleWalletFit();
 }
 const blockDisplay=error=>{window.XDPlayDisplayBlocked=true;document.querySelectorAll('#spin-btn,#auto-btn').forEach(x=>x.disabled=true);throw error;};
 async function bindEnvelope(envelope){
  try{
   if(!bindDisplay && Object.hasOwn(envelope,'xdplay_display_session'))bindDisplay=(await import('/assets/xdplay-sdk/native-display.mjs')).bindNativeDisplay;
   if(bindDisplay){display=bindDisplay(envelope,'uno-luck',display);window.XDPlayDisplay=display;if(display)enableWalletFit();}
  }catch(error){blockDisplay(error);}
 }
 const ready=(async()=>{
  const token=launch;
  if(token){const r=await original('/api/agency/launch',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-UNO-Client':'spin-ui'},body:JSON.stringify({token})});if(!r.ok)throw Error('Open this game from Soft Tech or your operator.');const d=await r.json();if(typeof d.session_id!=='string'||!d.session_id)throw Error('Invalid launch session');sessionId=d.session_id;sessionStorage.setItem(sessionKey,sessionId);}
  const r=await original('/api/agency/context',{credentials:'same-origin',cache:'no-store',headers:sessionId?{'X-XDPLAY-Session':sessionId}:{}});if(!r.ok)throw Error('Provider session missing. Relaunch from Soft Tech.');
  const d=await r.json();await bindEnvelope(d);const url=d.navigation?.home_url;
  if(url){const a=document.createElement('a');a.href=url;a.textContent='Back to operator';a.rel='noopener';a.setAttribute('aria-label','Return to operator');a.className='provider-return';document.body.append(a);}
 })();
 ready.catch(()=>{});
 window.fetch=async(input,init={})=>{
  const path=typeof input==='string'?input:input.url;
  if(!path.startsWith('/api/orbit'))return original(input,init);
  try{await ready;}catch(e){return new Response(JSON.stringify({detail:e.message}),{status:401,headers:{'Content-Type':'application/json'}});}
  if(window.XDPlayDisplayBlocked)return new Response(JSON.stringify({detail:'Display session invalid. Relaunch from your operator.'}),{status:409,headers:{'Content-Type':'application/json'}});
  if(display){try{display.render('0');}catch(error){blockDisplay(error);}}
  const target=path.replace('/api/orbit','/api/agency'),options={...init,headers:new Headers(init.headers||{})};
  if(sessionId)options.headers.set('X-XDPLAY-Session',sessionId);
  if(target.endsWith('/pick')){
   const p=JSON.parse(init.body||'{}');let saved;try{saved=JSON.parse(localStorage.getItem('uno_orbit_pending_v08')||'null');}catch{}
   const expected=saved?.id===p.request_id?saved.expected:phase;
   options.body=JSON.stringify({...p,expected_phase:expected,round_id:expected>1?roundId:null});
  }
  const response=await original(target,options);
  if(response.ok){const d=await response.clone().json();if(d.account)await bindEnvelope(d.account);if(d.round&&!d.round.complete){phase=d.round.picked+1;roundId=d.round.id;}else{phase=1;roundId=null;}}
  return response;
 };
 const style=document.createElement('link');style.rel='stylesheet';style.href='/assets/provider.css';style.addEventListener('load',scheduleWalletFit);document.head.append(style);
})();
