"use strict";
const el = id => document.getElementById(id);
const group = el("group"), channel = el("channel");
const run = el("run"), next = el("next"), back = el("back");
const solo = ["solo", "Solo", "Check the selected input and its release."];
const others = ["others", "Other 11", "Expect near zero on the selected wire."];
const all = ["all", "All 12", "Read just before release, then check OFF."];
const tests = [
  [["solo","Solo","With the 10 kΩ test resistor, expect about 1.9 V."], others],
  [["solo","Solo","Measure across the selected 390 Ω resistor."], ["all","All 12","Read the same resistor just before release."]],
  [all], [["solo","Solo","Expect about 114 V."], others, all],
  [["solo","Solo","Only the selected DAS input should turn on."], all], [solo],
  [["base","IN6 + IN8","Verify IN6 and IN8 before adding IN0."],
   ["add","Add IN0","Verify IN0, IN6 and IN8 before removing IN0."],
   ["remove","Remove IN0","Check IN6 and IN8, then STOP."]]
];
for (let i=0; i<12; i++) channel.add(new Option("IN"+i+"  ·  K"+(i+1)+"  ·  R"+(i+59), i));
let index=0, state=null, fresh=0, busy=false, serial=0, lastRun=false;
const sequence=()=>group.selectedIndex===6;
const rows=()=>tests[group.selectedIndex];
const item=()=>rows()[index];
const valid=()=>state && performance.now()-fresh<2500;
function resetSelection() { index=0; lastRun=false; draw(); }
function draw() {
  const online=valid(), active=online && state.phase!=="off";
  const locked=!online || busy || active;
  const phase=active?state.phase:"off", special=sequence();
  const transition=special && (phase==="base" || phase==="add");
  const target=special && active?rows().findIndex(row=>row[0]===phase):index;
  const current=target<0?0:target;
  const [,title,hint]=rows()[current];
  group.disabled=locked;
  channel.disabled=locked || special || group.selectedIndex===2;
  back.disabled=locked || index===0 || special;
  next.disabled=locked || special || index+1>=rows().length;
  run.disabled=!online || busy || (active && !transition);
  el("count").textContent="Check "+(current+1)+" of "+rows().length;
  el("title").textContent=title;
  el("hint").textContent=hint;
  run.textContent=transition?rows()[current+1][1]:(lastRun?"Repeat · ":"Run · ")+title;
  el("live").classList.toggle("active", !!active);
  el("state").textContent=!online?"Connection unconfirmed":active?
    "Commanded on · "+Math.ceil(state.left/1000)+" s left":"All commands off";
  const pins=online?Array.from({length:12},(_,n)=>n).filter(n=>state.word & (1<<n)):[];
  el("detail").textContent=!online?"If in doubt, cut J1 first. Check the fixture.":active?
    "IN "+pins.join(", "):"30 s maximum per run.";
}
function accept(data) {
  if (state && state.boot!==data.boot) el("note").textContent="Pico restarted. Verify the clips and channel.";
  state=data; fresh=performance.now(); draw();
}
async function request(action) {
  const ticket=++serial;
  const controller=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),2000);
  try {
    const options={signal:controller.signal, cache:"no-store"};
    if(action) {
      const body=action==="stop"?{action}:{action, channel:Number(channel.value),
        boot:state.boot, revision:state.revision, tick:state.tick};
      Object.assign(options,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
    }
    const response=await fetch(action?"/api/control":"/api/live",options);
    const data=await response.json();
    if(ticket!==serial) return;
    if(typeof data.word!=="number" || !data.boot) throw Error();
    accept(data);
    if(!response.ok) {
      el("note").textContent="Command declined. Verify the live state.";
    } else if(action) {
      el("note").textContent="";
      if(action!=="stop") lastRun=true;
    }
  } catch {
    if(ticket===serial) {
      state=null;
      if(action) el("note").textContent="Unconfirmed. Check live commands before repeating.";
    }
  } finally {
    clearTimeout(timeout);
    if(ticket===serial) {busy=false; draw();}
  }
}
function send(action) {
  busy=true; draw(); request(action);
}
run.onclick=()=>{
  if(!valid() || busy) return;
  const phase=state.phase;
  if(phase==="off") send(item()[0]);
  else if(sequence() && phase==="base") send("add");
  else if(sequence() && phase==="add") send("remove");
};
el("stop").onclick=()=>send("stop");
group.onchange=channel.onchange=resetSelection;
next.onclick=()=>{index++;lastRun=false;draw();};
back.onclick=()=>{index--;lastRun=false;draw();};
async function poll() {
  if(!busy) await request();
  setTimeout(poll,500);
}
document.addEventListener("visibilitychange",()=>{
  if(document.hidden) {state=null;draw();}
  else if(!busy) request();
});
draw();poll();
