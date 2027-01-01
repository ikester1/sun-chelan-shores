"use strict";
const el = id => document.getElementById(id);
const group=el("group"), channel=el("channel"), run=el("run"), next=el("next"), back=el("back");
const stationNames={lakeside:"Lift Station",sandfilter:"Sand Filter"};
const inputs={
  lakeside:["High water","Lag pump request","Lead request","Dose request","Pump 1 running","Pump 2 running","Control power OK","Panel alarm","Auto supply"],
  sandfilter:["High water","Redundant off float","Control power OK","Stop supply","Lead request","Lag float signal","Pump 1 running","Pump 2 running","Auto supply","Dose request","Lag pump request"]
};
const nameOf=(role,i)=>"IN"+i+(role?" · "+(inputs[role][i]||"Unused"):"");
const solo=["solo","Solo","Check the selected input and its release."];
const others=["others","Other 11","Expect near zero on the selected wire."];
const all=["all","All 12","Read just before release, then check OFF."];
const tests=[
  [["solo","Solo","With the 10 kΩ test resistor, expect about 1.9 V."],others],
  [["solo","Solo","Measure across the selected 390 Ω resistor."],["all","All 12","Read the same resistor just before release."]],
  [all], [["solo","Solo","Expect about 114 V."],others,all],
  [["solo","Solo","Only the selected DAS input should turn on."],all], [solo],
  [["base","IN6 + IN8","Verify IN6 and IN8 before adding IN0."],
   ["add","Add IN0","Verify IN0, IN6 and IN8 before removing IN0."],
   ["remove","Remove IN0","Check IN6 and IN8, then stop all test signals."]],
  [["standby","Standby signals","Compare the lights with the standby pattern under “Starting and stopping the test fixture” in the guide."]]
];
let index=0,state=null,fresh=0,busy=false,serial=0,lastRun=false,tab="manual";
let boot=null,modeAction=null,choiceRevision=null;
const rows=()=>tests[group.selectedIndex], sequence=()=>group.selectedIndex===6;
const valid=()=>state && performance.now()-fresh<2500 && !state.restarting;
const text=(id,s)=>el(id).textContent=s;
const show=(id,on)=>el(id).hidden=!on;
const names=word=>Array.from({length:12},(_,i)=>i).filter(i=>word&(1<<i)).map(i=>"IN"+i).join(", ");
for(let i=0;i<16;i++){
  const lamp=document.createElement("span");
  lamp.textContent="IN"+i; el("lights").append(lamp);
}
function configure(role) {
  text("heading",role?"Service Test":"Bench Test");
  text("identity",role?stationNames[role]:"K.9  ·  Build & Test");
  text("dasTab",role?"Check numbered lights":"Check DAS wiring");
  document.title=el("heading").textContent+" · "+el("identity").textContent;
  tab=role?"das":"manual";
  group.options[4].text=role?"Monitor inputs":"DAS";
  if(role){
    // Keep the exposed-wire measurements on the build screen.
    for(const i of [0,1,2,3,5]) group.options[i].hidden=group.options[i].disabled=true;
    tests[4]=[["solo","Individual input","Only the selected light should be on."],
      ["others","All other inputs","Check that the selected light and IN12–IN15 stay off."],
      ["all","All 12 inputs","IN0–IN11 should be lit. Check IN12–IN15 stay off."]];
    group.add(new Option("Standby lights"));
    group.options[6].hidden=group.options[6].disabled=role==="sandfilter";
    group.selectedIndex=4;
  }
  for(let i=0;i<12;i++) channel.add(new Option(role?nameOf(role,i):"IN"+i+" · K"+(i+1)+" · R"+(i+59),i));
  text("mode",role?"Return to "+stationNames[role]+" operation":"Complete qualification");
}
function drawManual(locked,active) {
  const phase=active?state.phase:"off", special=sequence();
  const target=special&&active?rows().findIndex(r=>r[0]===phase):index;
  const current=Math.max(0,target);
  const transition=special&&(phase==="base"||phase==="add");
  const [,title,hint]=rows()[current];
  group.disabled=locked;
  channel.disabled=locked||special||[2,7].includes(group.selectedIndex);
  back.disabled=locked||index===0||special;
  next.disabled=locked||special||index+1>=rows().length;
  run.disabled=locked&&!(transition&&!busy&&valid());
  text("count","Check "+(current+1)+" of "+rows().length);
  text("title",title);
  text("hint",hint);
  run.textContent=transition?rows()[current+1][1]:state?.role?(lastRun?"Repeat":"Send test signal"):(lastRun?"Repeat · ":"Run · ")+title;
}
function guidedText(g) {
  if(!g) {
    const help=state?.role?"See “Check the numbered lights” in the guide.":"For measurements, see “Connect the bench DAS last” in the guide.";
    return [el("dasTab").textContent,"Stop the monitor. Check PWR and all 16 numbered lights. IN12–IN15 stay dark. "+help,"Start guided check","begin"];
  }
  const target=names(g.target), individual=g.step>0&&g.step<=12;
  const title=individual?nameOf(state.role,g.step-1):g.step===13?"All 12 inputs":g.step===14?"Standby lights":"Initial check";
  switch(g.phase){
    case "dark": return [g.step?"Check release":title,"Are all 16 numbered lights off and the PWR light on?","All off","dark"];
    case "ready": return [title,"Send a test signal, then compare the numbered lights with the picture above.","Send test signal","send"];
    case "on": return [title,"Only "+target+" should be on. Check every other input is dark.","Matches","matches"];
    case "complete": return ["Wiring check complete","You confirmed every pattern and release. This does not verify voltages or monitor readings.","Done","finish"];
    case "retry": return [title,"Test signal ended. Repeat this reading before continuing.","Repeat","repeat"];
    case "mismatch": return ["Mismatch · "+title,"Unplug the rear power adapter first, then all other power. Verify zero voltage before checking the wiring. See “Where high voltage appears” in the guide.","Review step","repeat"];
  }
}
function drawDAS(online,active) {
  const g=state?.guide, walk=state?.phase==="walk";
  const [title,hint,label,action]=guidedText(g);
  text("testTitle",walk?"Sequential input test":title);
  text("progress",g?Math.min(12,Math.max(0,g.step-1))+" of 12 inputs verified":walk?"IN"+state.channel+" of IN0–IN11":state?.role?"Input module":"M-7058D-16");
  text("expected",!online?"Connection unconfirmed. Unplug the rear power adapter first.":walk?"Watch IN0 through IN11 in order. Check for a dark interval between inputs.":hint);
  for(const [i,lamp] of Array.from(el("lights").children).entries()){
    const lit=online&&!!(state.word&(1<<i));
    lamp.classList.toggle("on",!!lit);
    lamp.setAttribute("aria-label","IN"+i+(!online?" unknown":lit?" on":" off"));
  }
  text("advance",label);
  el("advance").dataset.action=action;
  show("advance",!walk);show("walk",!g&&!active);
  show("finish",g&&g.phase!=="complete");
  show("repeat",g?.phase==="dark"&&g.step>0);
  show("mismatch",g&&["on","dark"].includes(g.phase));
  for(const id of ["advance","walk","finish","repeat","mismatch"]) el(id).disabled=busy||!online||(active&&!g);
}
function draw(){
  const online=valid(), active=online&&state.phase!=="off";
  const g=state?.guide, locked=!online||busy||active;
  const ready=boot&&!state?.restarting;
  show("workspace",ready&&!state?.held);
  show("modebar",ready);show("recovery",ready&&state?.held);
  show("restart",state?.restarting);
  if(g||state?.phase==="walk") tab="das";
  show("das",tab==="das");show("manual",tab==="manual");
  for(const name of ["manual","das"]){
    const btn=el(name+"Tab");
    btn.disabled=locked||!!g;btn.setAttribute("aria-pressed",String(tab===name));
  }
  for(const id of ["mode","wifi","resume"]) el(id).disabled=locked||!!g;
  el("stop").disabled=!online&&!boot||!!state?.restarting;
  el("live").classList.toggle("active",!!active);
  text("state",state?.restarting?"Restarting…":!online?"Connection unconfirmed":active?"Sending test signals · "+Math.ceil(state.left/1000)+" s left":"All test signals off");
  text("detail",!online?"Check the fixture before continuing.":active?(names(state.word)||"Dark interval"):"30 s maximum per test.");
  drawManual(locked||!!g,active);
  drawDAS(online,active);
  el("accept").disabled=locked||!el("agree").checked||(modeAction==="commission"&&!el("station").value)||choiceRevision!==state?.revision;
}
function accept(data){
  if(boot && boot!==data.boot) {location.reload();return;}
  if(!boot){boot=data.boot;configure(data.role);}
  state=data;fresh=performance.now();
  if(data.restarting){
    el("confirm").close();
    if(data.restarting==="setup") text("destination","Join "+(data.role?"Fixture-####":"fixture-build")+" in Wi-Fi settings. Open http://192.168.4.1/.");
    else {
      const a=document.createElement("a");
      a.textContent=data.restarting+".local";
      a.href="http://"+a.textContent+"/";
      el("destination").replaceChildren("Keep the rear power adapter unplugged. After restart, open ",a,
        " and check standby. If the fixture doesn’t open, type http:// before the address.");
    }
  }
  draw();
}
async function request(action,extra={}) {
  const ticket=++serial;
  const controller=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),2000);
  try {
    const options={signal:controller.signal,cache:"no-store"};
    if(action){
      const body=action==="stop"?{action}:{action,channel:Number(channel.value),boot,revision:state.revision,tick:state.tick,...extra};
      Object.assign(options,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
    }
    const response=await fetch(action?"/api/control":"/api/live",options);
    const data=await response.json();
    if(ticket!==serial)return;
    if(!action&&data.run&&!data.boot){location.reload();return;}
    if(typeof data.word!=="number"||!data.boot)throw Error();
    accept(data);
    if(!response.ok) text("note","Command declined. Verify the live state.");
    else if(action){
      text("note","");
      if(tab==="manual"&&action!=="stop")lastRun=true;
    }
  }catch{
    if(ticket===serial){
      fresh=-Infinity;
      if(action)text("note","Unconfirmed. Unplug the rear power adapter first and check the fixture before retrying.");
    }
  }finally{
    clearTimeout(timeout);
    if(ticket===serial){busy=false;draw();}
  }
}
function send(action,extra){
  if(action!=="stop"&&(!valid()||busy))return;
  busy=true;draw();request(action,extra);
}
function confirmAction(action,title,warning,ack,label){
  modeAction=action;choiceRevision=state.revision;
  text("question",title);text("warning",warning);text("ack",ack);text("accept",label);
  el("agree").checked=false;el("station").value="";
  show("choose",action==="commission");draw();
  el("confirm").showModal();el("cancel").focus();
}
el("confirmForm").onsubmit=e=>{
  e.preventDefault();
  if(el("accept").disabled||choiceRevision!==state.revision)return;
  el("confirm").close();
  send(modeAction,{confirm:true,station:el("station").value});
};
el("cancel").onclick=()=>el("confirm").close();
el("agree").onchange=el("station").onchange=draw;
el("mode").onclick=()=>state.role?
  confirmAction("return","Return to "+stationNames[state.role]+"?","Testing will end. Standby signals will resume on restart. Your history is preserved.","Testing is complete. The rear power adapter is unplugged. Covers and guards are in place.","Return to operation"):
  confirmAction("commission","Complete qualification","Check the router assignment. This ends Build & Test. Standby signals will start on reboot.","The assembly checks through “Check the monitor’s input names” passed. The rear power adapter (J1) is unplugged and the barrier is closed.","Commission fixture");
el("wifi").onclick=()=>confirmAction("setup","Restart in Wi-Fi setup?","The fixture will leave this network. Saved test progress will end.","The rear power adapter and input module are unplugged.","Restart in setup");
el("walk").onclick=()=>confirmAction("walk","Sequential input test?","One pass through IN0–IN11. Each signal lasts 1.5 s followed by 0.5 s off. No automatic repeat.","The monitor is stopped and the test area is secured.","Start one pass");
el("resume").onclick=()=>send("resume",{confirm:true});
el("advance").onclick=()=>send(el("advance").dataset.action);
for(const id of ["finish","repeat","mismatch","stop"]) el(id).onclick=()=>send(id);
for(const name of ["manual","das"])el(name+"Tab").onclick=()=>{tab=name;draw();};
run.onclick=()=>{
  const phase=state.phase;
  if(phase==="off")send(rows()[index][0]);
  else if(sequence()&&phase==="base")send("add");
  else if(sequence()&&phase==="add")send("remove");
};
group.onchange=channel.onchange=()=>{index=0;lastRun=false;draw();};
next.onclick=()=>{index++;lastRun=false;draw();};
back.onclick=()=>{index--;lastRun=false;draw();};
async function poll(){
  if(!busy)await request();
  setTimeout(poll,state?.phase==="walk"?150:500);
}
document.addEventListener("visibilitychange",()=>{
  if(document.hidden){fresh=-Infinity;draw();}
  else if(!busy)request();
});
draw();poll();
