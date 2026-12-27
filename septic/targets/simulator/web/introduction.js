/* A bounded orientation view over the ordinary simulator and actual virtual SMS inbox. */
(()=>{
 const byId=id=>document.getElementById(id);
 let busy=false,episode=null,priorActive=false,inlinePhone=false,orientation=-1,lastState=null;
 // Arriving from the Preview's Explore action skips the welcome and opens tour step 1 once.
 let tourRequested=new URLSearchParams(location.search).has('tour');
 const tour=[
  ["Our Shared System","These are our homes, the tanks near the lake, and the mountainside Sand Filter. This working model follows our system’s layout and operation so you can watch wastewater move through it.","system"],
  ["What’s Happening Underground","The tank holds wastewater from our homes. Its floats rise and fall with the water, and the pumps move wastewater uphill for further treatment.","tank"],
  ["The Controller We Already Have","This models the real control panel near our homes, including its pump switches, timing and indicator lights. It operates the pumps independently of the proposed monitor.","panel"],
  ["The Proposed Addition","This monitor watches the septic equipment and sends text messages when it detects a possible problem. It observes the system; it cannot operate the pumps.","monitor"],
  ["What You Would See on Your Phone","This simulated cellphone sends and receives the monitor’s actual messages. Scroll here to see the kinds of messages the monitors send.","phone"]
 ];
 const previewSteps=5,stepTotal=previewSteps+tour.length;
 const copy={
  welcome:[0,'Explore Our Shared Septic System','Take a short tour of our system and the proposed monitors. Then try things for yourself.','','Let’s Get Started!'],
  overview:[0,'Now it’s your turn!','Explore the model and see what happens when something goes wrong.',[
   'Click equipment and move switches. See what happens when things fail, and try restoring them.',
   'Use Speed to make things happen faster.',
   'Use the virtual cellphone to send and receive monitor texts.'
  ],'Start exploring →']
 };

 // Size the embedded viewport to the phone itself rather than letterboxing it.
 function fitTourPhone(){const box=byId('intro-phone');if(box.hidden)return;const compact=matchMedia('(max-width:580px)').matches,focus=document.body.classList.contains('intro-phone-focus');const bottom=focus&&innerWidth<=700?320:12;const available=compact?Math.min(660,innerHeight*.85):Math.max(120,innerHeight-box.getBoundingClientRect().top-bottom);const limit=document.body.classList.contains('intro-orientation')?Math.min(310,innerWidth*.42):(innerWidth<=800?286:340);const width=Math.min(compact?Math.min(393,innerWidth*.96):limit,available*393/852);box.style.width=width+'px';box.style.height=(width*852/393)+'px';box.style.bottom='auto';}
 window.addEventListener('resize',()=>{byId('intro-phone').style.width='';fitTourPhone()});
 // Render named controls as inert references, not extra clickable buttons.
 function buttonReference(node,text){const pattern=/(New Cellphone|Clock|Speed|Guides|Home Occupancy|Config|Reset|Exit|Done|Next)/g;let end=0;for(const match of text.matchAll(pattern)){node.append(document.createTextNode(text.slice(end,match.index)));const ref=document.createElement('span');ref.className='button-reference';ref.textContent=match[0];node.append(ref);end=match.index+match[0].length}node.append(document.createTextNode(text.slice(end)))}
 // Send only the existing simulator-owned introduction actions.
 async function action(value,automatic=false,previewEpisode){
  if(busy)return;busy=true;byId('intro-action').disabled=true;byId('intro-exit').disabled=true;
  const handsetHeight=phoneReferenceHeight(),size=SimulatorUI.phoneWindowSize({handsetHeight});
  const popup=value==='finish'?SimulatorUI.trackWindow(window.open('about:blank','_blank','popup=yes,resizable=yes,width='+size.contentWidth+',height='+size.contentHeight)):null;
  try{const response=await fetch('/api/introduction',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:value,automatic,episode:previewEpisode})});const state=await response.json();if(!response.ok)throw Error(state.error||'Could not change the introduction');render(state);if(value==='finish'){const url=new URL('/phone?view=phone&window=compact&introduction_handoff=1',location.href);url.searchParams.set('phone',state.phone);url.searchParams.set('handset_height',handsetHeight);if(popup){popup.location=url.href;popup.opener=null}else{inlinePhone=true;byId('intro-phone').hidden=false;byId('intro-handset').src=url.href;byId('intro-phone').classList.add('handoff-phone')}}if(value==='leave')location.reload()}
  catch(error){if(popup)popup.close();byId('intro-error').textContent=error.message;byId('intro-action').disabled=false}
  finally{busy=false;byId('intro-exit').disabled=false;byId('intro-action').disabled=byId('intro-action').dataset.wait==='true'}
 }
 // Update text and values in place; do not recreate the phone or move controls on each poll.
 function render(state){
  if(!state)return;
  // Polling a second tab has no authority to close the shared Preview.
  const previewActive=state.active&&state.mode==='preview',notice=byId('preview-in-use');
  document.body.classList.toggle('preview-in-use',previewActive);
  notice.hidden=!previewActive;
  if(previewActive){
   for(const dialog of document.querySelectorAll('dialog[open]'))dialog.close();
   byId('preview-return').onclick=()=>{if(confirm('End the Preview and open the full simulator?'))action('leave',false,state.episode)};
   return;
  }
  if(tourRequested&&state.active&&state.phase==='welcome'){tourRequested=false;orientation=0;history.replaceState(null,'',location.pathname)}
  requestAnimationFrame(fitTourPhone);
  lastState=state;
  if(!state.active)orientation=-1;
  if(state.pending&&!state.active&&!busy){action('start',true);return}
  const prelude=state.active&&state.phase==='welcome';
  const touring=prelude&&orientation>=0,welcome=prelude&&!touring;
  document.body.classList.toggle('intro-orientation',touring);
  document.body.classList.toggle('intro-phone-focus',touring&&tour[orientation][2]==='phone');
  document.body.classList.toggle('introduction',state.active);
  byId('intro-card').hidden=!state.active;byId('intro-phone').hidden=(!state.active&&!inlinePhone)||(prelude&&(!touring||tour[orientation][2]!=='phone'));
  document.body.classList.toggle('intro-overview',state.active&&state.phase==='overview');
  byId('intro-preview').hidden=!welcome;
  byId('intro-system-image').hidden=!welcome;
  document.body.classList.toggle('intro-welcome',welcome);
  const svg=byId('water-view').querySelector('svg');
  if(state.active){
   if(!priorActive){svg.dataset.overview=svg.getAttribute('viewBox');svg.setAttribute('viewBox','-210 -30 350 165')}
   if((state.phase!=='welcome'||touring)&&episode!==state.episode){episode=state.episode;byId('intro-handset').src='/phone?view=phone&introduction=1&phone='+encodeURIComponent(state.phone)}
   const text=touring?[0,tour[orientation][0],tour[orientation][1],'','Next →']:welcome?copy.welcome:copy.overview;
   const step=touring?previewSteps+orientation+1:0;
   byId('intro-step').textContent=step?'Step '+step+' of '+stepTotal:welcome?'Welcome':'';byId('intro-step').hidden=state.phase==='overview';byId('intro-exit').hidden=false;byId('intro-title').textContent=text[1];byId('intro-text').textContent=text[2];const instruction=Array.isArray(text[3])?'':text[3];const note=byId('intro-instruction');if(note.dataset.copy!==instruction){note.replaceChildren();buttonReference(note,instruction);note.dataset.copy=instruction};const list=byId('intro-bullets');const key=JSON.stringify(text[3]);if(list.dataset.copy!==key){list.replaceChildren();for(const line of Array.isArray(text[3])?text[3]:[]){const li=document.createElement('li');buttonReference(li,line);list.append(li)}list.dataset.copy=key}list.hidden=!Array.isArray(text[3]);byId('intro-action').textContent=text[4];byId('intro-action').hidden=!text[4];
   const waiting=state.phase==='welcome'&&!state.ready;
   byId('intro-action').dataset.wait=String(waiting);byId('intro-action').disabled=busy||waiting;
   byId('intro-progress').textContent=state.phase==='welcome'?state.ready?'':'Preparing the example…':'';
   const back=byId('intro-back');
   back.hidden=!touring;
   back.onclick=()=>{orientation--;render(state);if(back.hidden)byId('intro-action').focus()};
   byId('intro-legend').hidden=true;
   for(const handle of document.querySelectorAll('#water-view [role=slider]'))handle.style.display=state.phase==='overview'?'':'none';
   svg.setAttribute('viewBox',state.phase==='overview'||touring?svg.dataset.overview:'-210 -30 350 165');
   byId('intro-action').onclick=()=>{
    if(prelude&&orientation<tour.length-1){orientation++;render(state);return}
    orientation=-1;
    action(state.phase==='welcome'?'overview':'finish');
   };
  }else if(priorActive){for(const handle of document.querySelectorAll('#water-view [role=slider]'))handle.style.display='';svg.setAttribute('viewBox',svg.dataset.overview||'-200 0 1350 115');byId('intro-handset').src='about:blank';episode=null}
  highlight(touring?tour[orientation][2]:null);
  priorActive=state.active;
 }
 // Outline real displayed equipment, including elements inside the station frame.
 function highlight(kind){
  const mark=byId('intro-spotlight');mark.toggleAttribute('hidden',!kind);if(!kind)return;
  let boxes=[];const frame=byId('local-frame'),origin=frame.getBoundingClientRect();
  if(kind==='system')boxes=[byId('water-view').getBoundingClientRect()];
  else if(kind==='phone')boxes=[byId('intro-phone').getBoundingClientRect()];
  else {const selectors=kind==='tank'?['#float-panel','#motor-panel']:kind==='panel'?['#panel-logic']:['.toolbar'];
   for(const selector of selectors){const element=frame.contentDocument?.querySelector(selector);if(element){const r=element.getBoundingClientRect();boxes.push({left:origin.left+r.left,top:origin.top+r.top,right:origin.left+r.right,bottom:origin.top+r.bottom})}}
  }
  if(kind==='tank'){const tank=byId('water-view').querySelector('.tank-outline');if(tank)boxes.push(tank.getBoundingClientRect())}
  if(!boxes.length){mark.setAttribute('hidden','');return}
  const rectangles=boxes.map(r=>({x:Math.max(2,r.left-3),y:Math.max(2,r.top-3),right:Math.min(innerWidth-2,r.right+3),bottom:Math.min(innerHeight-2,r.bottom+3)}));
  const key=JSON.stringify([innerWidth,innerHeight,rectangles]);if(mark.dataset.boxes===key)return;mark.dataset.boxes=key;
  mark.setAttribute('viewBox',`0 0 ${innerWidth} ${innerHeight}`);mark.replaceChildren();
  const ns='http://www.w3.org/2000/svg',shade=document.createElementNS(ns,'path');
  shade.setAttribute('d',`M0 0H${innerWidth}V${innerHeight}H0Z`+rectangles.map(r=>`M${r.x} ${r.y}H${r.right}V${r.bottom}H${r.x}Z`).join(''));
  shade.setAttribute('fill-rule','evenodd');shade.setAttribute('fill','#102536a6');mark.append(shade);
  for(const r of rectangles){const outline=document.createElementNS(ns,'rect');for(const [name,value] of Object.entries({x:r.x,y:r.y,width:Math.max(0,r.right-r.x),height:Math.max(0,r.bottom-r.y),rx:7,fill:'none',stroke:'#75d4e3','stroke-width':3}))outline.setAttribute(name,value);mark.append(outline)}

 }
 // Recompute only the overlay when browser layout changes; never resize its window.
 window.addEventListener('resize',()=>{if(lastState)render(lastState)});
 byId('intro-exit').onclick=()=>action('leave');
 window.renderIntroduction=render;
})();
