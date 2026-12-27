/* Simulator-only browser helpers; never shipped on the hardware target. */
window.SimulatorUI = {
  // Local HTTP supports random values even when the browser disables randomUUID.
  phoneLeaseId() {
    return Array.from(crypto.getRandomValues(new Uint8Array(16)),
      byte => byte.toString(16).padStart(2, '0')).join('');
  },
  // Match the requested physical-phone height; controls/chrome are additional. Window.open
  // takes content dimensions; resizeTo takes outer dimensions including chrome.
  phoneWindowSize({chromeWidth=Math.max(0,outerWidth-innerWidth),
                   chromeHeight=Math.max(0,outerHeight-innerHeight),
                   handleHeight=24,controlsHeight=46,handsetHeight=852*.7}={}) {
    const height=852+controlsHeight+7;
    const scale=Math.max(.1,Math.min(handsetHeight/852,(screen.availWidth-40-chromeWidth-4)/393,
      (screen.availHeight-40-chromeHeight-handleHeight-4)/height));
    const contentWidth=Math.ceil(393*scale+4);
    const contentHeight=Math.ceil(height*scale+handleHeight+4);
    return {scale,contentWidth,contentHeight,width:contentWidth+chromeWidth,
      height:contentHeight+chromeHeight};
  },
  // Bound polling by real time; explicit controls continue to call refresh directly.
  delay(fast) { return fast ? 1500 : 1000; },
  // Avoid overlapping requests while retaining fractional-second polling intervals.
  poll(refresh, fast) {
    const tick = async () => {
      if(this.isStopped)return;
      const started = performance.now();
      try { await refresh(); }
      finally { if(!this.isStopped)setTimeout(tick, Math.max(0, this.delay(fast()) - (performance.now() - started))); }
    };
    tick();
  },
  // Only deliberate editing can operate controls by keyboard; statistics stay passive.
  protectKeys() {
    let editor = null;
    document.addEventListener('pointerdown', event => {
      editor = event.target.closest('input:not([type=range]):not([type=checkbox]),textarea,select');
      if (!editor && document.activeElement?.matches('input,textarea,select')) document.activeElement.blur();
    }, true);
    addEventListener('blur', () => { editor = null; document.activeElement?.blur(); });
    document.addEventListener('keydown', event => {
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      if (editor && event.target === editor) return;
      if (event.key === 'Escape' && document.querySelector('dialog[open],[role=menu]:not([hidden])')) return;
      event.preventDefault(); event.stopImmediatePropagation();
    }, true);
  }
};

// Share only menu visibility across origins; an outside gesture dismisses without operating equipment.
(()=>{
  const owners=new Set();let localOpen=false,swallow=false,nativeSelect=null;
  // Enumerate windows using cross-origin-safe indexed access.
  const announce=data=>{const peers=[parent];for(let i=0;i<parent.length;i++)peers.push(parent[i]);for(const win of peers)if(win!==window)win.postMessage(data,'*')};
  // Custom menus own the next outside click, regardless of which pane receives it.
  const menus=()=>[...document.querySelectorAll('.fault-menu,#activity-menu:not([hidden])'),...(nativeSelect?[nativeSelect]:[])];
  // Publish transitions only, including native dropdown ownership.
  const publish=()=>{const open=menus().length>0;if(open!==localOpen){localOpen=open;announce({type:'simulator-menu-state',open})}};
  const close=()=>{nativeSelect?.blur();nativeSelect=null;document.querySelectorAll('.fault-menu').forEach(e=>e.remove());const menu=document.getElementById('activity-menu');if(menu)menu.hidden=true;document.getElementById('activity-choice')?.setAttribute('aria-expanded','false');publish()};
  addEventListener('pointerdown',event=>{const open=menus();if((open.length||owners.size)&&!open.some(menu=>menu.contains(event.target))){swallow=true;event.preventDefault();event.stopImmediatePropagation();owners.clear();close();announce({type:'dismiss-simulator-menus'})}else if(event.target.closest('select')){nativeSelect=event.target.closest('select');publish()}},true);
  addEventListener('pointerup',event=>{if(swallow){event.preventDefault();event.stopImmediatePropagation()}},true);
  addEventListener('click',event=>{if(swallow){swallow=false;event.preventDefault();event.stopImmediatePropagation()}},true);
  addEventListener('change',event=>{if(event.target===nativeSelect){nativeSelect=null;publish()}});
  addEventListener('pointercancel',()=>{swallow=false});
  addEventListener('message',event=>{if(event.data?.type==='simulator-menu-state'){if(event.data.open)owners.add(event.source);else owners.delete(event.source)}if(event.data?.type==='dismiss-simulator-menus'){owners.clear();close()}});
  announce({type:'simulator-menu-state',open:false});
  new MutationObserver(publish).observe(document.documentElement,{subtree:true,childList:true,attributes:true,attributeFilter:['hidden']});
})();

// Coordinate only simulator windows; never terminate a general browser process.
(()=>{
  const ui=window.SimulatorUI,owned=new Set();
  const channel=typeof BroadcastChannel==='function'?new BroadcastChannel('septic-simulator-lifecycle'):null;
  ui.trackWindow=win=>{if(win)owned.add(win);return win};
  ui.stopped=()=>{
    if(ui.isStopped)return;
    ui.isStopped=true;
    channel?.postMessage('stopped');
    for(let i=0;i<frames.length;i++)frames[i].postMessage({type:'simulator-stopped'},'*');
    for(const win of owned){try{win.close()}catch{}}
    dispatchEvent(new Event('simulator-stopped'));
    if(parent!==window)return;
    if(['/simulator','/phone','/phone-launch'].includes(location.pathname)){
      try{window.close()}catch{}
      document.title='Simulator stopped';
      const main=document.createElement('main'),heading=document.createElement('h1'),note=document.createElement('p');
      heading.textContent='Simulator stopped. You may close this window.';
      note.textContent='Start the simulator again to continue.';
      main.style.cssText='font:16px/1.5 system-ui;max-width:42rem;margin:3rem auto;padding:1rem';
      // Retain hidden nodes until the window closes so in-flight callbacks can finish safely.
      for(const child of document.body.children)child.style.setProperty('display','none','important');
      main.append(heading,note);document.body.append(main);
    }
  };
  if(channel)channel.onmessage=event=>{if(event.data==='stopped')ui.stopped()};
  addEventListener('message',event=>{if(event.data?.type==='simulator-stopped'&&(event.source===parent||event.source===opener))ui.stopped()});
})();
