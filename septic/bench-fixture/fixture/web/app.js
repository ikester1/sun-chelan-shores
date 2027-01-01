"use strict";
const $ = id => document.getElementById(id);
const sand=document.body.classList.contains("sand");
const stationId=sand?"sandfilter":"lakeside";
const stationFormat=sand?"sandfilter-plan-v1":"lakeside-plan-v2";
const parts = {
  pump1:"Pump 1", pump2:"Pump 2", power:"Panel power", high:"High Water float",
  lag:"Lag float", lead:"Lead float", stop:"Stop float", ro:"Redundant Off float",
  switch1:"Pump 1 switch", switch2:"Pump 2 switch", cs1:"Current switch 1", cs2:"Current switch 2",
  timer:sand?"Primary timer":"Timer", alternator:"Pump selector", r1:sand?"Normal pump supply":"Control power plug",
  ir3:"Timer supply", ir4:"Low water cutoff", r2:"High water pump supply", r3:"Lead hold",
  cb4:"Well shutoff supply", tr1:"Lag delay", tr2:"Lag run timer", contactor1:"Pump 1 starter", contactor2:"Pump 2 starter"
};
const failures = {
  no_start:"Fails to start", no_flow:"Runs without flow", off:"OFF", man:"MAN",
  wet:"Stuck wet", dry:"Stuck dry", open:"Stuck open", closed:"Stuck closed",
  stuck:"Stops alternating", a:"Locked on A", b:"Locked on B", absent:"Removed",
  open13:"Unused link open", open68:sand?"Stuck open":"Power link open"
};
const starts = {call:"Next pump call", now:"Now", after:"After", at:"At time"};
const fresh = () => ({part:"pump1",fault:"no_start",when:"call",value:0,duration:600});
const pauseRow = () => ({part:"inflow",fault:"pause",when:"now",value:0,duration:3600});
const DAY=86400, WEEK=7*DAY;
const timeUnits={1:"sec",60:"min",3600:"hr",[DAY]:"days",[WEEK]:"weeks"};
// Keep editable durations exact. The run clock shows the largest completed unit.
function spanUnit(n,exact=true) {
  return [WEEK,DAY,3600,60].find(u=>n>=u&&(!exact||n%u===0))||1;
}
function duration(n,exact=true) {
  if (n===null) return "Until cleared";
  const unit=spanUnit(n,exact), count=Math.floor(n/unit);
  const name=unit===WEEK&&!exact?"wk":timeUnits[unit];
  return count+" "+(count===1?name.replace(/s$/,""):name);
}
const pad = n => String(n).padStart(2,"0");
function hms(n) {
  const weeks=n>=WEEK?Math.floor(n/WEEK)+"w ":"";
  const days=n>=DAY?Math.floor(n%WEEK/DAY)+"d ":"";
  return weeks+days+[Math.floor(n%DAY/3600),Math.floor(n/60)%60,n%60].map(pad).join(":");
}
// These are requested signals. The fixture cannot see the input module's lights.
function expectedLights(word) {
  const on=[];
  for(let i=0;i<12;i++) if(word&(1<<i)) on.push("IN"+i);
  return "Expected lights · "+(on.join(", ")||"All off");
}
const title = s => s.charAt(0).toUpperCase()+s.slice(1);
const reason = r => r.part==="inflow"?"Pause inflow · 4 homes":parts[r.part]+" · "+failures[r.fault];
const inflowOn = () => live.mode!=="standby";
const icon = id => '<svg aria-hidden="true"><use href="#'+id+'"/></svg>';
const startText = r => ({now:"Now",call:"Next pump call",after:"After "+duration(r.value),at:"At "+hms(r.value)})[r.when];
let live, page="station", draft=[], editing=true, busy=false, offline=true;
let draftFlow=null;
const flowNames={normal:"Normal", exercise:"Accelerated", heavy:"Heavy usage"};
const activeFlow=()=>live.flow??(live.mode==="exercise"||live.plan.state==="running"&&live.plan.exercise?"exercise":"normal");
const savedFlow=()=>live.plan.flow??(live.plan.exercise?"exercise":"normal");
const chosenFlow=()=>editing?(draftFlow??activeFlow()):savedFlow();
// A workstation session started before the selector was installed can finish its original plan.
const flowFields=()=>live.flow?{flow:chosenFlow()}:{exercise:chosenFlow()==="exercise"};
for (const option of $("flowMode").options) $("planFlow").add(option.cloneNode(true));
$("planFlow").onchange=()=>{draftFlow=$("planFlow").value; planControls();};
let historyData, formAction, lastHolds="", lastPlan="", lastSpeed=1;

// Build controls from the supported station choices and keep operator input intact on polls.
function element(tag, text, cls) {
  const el = document.createElement(tag);
  if (text!==undefined) el.textContent=text;
  if (cls) el.className=cls;
  return el;
}
function button(text, action, cls) {
  const el=element("button",text,cls);
  el.type="button";
  el.onclick=action;
  return el;
}
function labeled(name,control) {
  const label=element("div",name,"field");
  label.append(control);
  return label;
}
function choices(name, entries, current, change) {
  const select=element("select");
  select.setAttribute("aria-label",name);
  for (const [key,label] of Object.entries(entries)) select.add(new Option(label,key));
  select.value=current;
  select.onchange=()=>change(select.value);
  return select;
}
function spanInput(name, seconds, change, allowHold=false) {
  const box=element("div",undefined,"timeBox");
  const input=element("input");
  const unit=spanUnit(seconds);
  input.type="number"; input.step=1; input.min=1; input.inputMode="numeric";
  input.setAttribute("aria-label",name);
  input.value=seconds===null?1:seconds/unit;
  const options=allowHold?{...timeUnits,hold:"Until cleared"}:timeUnits;
  const units=choices(name+" unit",options,seconds===null?"hold":unit,update);
  function update() {
    const held=units.value==="hold";
    input.hidden=input.disabled=held;
    change(held?null:input.validity.valid&&input.value?input.valueAsNumber*Number(units.value):0);
  }
  input.hidden=input.disabled=seconds===null;
  input.oninput=update;
  box.append(input,units);
  return box;
}
function equipment(box,row,refresh) {
  const available=Object.fromEntries(Object.entries(parts).filter(([key])=>live.choices[key]));
  const part=choices("Equipment",available,row.part,value=>{
    row.part=value;
    row.fault=live.choices[value][0];
    if (row.when==="call" && !value.startsWith("pump")) row.when="now";
    refresh();
  });
  const options=Object.fromEntries(live.choices[row.part].map(key=>[key,failures[key]]));
  box.append(labeled("Equipment",part),labeled("Failure",choices("Failure",options,row.fault,v=>row.fault=v)));
}
function timing(row,refresh) {
  const box=element("div",undefined,"startBox");
  const options={...starts};
  if (!row.part.startsWith("pump")) delete options.call;
  if (live.synchronized===false) delete options.at;
  const select=choices("Start",options,row.when,v=>{
    row.when=v;
    row.value=v==="after" ? 3600 : v==="at" ? 43200 : 0;
    refresh();
  });
  box.append(labeled("Start",select));
  if (row.when==="after") box.append(labeled("Delay",spanInput("Delay",row.value,v=>row.value=v)));
  if (row.when==="at") {
    const at=element("input");
    at.type="time"; at.setAttribute("aria-label","Simulation time"); at.value=hms(row.value).slice(0,5);
    at.oninput=()=>row.value=at.value ? at.valueAsNumber/1000 : -1;
    box.append(labeled("Simulation time",at));
  }
  return box;
}
function editor(box,row,index) {
  const refresh=()=>editor(box,row,index);
  const dialog=index===undefined;
  box.replaceChildren();
  if (!dialog) {
    box.className="step"+(["after","at"].includes(row.when)?" timed":"");
    box.append(element("div",index+1,"num"));
  }
  const pause=row.part==="inflow";
  if (pause) {
    const label=element("strong","Pause inflow","pauseStep");
    label.append(element("small","All 4 homes · Pumps still operate"));
    box.append(label);
  } else {
    const pair=dialog?element("div",undefined,"pair"):box;
    equipment(pair,row,refresh);
    if (dialog) box.append(pair);
  }
  box.append(timing(row,refresh),labeled("Duration",spanInput("Duration",row.duration,v=>row.duration=v,!pause)));
  if (!dialog) {
    const remove=button("",()=>{draft.splice(index,1);drawDraft();},"square plain");
    remove.innerHTML=icon("close");
    remove.setAttribute("aria-label",(pause?"Remove inflow pause ":"Remove failure ")+(index+1));
    box.append(remove);
  }
}
function drawDraft() {
  $("steps").replaceChildren();
  if (!draft.length) draftFlow=null;
  notice("");
  draft.forEach((row,i)=>{
    const box=element("div");
    editor(box,row,i);
    $("steps").append(box);
  });
  planControls();
}
function planControls() {
  const running=live.plan.state==="running", n=editing?draft.length:live.plan.rows.length;
  $("planTitle").textContent=n?planName(editing?draft:live.plan.rows):"No failures scheduled";
  $("open").hidden=running;
  $("lastPlan").hidden=!live.last_plan||running;
  $("begin").hidden=!editing||!n;
  $("add").hidden=(!editing&&!running) || n>=live.limit;
  $("add").parentElement.hidden=$("add").hidden;
  $("addPause").hidden=$("add").hidden||live.inflow_until===undefined;
  $("cancel").hidden=!running;
  $("again").hidden=editing||running;
  $("save").disabled=!n;
  $("count").textContent=n+(n===1?" step":" steps");
  $("count").title=n===live.limit?"Step limit reached":"";
  $("planFlowLine").hidden=!n;
  const choice=chosenFlow();
  $("planFlow").disabled=!editing;
  if ($("planFlow").value!==choice) $("planFlow").value=choice;
  $("planFlow").classList.toggle("heavy",choice==="heavy");
  const info={normal:"Ordinary water use from four homes.",exercise:"Fills faster between healthy pump cycles.",
    heavy:live.heavy_gpm+" gal/min even during failures. May trigger warnings."};
  const after=flowNames[live.base_flow??"normal"];
  $("planFlowNote").textContent=running?"Change inflow above. Returns to "+after+" when the experiment ends.":
    editing?info[choice]+" Returns to "+after+" afterward.":"Saved with this experiment.";
  $("tip").hidden=!n;
  showPlanState(n,running);
  $("tip").textContent="“After” counts from the start of the experiment. “At time” uses the next occurrence on the simulation clock. “Next pump call” waits for a new request to that pump. Choose “Until cleared” in Duration to end a failure yourself.";
}
// Starting enables the inlet. A later manual stop is separate from a timed pause.
function showPlanState(n,running) {
  const paused=live.speed===0, off=!inflowOn();
  $("begin").lastChild.textContent=off?"Start experiment & inflow":"Start experiment";
  const state=!n?"empty":editing?"draft":running&&paused?"paused":live.plan.state;
  $("planBar").dataset.state=state;
  $("planDot").hidden=!running;
  $("planDot").classList.toggle("paused",paused);
  const labels={draft:"Not started",running:"Experiment running",paused:"Experiment paused",
    completed:"Experiment completed",cancelled:"Experiment cancelled"};
  const label=labels[state]||"";
  if ($("planState").textContent!==label) $("planState").textContent=label;
  $("planElapsed").textContent=editing?"":"Elapsed "+hms((live.plan.end??live.second)-live.plan.start);
  $("intro").classList.toggle("noFlow",running&&off);
  if (!n) {
    let message=inflowOn()?"Water from four homes fills the tank.":"Tap Inflow OFF to start water from four homes.";
    if (live.speed===0) message+=" The fixture clock is paused.";
    if (Object.keys(live.faults).length) message+=" Manual failures are still active. Clear them on Controls.";
    $("intro").textContent=message+" Choose Built-in plans for a 14-day trial or add your own steps.";
    return;
  }
  let next;
  if (editing) {
    next=(off?"Inflow turns on automatically.":"Inflow is on.")+" This plan uses "+flowNames[chosenFlow()]+".";
    if (draft.some(r=>r.part==="inflow"&&r.when==="now")) next+=" The scheduled pause starts immediately.";
    if (paused) next+=" Starting resumes the clock.";
  } else if (!running) {
    next="Choose Edit & repeat to review the steps before starting again.";
  } else if (paused) {
    next="Tap Paused above to resume the fixture clock."+(off?" Inflow is OFF.":"");
  } else if (off) {
    next="Inflow is OFF. Tap Inflow OFF above to start filling.";
  } else if (live.inflow_until!=null) {
    next="Scheduled inflow pause. Filling resumes in "+hms(live.inflow_until-live.second)+".";
  } else {
    next="Inflow is on. You can close this page and the experiment will continue.";
  }
  $("intro").textContent=next;
}
function countdown(r) {
  if (r.part==="inflow"&&r.state==="active") return "Pause ends in "+hms(live.inflow_until-live.second);
  if (r.state==="active") return r.duration===null?"Active until cleared":"Clears in "+hms(live.expiry[r.part]-live.second);
  if (r.state==="pending") return r.due===null?"Waiting for pump call":"Starts in "+hms(r.due-live.second);
  return title(r.state);
}
function renderRows() {
  // Keep unaffected controls in the DOM through other steps' transitions.
  const rows=live.plan.rows, steps=$("steps"), scroll=steps.scrollTop;
  rows.forEach((row,i)=>{
    const key=JSON.stringify([portable(row),row.state]);
    let box=steps.children[i];
    if (box?.dataset.key!==key) {
      const next=element("div",undefined,"running"), name=element("div"), actions=element("div",undefined,"actions");
      next.dataset.key=key;
      name.append(element("strong",reason(row)),element("small",startText(row)+" · "+duration(row.duration)));
      if (row.state==="pending") actions.append(button("Edit",()=>edit(i)),button("Remove",()=>send({op:"edit",index:i,row:null})));
      if (row.state==="active") actions.append(row.part==="inflow"?
        button("End pause",()=>send({op:"end_pause"})):
        button("Clear now",()=>send({op:"restore",part:row.part})));
      next.append(element("span",i+1,"num"),name,element("b","",row.state==="active"?"warn":"accent"),actions);
      if (box) box.replaceWith(next); else steps.append(next);
      box=next;
    }
    box.querySelector("b").textContent=countdown(row);
  });
  while (steps.children.length>rows.length) steps.lastChild.remove();
  steps.scrollTop=scroll;
}
function renderPlan() {
  const p=live.plan;
  const changed=lastPlan!==p.state+"-"+p.start;
  if (changed) {
    lastPlan=p.state+"-"+p.start;
    editing=!p.rows.length;

    // Removing the last pending failure ends its plan. Leave no old draft to restart.
    if (editing) { draft=[]; drawDraft(); }
  }
  if (!editing) renderRows();
  planControls();
  if (page!=="experiment") return;
  const count=Object.keys(live.faults).length;
  const context=$("context");
  if (!context.childElementCount) context.append(element("strong"),element("span"),element("span"),element("span"),
    button("View controls",()=>navigate("station"),"plain accent"));
  const labels=["Wet well  "+live.level.toFixed(1)+" in","Pump 1 · "+motor(0),"Pump 2 · "+motor(1),
    count+" active "+(count===1?"failure":"failures")];
  labels.forEach((text,i)=>context.children[i].textContent=text);
}

// Only use saved equipment and timing values after checking the complete file.
function portable({part,fault,when,value,duration}) { return {part,fault,when,value,duration}; }
function validate(rows) {
  if (!Array.isArray(rows)||rows.length<1||rows.length>live.limit) throw Error("Choose 1 to "+live.limit+" steps.");
  rows.forEach((r,i)=>{
    const issue=message=>{throw Error("Step "+(i+1)+" — "+message);};
    if (!r||typeof r.part!=="string"||typeof r.when!=="string") issue("Choose a valid step.");
    if (r.part==="inflow") {
      if (live.inflow_until===undefined||r.fault!=="pause") issue("Choose a supported inflow pause.");
    } else if (!Object.hasOwn(parts,r.part)||!live.choices[r.part]?.includes(r.fault)) issue("Choose equipment and a matching failure.");
    const held=r.duration===null&&r.part!=="inflow";
    if (!held&&(!Number.isInteger(r.duration)||r.duration<1||r.duration>live.max_span)) issue("Choose a duration from one second to thirteen weeks.");
    if (!Object.hasOwn(starts,r.when)||!Number.isInteger(r.value)) issue("Choose a start.");
    if (r.when==="after"&&(r.value<1||r.value>live.max_span)) issue("Choose a delay from one second to thirteen weeks.");
    if (r.when==="at"&&(r.value<0||r.value>=86400||r.value%60)) issue("Enter the simulation time in hours and minutes.");
    if (r.when==="call"&&!r.part.startsWith("pump")) issue("Only pumps have calls.");
    if (["call","now"].includes(r.when)&&r.value!==0) issue("Remove the extra delay.");
  });
}
function download(name,object) {
  const url=URL.createObjectURL(new Blob([JSON.stringify(object,null,2)],{type:"application/json"}));
  const link=element("a");
  link.href=url; link.download=name+".json"; link.click();
  setTimeout(()=>URL.revokeObjectURL(url),5000);
}
// Recognize the same plan after a reload, without adding a name to the appliance state.
const library=$("planLibrary").textContent.trim();
const plans=library.startsWith("{")?JSON.parse(library):null;
const trials=sand?[
  ["sandfilter-14-day","14-day trial","36 hours of normal use, then pump, Lag timer, float, control and power failures. Start alongside the Lift Station simulation to overlap High Water."]
]:[
  ["lakeside-14-day","14-day trial","One day without failures, then pump, control, float and power failures followed by recovery."],
  ["lakeside-high-water-return","High Water test","8½ hours. Both pumps lose flow. High Water drops out for 90 seconds and returns."]
];
function planName(rows) {
  for (const [key,name] of trials) {
    const plan=plans?.[key];
    if (plan?.flow===chosenFlow()&&plan.rows.length===rows.length&&
        plan.rows.every((step,i)=>Object.keys(step).every(k=>step[k]===rows[i][k]))) return name;
  }
  return "Experiment steps";
}
// Work on a browser copy only. Opening the library never changes the station or its saved plan.
$("builtIn").onclick=()=>{
  const box=dialog("Built-in plans","Close");
  if (!plans) {
    box.append(element("p","This fixture session predates the built-in plans. Start a fresh session when you’re done with this run."));
    return;
  }
  const running=live.plan.state==="running";
  box.append(element("p",running?"Finish or cancel the running experiment before loading another plan.":
    editing&&draft.length?"Loading a plan replaces your draft. Save your draft first if you want to keep it.":
    "Load a copy to review or edit. Nothing runs until you tap Start experiment."));
  for (const [key,name,summary] of trials) {
    const plan=plans[key];
    const load=button("",()=>{
      try {
        loadPlan(plan);
        $("dialog").close();
        notice("");
        $("steps").scrollTop=0;
      } catch(e) {notice(e.message);}
    },"loadPlan");
    load.disabled=running;
    load.append(element("strong","Load "+name),element("small",plan.rows.length+" steps · "+flowNames[plan.flow]+" inflow"),element("span",summary));
    box.append(load);
  }
  box.append(element("p","Use a lab monitor and test phones only. These plans can trigger urgent warnings. For normal operation, leave the plan empty and turn on Normal inflow.","hint"));
};
$("open").onclick=()=>$("file").click();
$("file").onchange=async()=>{
  const file=$("file").files[0]; $("file").value="";
  if (!file) return;
  try {
    if (file.size>8192) throw Error("Choose a smaller saved plan.");
    const plan=JSON.parse(await file.text());
    loadPlan(plan);
  } catch(e){notice(e instanceof SyntaxError?"Choose a saved plan file.":e.message);}
};
$("lastPlan").onclick=async()=>{
  try { loadPlan(await request("last")); notice("Last accepted plan loaded for review. Choose Save plan to download it."); }
  catch(e){notice(e.message);}
};
function loadPlan(plan) {
    if (plan?.format!==live.format && (sand || plan?.format!=="lakeside-plan-v1"))
      throw Error("Choose a saved "+(sand?"Sand Filter":"Lift Station")+" plan.");
    validate(plan.rows);
    if (live.plan.state==="running") throw Error("An experiment is running.");
    if (plan.format==="lakeside-plan-v1") {
      if ("flow" in plan||("exercise" in plan && typeof plan.exercise!=="boolean")) throw Error("Check the saved inflow setting.");
      draftFlow=plan.exercise===false?"normal":"exercise";
    } else {
      if (typeof plan.flow!=="string"||!Object.hasOwn(flowNames,plan.flow)||"exercise" in plan) throw Error("Check the saved inflow setting.");
      draftFlow=plan.flow;
    }
    draft=plan.rows.map(portable); editing=true; drawDraft();
}
$("save").onclick=()=>{
  try {
    const rows=(editing?draft:live.plan.rows).map(portable);
    validate(rows);
    download(stationId+"-plan",{format:live.format,rows,...flowFields()}); notice("");
  } catch(e){notice(e.message);}
};
$("again").onclick=()=>{
  draft=live.plan.rows.map(portable);
  draftFlow=savedFlow();
  editing=true; drawDraft();
};
$("add").onclick=()=>{
  if (!editing) return edit(live.plan.rows.length);
  if (draft.every(row=>row.part==="inflow")) draft.push(fresh());
  else {
    const available=Object.keys(parts).filter(key=>live.choices[key]);
    const delay=draft.length*3600;
    // Reuse equipment once the list is full. Avoid reserving a pump with a pending call.
    const part=available.find(key=>!draft.some(row=>row.part===key)) ||
      available.find(key=>draft.every(r=>r.part!==key ||
        (r.duration!==null&&["after","now"].includes(r.when)&&r.value+r.duration<delay))) || available[0];
    draft.push({...fresh(),part,fault:live.choices[part][0],when:"after",value:delay});
  }
  drawDraft();
  $("steps").scrollTop=$("steps").scrollHeight;
};
$("addPause").onclick=()=>{
  if (!editing) return edit(live.plan.rows.length,pauseRow());
  draft.push(pauseRow());
  drawDraft();
  $("steps").scrollTop=$("steps").scrollHeight;
};
$("begin").onclick=()=>{
  try { validate(draft); send({op:"begin",format:live.format,rows:draft,...flowFields()}); } catch(e){notice(e.message);}
};

// Freeze the revision while a dialog is open so an old form cannot change a newer run.
function dialog(title,submit,action,keep) {
  const rev=live?.revision;
  $("dialogTitle").textContent=title;
  $("apply").textContent=submit;
  $("back").textContent=keep||"Back";
  $("dialog").classList.toggle("confirmInflow",!!keep);
  $("back").hidden=!action;
  $("error").textContent="";
  $("fields").replaceChildren();
  formAction=()=>action?send(action(),rev):$("dialog").close();
  $("dialog").showModal();
  if (keep) $("back").focus();
  return $("fields");
}
$("form").onsubmit=e=>{
  e.preventDefault();
  try {formAction();} catch(err){notice(err.message);}
};
$("back").onclick=$("dismiss").onclick=()=>$("dialog").close();
function edit(i,added={...fresh(),when:"now"}) {
  const existing=live.plan.rows[i], row=existing?portable(existing):added;
  const add=row.part==="inflow"?"Add inflow pause":"Add failure";
  const box=dialog(existing?"Edit pending step":add,existing?"Save changes":add,()=>{
    validate([row]); return {op:"edit",index:i,row};
  });
  const fields=element("div");
  box.append(fields,element("p","A delay counts from the original experiment start.","hint"));
  editor(fields,row);
}
$("cancel").onclick=()=>{
  dialog("Cancel experiment?","Cancel experiment",()=>({op:"cancel"})).append(
    element("p","Pending steps will be removed. Active experiment failures and inflow pauses will end. The simulation continues with your manual settings."));
};
$("failBtn").onclick=()=>failEquipment("pump1");
function failEquipment(part, fault=live.choices[part][0]) {
  const row={...fresh(),part,fault,when:"now"};
  const timed=element("input"); timed.type="checkbox";
  const box=dialog("Fail equipment now","Apply failure",()=>{
    if (timed.checked) validate([row]);
    return {op:"fail",part:row.part,fault:row.fault,duration:timed.checked?row.duration:0};
  });
  const pair=element("div",undefined,"pair");
  const refresh=()=>{pair.replaceChildren();equipment(pair,row,refresh);};
  refresh();
  const label=element("label","Clear automatically after"); label.prepend(timed);
  const hold=spanInput("Duration",row.duration,n=>row.duration=n);
  hold.hidden=true; timed.onchange=()=>hold.hidden=!timed.checked;
  box.append(pair,label,hold,element("p","Without a timer the failure stays until you clear it. "+(live.mode==="standby"?"Inflow is off.":""),"hint"));
};
$("setup").onclick=()=>{
  if (busy||offline||live?.appliance!=="Pico 2 W") return;
  if (live.health.outputs!=="K.9") return networkSetup();
  const box=dialog("Fixture settings","Close");
  const test=element("button","Test Fixture"), setup=element("button","Wi-Fi and simulation");
  test.id="testFixture";test.type=setup.type="button";
  test.disabled=live.mode!=="standby"||live.plan.state==="running"||live.pending;
  test.onclick=()=>{
    $("dialog").close();
    const ok=element("input");ok.type="checkbox";ok.id="testConfirmed";
    const fields=dialog("Enter Service Test?","Enter Test Mode",()=>{
      if(!ok.checked) throw Error("Confirm the monitor is stopped and the rear power adapter is unplugged.");
      return {op:"service",confirm:true};
    },"Cancel");
    const label=element("label"," The test has ended, the monitor is stopped and the rear power adapter is unplugged.");
    label.prepend(ok);
    fields.append(element("p","The simulation will stop. All test signals start off. You can then check the numbered lights and keep your simulation choice, Wi-Fi and history."),
      element("p","Keep the covers and guards in place. The browser cannot switch off the rear power adapter.","warn"),label);
  };
  setup.onclick=()=>{$("dialog").close();networkSetup();};
  box.append(test,element("p",test.disabled?"End the experiment and turn inflow off before testing.":"Check the numbered lights on the input module.","hint"),
    setup,element("p","Restart to change Wi-Fi or switch between Lift Station and Sand Filter.","hint"));
};
function networkSetup(){
  const running=live.plan.state==="running";
  const box=dialog("Restart in setup?",running?"Stop and restart":"Restart in setup",()=>({op:"setup",confirm:true}),"Cancel");
  if (live.health.outputs==="K.9") box.append(element("p","Stop the monitor. Unplug the rear power adapter first, then unplug the input module (the unit with numbered lights). Leave the USB charger connected, the wiring in place and the box closed. Standby signals return on restart.","warn"));
  if (running) box.append(element("p","This ends the current experiment and turns inflow off.","warn"));
  else if (live.mode!=="standby") box.append(element("p","This turns inflow off.","warn"));
  if (exporting) box.append(element("p","Your download may stop.","warn"));
  box.append(element("p",`To change Wi-Fi or switch simulations, restart and join ${live.setup_ssid}.`));
};
$("help").onclick=()=>{
  const box=dialog("Quick start","Got it");
  for (const [name,info] of [
    ...(live?.appliance==="Pico 2 W"?[["Reset and Setup","Tap the mountain icon to change Wi-Fi or switch simulations. Restarting ends the experiment and turns inflow off."]]:[]),
    ...(live?.appliance==="Pico 2 W"&&live.health.outputs==="K.9"?[["Test Fixture","Stop the monitor and unplug the rear power adapter. In standby, tap the mountain icon and choose Test Fixture to check the numbered lights. Return using the same bookmark."]]:[]),
    ["Inflow","Choose a rate, then tap Inflow OFF to start filling."],
    ["Panel switches","Move either pump switch or the red pump selector. This ends a timed setting on that control. Later steps still run."],
    ["Try a failure","Tap Fail now, choose the equipment and problem, then tap Apply failure. Tap Clear to end it."],
    ["Experiment","Choose Built-in plans, load a trial and tap Start experiment."],
    ...(sand?[["Sand Filter","Allow time for batches to reach the filter and drain."]]:[]),
    ...(live?.speeds?[
      ["Clock","Pause and speed affect both simulations and the linked simulator."],
      ["Cellphone","In the simulator, choose Use fixture, then New Cellphone."]]:
      [["History","Closing the page leaves the fixture running. Download the experiment before restarting."]])
  ]) { const p=element("p",info);p.prepend(element("strong",name),element("br"));box.append(p); }
  if (["/fixture/","/pico/","/fixture/sandfilter/","/pico/sandfilter/"].includes(location.pathname)) {
    const other=element("a", live?.speeds?"Open real-time software trial ↗":"Open accelerated fixture ↗","accent");
    other.href=(live?.speeds?"/pico/":"/fixture/")+(sand?"sandfilter/":"");
    other.target="_blank"; other.rel="noopener noreferrer";
    box.append(other,element("br"));
  }
  if (live?.speeds) {
    const link=element("a","Open simulator ↗","accent");
    link.href=location.pathname.startsWith("/fixture/")?"/simulator":"http://localhost:8088/simulator";
    link.target="_blank"; link.rel="noopener noreferrer";
    box.append(link);
  }
};

// Physical readings and flow come from the model alone.
function motor(i) {
  const state=live.faults["pump"+(i+1)];
  if (state==="no_start"&&live.calls[i]) return "No start";
  if (state==="no_flow"&&live.running[i]) return "No flow";
  return live.running[i]?"Running":"Stopped";
}
// A handle can move directly, even when an experiment has a step for it.
function setPanel(part,position) {
  if (!live.positions) return notice("Save this run’s history and restart the fixture to use direct panel controls.");
  if (live.positions[part]!==position) send({op:"select",part,position});
}
// A workstation already running when the page was updated still reports holds only.
function panelPosition(part) {
  if (live.positions) return live.positions[part];
  const hold=live.faults[part];
  if (part==="alternator") return hold==="a"||hold==="b"?hold:"alternate";
  return hold||"auto";
}
function faultShortcut(part) {
  if (live.faults[part]) send({op:"restore",part});
  else failEquipment(part,part in live.contacts?(live.contacts[part]?"dry":"wet"):undefined);
}

// Build the controls once so a poll cannot interrupt a selection.
function buildPanel() {
  for (const [key,name] of StationParts.floatFields) {
    const part=StationParts.floatNames[key];
    const row=button("",()=>faultShortcut(part),"floatRow");
    row.id="float-"+part;
    row.innerHTML='<span class="riseCount"></span>'+StationParts.float+'<strong></strong>';
    row.querySelector("strong").textContent=name;
    $("floatMarks").append(row);
  }
  $("powerState").onclick=()=>send(live.faults.power?{op:"restore",part:"power"}:
    {op:"fail",part:"power",fault:"off",duration:0});
  $("relaySlot").innerHTML=StationParts.relay;
  const selector=$("alternator");
  selector.setAttribute("aria-label","Pump selector");
  selector.querySelector(".relay-title").textContent="PUMP SELECTOR";
  for (const light of selector.querySelectorAll("[data-led]")) light.title="Pump selector "+light.dataset.led;
  const knob=selector.querySelector(".relay-knob");
  knob.title="Move the red pump selector";
  knob.setAttribute("aria-label",knob.title);
  for(const node of document.querySelectorAll("[data-alternator]")){
    const setting=node.dataset.alternator;
    node.title="Set the pump selector to "+setting;
    node.onclick=()=>setPanel("alternator",setting.toLowerCase());
  }
  knob.onclick=()=>{
    const locked=panelPosition("alternator")!=="alternate";
    setPanel("alternator",locked?"alternate":live.selected.toLowerCase());
  };
  for(const i of [1,2]){
    const pump=button("",()=>faultShortcut("pump"+i),"motor");
    pump.id="motor"+i;
    pump.innerHTML='<span>Pump '+i+'<small id="p'+i+'"></small></span>'+StationParts.pump;
    $("pumps").append(pump);
    const channel=element("div",undefined,"channel");
    const select=choices("Pump "+i+" panel switch",{auto:"AUTO",off:"OFF",man:"MAN"},"auto",v=>{
      select.value=panelPosition(select.id);
      setPanel(select.id,v);
    });
    select.id="switch"+i;
    const label=element("label",String(i));
    label.append(select);
    const meter=element("div",undefined,"meter");
    meter.id="meter"+i;
    meter.innerHTML=StationParts.meter;
    const lamp=element("span",undefined,"runLight");
    lamp.id="runLight"+i;
    lamp.setAttribute("role","img");
    const pair=element("div",undefined,"meterPair");
    pair.append(meter,lamp);
    channel.append(label,pair);
    $("pumpSwitches").append(channel);
  }
}
buildPanel();

// Match the simulator's tank outline. Lead lies entirely within the green range.
function drawTree(rise,fall,y) {
  const red="#c82929", amber="#d18b16", green="#278348";
  const stops=[
    [red,rise.high],[amber,fall.high],[amber,rise.lag],[green,fall.lag],
    [green,rise.stop],[amber,fall.stop],[amber,rise.ro],[red,fall.ro]
  ];
  const colors=stops.map(([color,height])=>color+" "+y(height));
  $("floatMarks").style.setProperty("--range","linear-gradient("+colors.join(",")+")");
}

// Center each pivot on its travel. A held contact changes only the arm indication.
function drawFloats() {
  const bottom=live.fall?live.fall.ro-1:live.rise.ro-3, top=live.rise.high+3;
  const y=inches=>Math.max(0,Math.min(100,100*(top-inches)/(top-bottom)))+"%";
  if (live.fall) drawTree(live.rise,live.fall,y);
  const water=$("waterFill");
  // Open at the measured level. Only subsequent readings should show motion.
  if (water.style.top) water.classList.add("tracking");
  water.style.top=y(live.level);
  $("level").textContent=live.level.toFixed(1)+" in";
  for (const [key,name] of StationParts.floatFields) {
    const part=StationParts.floatNames[key], row=$("float-"+part);
    const up=live.contacts[part], held=!!live.faults[part];
    const rise=live.rise[part], fall=live.fall?.[part];
    row.style.top=y(fall===undefined?rise:(rise+fall)/2);
    row.classList.toggle("up",up);
    row.classList.toggle("held",held);
    row.querySelector(".riseCount").textContent=live.rises[part];
    const limits=fall===undefined?"":" · On at "+rise+"″, off at "+fall+"″";
    row.title=name+" float "+(up?"up":"down")+limits+" · "+live.rises[part]+" rises · "+(held?"Clear hold":"Set hold");
    row.setAttribute("aria-label",row.title);
  }
}
// The station reports signed change in stored gallons, scaled to a minute.
function drawNetFlow(rate) {
  if (!Number.isFinite(rate)) {
    $("netFlow").textContent="— gpm";
    return;
  }
  const value=Math.abs(rate).toFixed(1);
  const arrow=value==="0.0"?"":rate>0?"↓ ":"↑ ";
  $("netFlow").textContent=arrow+value+" gpm";
}
function drawPanel(){
  drawFloats();
  drawNetFlow(live.net_gpm);
  const {faults,selected}=live, power=!faults.power;
  const feed=power&&(sand||!["absent","open68"].includes(faults.r1));
  $("powerState").classList.toggle("off",!power);
  $("powerState").title="Panel power "+(power?"ON":"OFF");
  $("powerState").setAttribute("aria-label",$("powerState").title);
  $("powerText").textContent=power?"ON":"OFF";
  $("panelAlarm").classList.toggle("on",live.alarm);
  $("panelAlarm").textContent=live.alarm?"Alarm ON":"Alarm";
  $("lagLight").classList.toggle("on",sand?live.lag:live.s2);
  if (sand) $("lagLight").textContent=live.s2?"Lag run "+hms(live.shot):
    live.delay?"Lag delay "+hms(live.delay):live.lag?"Lag ON":"Lag";
  $("leadLight").classList.toggle("on",live.latched);
  if (sand) {
    const water=document.querySelector(".well-breaker");
    water.querySelector("strong").textContent="Filter";
    water.querySelector("span").textContent=live.transit+" gal in transit ·";
    $("breakerState").textContent=live.retained.toFixed(1)+" gal draining";
  } else {
    $("breakerState").textContent=live.well?"Tripped":"Available";
    if (live.choices.cb4) document.querySelector(".well-breaker strong").textContent=
      (live.word&512)?"Well shutoff ON":"Well shutoff OFF";
    $("breakerState").className=live.well?"warn":"";
  }
  const mode=panelPosition("alternator").toUpperCase();
  for(const node of document.querySelectorAll("[data-alternator]"))
    node.setAttribute("aria-pressed",String(node.dataset.alternator===mode));
  for(const led of document.querySelectorAll("[data-led]"))
    led.classList.toggle("on",feed&&led.dataset.led===selected);
  $("alternator").querySelector(".relay-handle").style.transform="rotate("+({A:50,ALTERNATE:90,B:130}[mode])+"deg)";
  for (const i of [1,2]) {
    const state=motor(i-1), motorKey="pump"+i, fault=faults[motorKey];
    const node=$("motor"+i), label=$("p"+i);
    label.textContent=state;
    node.classList.toggle("running",live.running[i-1]);
    node.classList.toggle("failed",fault==="no_start");
    node.classList.toggle("blocked",fault==="no_flow");
    node.title="Pump "+i+" · "+state+" · "+(fault?"Clear failure":"Set failure");
    const selector=$("switch"+i);
    selector.value=panelPosition(selector.id);
    const light=$("runLight"+i);
    light.classList.toggle("on",live.calls[i-1]);
    light.title="Pump "+i+" run light "+(live.calls[i-1]?"ON":"OFF");
    light.setAttribute("aria-label",light.title);
    StationParts.drawMeter($("meter"+i),live.seconds[i-1],live.starts[i-1]);
  }
}
// Use the simulation clock. A paused page or missed refresh must never advance the timer.
function drawCycle() {
  const {timer,selected,s1,s2,faults}=live;
  const supply=!faults.power && (sand||!["absent","open68"].includes(faults.r1));
  // Older runs with drawing 1H expose only elapsed time. An open IR3 contact
  // can hide a held relay from that timer. New runs supply the latch and settings.
  const on=live.timer_on??270, period=live.timer_period??3600;
  const latched=live.latched??(faults.ir3?null:timer!==null);
  $("demand").textContent=latched===null?"Unknown":latched?"ON":"OFF";
  $("demand").className=latched?"accent":"";

  // The alternator changes selection when S1 opens, even on a missed motor start.
  const pump=selected==="A"?1:2;
  const alternates=panelPosition("alternator")==="alternate"&&faults.alternator!=="stuck";
  const next=s1&&alternates?3-pump:pump;
  $("nextPump").textContent=supply?"Pump "+next:"—";
  const dosing=timer!==null && timer<on;
  $("timerLabel").textContent=timer===null?"Pump cycle":dosing?"Dosing":"Dose pause";
  $("countdown").textContent=timer===null?(supply?"Idle":"Power OFF"):hms((dosing?on:period)-timer);

  let hint="The first dose starts when the Lead float rises.";
  if (!supply) hint="Control power is off. The timer has reset.";
  else if (faults.ir3) hint="The timer has lost power.";
  else if (faults.timer && timer!==null) {
    $("timerLabel").textContent=dosing?"Timer ON left":"Timer OFF left";
    hint="Timer contact stuck "+faults.timer+". The timer keeps counting.";
  } else if (sand && live.lag) {
    if (dosing) hint="Lag is ON. The delay starts when the dose ends.";
    else if (live.delay) hint="The Lag delay is counting down.";
    else if (s2) hint="Lag is requesting a pump during the dose pause.";
    else hint="Lag is ON. No Lag run is requested.";
  } else if (s2) hint="Lag can request a pump independently of the timer.";
  else if (latched) hint=live.contacts.lead
    ?"Dosing and Dose pause repeat until the Stop float drops."
    :"The Lead float has dropped. Lead stays ON until the Stop float drops.";
  $("cycleHint").textContent=hint;
}
// Use station seconds throughout. A pump-triggered step has no predicted start time.
function trackRow(row, past) {
  const line=element("div",undefined,"trackRow");
  const label=element("span",reason(row));
  label.title=label.textContent;
  line.append(element("b",pad(row.number)),label,
    element("small",past?"✓ Done":countdown(row)));
  return line;
}
function progressBar(label,value,total) {
  const bar=element("progress");
  bar.setAttribute("aria-label",label);
  bar.max=total;
  bar.value=value;
  return bar;
}
function currentStep(row,box) {
  const elapsed=Math.max(0,live.second-row.due);
  box.replaceChildren(element("strong","Step "+row.number+" · "+reason(row)));
  if (row.duration!=null) box.append(progressBar("Step "+row.number,elapsed,row.duration));
  box.append(element("small",hms(elapsed)+" elapsed"),element("small",row.duration==null?"Until cleared":countdown(row)));
}
function drawTimeline(faults) {
  const plan=live.plan, running=plan.state==="running";
  const panel=$("track").parentElement;
  panel.classList.toggle("tracking",running);
  $("track").hidden=!running;
  $("trackTitle").textContent=running?planName(plan.rows):"Failures";
  $("planHint").hidden=running||!!faults.length;
  $("planHint").textContent=plan.end!=null?"Experiment "+plan.state+". Open Experiment to review the steps.":
    "Open Experiment for a built-in 14-day trial or plan your own failures.";
  const interval=$("interval");
  interval.replaceChildren();
  $("upcoming").replaceChildren();
  if (!running) return;
  const rows=plan.rows.map((r,i)=>({...r,number:i+1}));
  const done=rows.filter(r=>r.state==="done").sort((a,b)=>a.ended-b.ended);
  const next=rows.filter(r=>r.state==="pending").sort((a,b)=>(a.due??Infinity)-(b.due??Infinity));
  const active=rows.filter(r=>r.state==="active");
  const elapsed=live.second-plan.start;
  const span=planDuration(plan);
  const day=$("trackTitle").textContent==="14-day trial"?("Day "+(1+Math.floor(elapsed/DAY))+" · "):"";
  $("trackCount").textContent=day+done.length+"/"+rows.length+" done";
  $("trackTime").textContent=live.speed===0?"Paused":overviewTime(elapsed)+" elapsed";
  $("trackLeft").textContent=span==null?"End unknown":overviewTime(span-elapsed)+" left";
  const overall=$("overall");
  overall.max=span>0?span:rows.length;
  overall.value=span>0?elapsed:done.length;
  $("previous").replaceChildren(...done.slice(-2).map(r=>trackRow(r,true)));
  const pause=active.find(r=>r.part==="inflow");
  if (pause) currentStep(pause,interval);
  if (!active.length&&!faults.length&&next.length) {
    const row=next[0], since=done.at(-1)?.ended??plan.start;
    const manual=panelPosition("switch1")!=="auto"||panelPosition("switch2")!=="auto"||panelPosition("alternator")!=="alternate";
    interval.append(element("strong",live.mode==="standby"?"Inflow off":manual?"Manual panel setting":"Normal operation"),
      element("small","Next · Step "+row.number+" · "+reason(row)));
    if (row.due>since) interval.append(progressBar("Wait for next step",live.second-since,row.due-since));
    interval.append(element("b",countdown(row)));
  }
  $("upcoming").replaceChildren(...next.slice(0,3).map(r=>trackRow(r,false)));
}
function drawStation() {
  drawPanel();
  drawCycle();
  const faults=Object.entries(live.faults);
  $("faultCount").textContent=faults.length?faults.length+" active":"None active";
  $("faultCount").className=faults.length?"badge warn":"badge";
  drawTimeline(faults);
  const key=JSON.stringify(faults);
  if (key!==lastHolds) {
    lastHolds=key;
    const active=$("active"), scroll=active.scrollTop;
    for (const node of Array.from(active.children)) {
      if (!faults.some(([part,fault])=>node.dataset.key===part+"-"+fault)) node.remove();
    }
    for (const [part,fault] of faults) {
      if (Array.from(active.children).some(node=>node.dataset.key===part+"-"+fault)) continue;
      const box=element("div",undefined,"hold flex"), name=element("div",reason({part,fault}));
      box.dataset.key=part+"-"+fault;
      name.append(element("small"));
      box.append(name,button("Clear",()=>send({op:"restore",part})));
      $("active").append(box);
    }
    if (faults.length>1) $("active").append(button("Clear all",()=>dialog("Clear all failures?","Clear all",()=>({op:"restore",part:"all"})).append(element("p","All active failures will clear. Pending failures remain scheduled.")),"plain accent"));
    active.scrollTop=scroll;
  }
  faults.forEach(([part,fault])=>{
    const label=$("active").querySelector('[data-key="'+part+'-'+fault+'"] div');
    const index=live.plan.rows.findIndex(r=>r.part===part&&r.state==="active");
    if (index>=0) currentStep({...live.plan.rows[index],number:index+1},label);
    else label.replaceChildren(reason({part,fault}),element("small",live.expiry[part]?
      "Clears in "+hms(live.expiry[part]-live.second):"Until cleared"));
  });
}
function eventText(event) {
  if (event.kind==="Failure") return event.text.split(" ").map(k=>parts[k]||failures[k]||k).join(" · ");
  if (event.kind==="Experiment") {
    // Workstation events carry rows. The box sends a compact list of changed steps.
    if (!event.rows) return event.text.replace(/\b\w+\b/g,k=>Object.hasOwn(parts,k)?parts[k]:k);
    const state=event.text.split(" · ")[0];
    return [state,...event.rows.map(r=>reason(r)+" · "+r.state)].join("\n");
  }
  return event.text.replace("Operator set Alternating relay","Operator set pump selector");
}
// As on the simulator clock, drop smaller units. Keep long plans in days.
function overviewTime(seconds) {
  if (seconds>=DAY) {
    const days=Math.floor(seconds/DAY);
    return days+(days===1?" day":" days");
  }
  return duration(Math.max(0,seconds),false);
}
// Steps can overlap. The latest scheduled finish determines the total duration.
function planDuration(plan) {
  if (plan.end!=null) return plan.end-plan.start;
  let span=0;
  for (const row of plan.rows) {
    if (row.ended==null&&(row.due==null||row.duration==null)) return null;
    span=Math.max(span,(row.ended??(row.due+row.duration))-plan.start);
  }
  return span;
}
function historySummary() {
  const {log,plan,health}=live;
  if (!log) return;
  $("historySummary").hidden=false;
  if (!$("fullDownload").firstChild) $("fullDownload").append($("download"));
  const idle=plan.start==null, elapsed=(plan.end??live.second)-plan.start;
  const span=planDuration(plan);
  $("historyStatus").textContent=title(plan.state);
  $("started").textContent=idle?"No experiment started since startup.":"Started · "+live.started_at;
  $("elapsed").textContent=idle?"—":hms(elapsed);
  $("span").textContent=idle?"—":span==null?"Open-ended":hms(span);
  $("remaining").textContent=idle?"—":span==null?"Unknown":hms(Math.max(0,span-elapsed));
  $("downloadExperiment").disabled=idle||exporting;
  $("logSize").textContent=log.indexing?"Counting…":(log.bytes/1024).toFixed(1)+" KiB";
  $("recordCount").textContent=log.indexing?"…":log.records.toLocaleString();
  $("logFree").textContent=health.flash_free_kib==null?"—":health.flash_free_kib+" KiB";
  const first=log.oldest;
  const stamp=first&&first[4]!=null?new Date(first[4]*1000).toLocaleString()+" (browser time)":
    first?first[0]+" · "+hms(first[1])+" after startup · date unavailable":"";
  $("oldest").textContent=log.indexing?"Checking earlier events…":first?
    "Oldest event · "+first[2]+" · "+first[3]+" · "+stamp:"No retained events";
  if (log.damaged) $("oldest").textContent+=" · Damaged history detected";
}
function showEvents(data) {
  historyData=data;
  $("retention").textContent="Latest "+data.events.length+" of "+data.total+
    (live.appliance?" events since startup · Newest first.":" events · Newest first. Download includes all retained events.");
  const groups={Failures:["Failure","Experiment"],Controls:["Station","Float","Clock"],Signals:["DAS"]};
  const group=groups[$("filter").value];
  const list=document.createDocumentFragment();
  for (const event of data.events.slice().reverse()) {
    if (group&&!group.includes(event.kind)) continue;
    if (list.childNodes.length===512) {
      $("retention").textContent="Showing the latest 512 matches. Download includes "+data.events.length+" of "+data.total+" events.";
      break;
    }
    const box=element("div",undefined,"event");
    const signals=event.kind==="DAS", lights=expectedLights(event.word);
    const detail=element("span",signals?lights:eventText(event));
    if(!signals) detail.append(element("small",lights));
    box.append(element("time",event.time),element("strong",signals?"Signals":event.kind==="Station"?"Controls":event.kind,"accent"),
      detail,element("span",event.level.toFixed(1)+" in"));
    list.append(box);
  }
  if (!list.childNodes.length) list.append(element("p","No matching events yet."));
  $("events").replaceChildren(list);
}
$("filter").onchange=()=>{if(historyData) showEvents(historyData);};
let exporting=false, readingEvents=false;
async function downloadLog(experiment) {
  if (exporting) return;
  exporting=true;
  $("download").disabled=$("downloadExperiment").disabled=true;
  try {
    const data=await request(experiment?"experiment":live.appliance?"export":"history");
    // A tab can survive a role change at the same address. Check the actual response.
    const header=live.appliance?data:data.metadata;
    const kind=experiment?"experiment":live.appliance?"appliance":"history";
    if (header?.station!==stationId||header.format!==stationId+"-"+kind+"-v1"||
        data.state?.format!==stationFormat)
      throw Error("Wrong simulation. No file saved. Reload and check for Lift Station or Sand Filter.");
    if (data.state.run!==live.run || (experiment&&data.state.plan.start!==live.plan.start))
      throw Error("Experiment changed. Review History and download again.");
    download(header.station+(experiment?"-experiment":"-history"),data);
    if (data.start_retained===false||data.storage_error||data.damaged_records_or_segments)
      notice("History may be incomplete. Check the downloaded records.");
  } catch(e) {notice(e.message);}
  finally {
    exporting=false;
    $("download").disabled=false;
    if (live.log) historySummary();
  }
}
$("download").onclick=()=>downloadLog(false);
$("downloadExperiment").onclick=()=>downloadLog(true);
function navigate(next) {
  page=next;
  for (const key of ["station","experiment","history"]) $(key).hidden=key!==next;
  document.querySelectorAll("nav button").forEach(b=>{
    if (b.dataset.page===next) b.setAttribute("aria-current","page"); else b.removeAttribute("aria-current");
  });
  $("heading").textContent={station:"Tank and pumps",experiment:"Experiment",history:sand?"Sand Filter history":"Lift Station history"}[next];
  notice("");window.scrollTo(0,0);
  if (live) render(live);
}
document.querySelectorAll("[data-page]").forEach(b=>b.onclick=()=>navigate(b.dataset.page));
if (location.hash==="#experiment") navigate("experiment");
// Compare completed fixture seconds with elapsed browser time. Discard gaps and speed changes.
let samples=[], movingSpeed=false;
function showPace(data) {
  const now=performance.now()/1000, prev=samples.at(-1);
  if (!data.speed||!prev||prev.speed!==data.speed||prev.run!==data.run||
      prev.second>data.second||now-prev.now>3) samples=[];
  if (!data.speed) {
    $("actualSpeed").textContent="Paused";
    return;
  }
  samples.push({now,second:data.second,run:data.run,speed:data.speed});
  while(samples.length>8||now-samples[0].now>6) samples.shift();
  const elapsed=now-samples[0].now;
  if (elapsed<.5) { $("actualSpeed").textContent="Measuring speed…"; return; }
  const actual=(data.second-samples[0].second)/elapsed;
  const minutes=Math.max(1,Math.round(actual)), hours=Math.floor(minutes/60), rest=minutes%60;
  $("actualSpeed").textContent=(hours?hours+" hr"+(rest?" "+rest+" min":""):minutes+" min")+" / real min";
}
function render(data) {
  if (data.format!==stationFormat) {
    $("offline").textContent="Simulation changed. Reload this page to see the new controls.";
    throw Error("Simulation changed");
  }
  const restarted=live&&data.run!==live.run;
  if (restarted) {
    lastPlan=""; historyData=null;
  }
  if (data.speeds&&live!==data) showPace(data);
  live=data;
  const enabled=inflowOn(), scheduled=live.inflow_until!=null;
  const selected=activeFlow();
  if ($("flowMode").value!==selected) $("flowMode").value=selected;
  $("flowMode").classList.toggle("heavy",selected==="heavy");
  $("flowMode").disabled=!live.flow;
  $("flowMode").title=!live.flow?"Restart the fixture for live inflow controls":
    live.plan.state==="running"?"Inflow for this experiment":"Inflow from four homes";
  $("planFlow").querySelector('[value="heavy"]').disabled=!live.flow;
  $("inflow").setAttribute("aria-pressed",String(enabled));
  $("inflow").textContent=enabled?"Inflow ON":"Inflow OFF";
  $("inflow").title=enabled?"Stop inflow":"Enable inflow";
  $("flowLabel").textContent=scheduled?(enabled?"Paused by experiment":"Experiment pause"):"4 homes";
  $("flowDetail").textContent=scheduled?hms(live.inflow_until-live.second)+" left":enabled?live.inflow:"Tap to enable inflow";
  $("stamp").textContent=live.time;
  $("runElapsed").textContent="Elapsed "+duration(live.second,false);
  if (!live.speeds) {
    const device=live.appliance==="Pico trial"?"Software trial":"Test fixture";
    $("target").textContent=device;
    document.title=(sand?"Sand Filter":"Lift Station")+" · "+device;
    $("device").hidden=false;
    $("deviceMode").textContent=live.pending?"Applying change…":device+" · Real time";
    $("clockLabel").textContent=live.synchronized?live.date:"Time unsynchronized";
    $("stamp").textContent=live.clock;
    const source=live.appliance==="Pico trial"?"Workstation clock":
      live.second-live.last_sync>3700?"Last sync "+duration(live.second-live.last_sync,false)+" ago":"Internet clock";
    $("source").textContent=live.synchronized?source+" · "+live.zone:"At time unavailable";
    const h=live.health;
    $("outputMode").textContent=h.outputs==="K.9"?"Fixture outputs enabled":"Outputs disconnected";
    $("health").hidden=false;
    $("health").classList.toggle("warn",h.storage_error||h.missed>0);
    $("health").textContent=[expectedLights(live.word),h.missed+" missed readings",
      "Largest delay "+h.worst_ms+" ms",h.busy_pct==null?"":"Processor use "+h.busy_pct+"%",
      h.free_min==null?"Checking memory":Math.floor(h.free_min/1024)+" KiB minimum free memory",
      h.storage_error?"Storage error · download may be incomplete":"Storage OK",
      live.last_sync===null?"Awaiting time sync":"Clock set "+duration(live.second-live.last_sync,false)+" ago"].filter(Boolean).join(" · ");
  }
  if (live.speeds) {
    $("pacing").hidden=false;
    $("clockLabel").textContent=live.date;
    $("stamp").textContent=live.clock;
    lastSpeed=live.run_speed||live.speed||lastSpeed;
    if (!movingSpeed) {
      // Give slow operation more travel. Never round the thumb to a preset.
      $("speed").value=100*Math.log(lastSpeed)/Math.log(live.speeds.at(-1));
    }
    $("pauseBtn").setAttribute("aria-pressed",String(!!live.speed));
    $("pauseBtn").title=live.speed?"Pause fixture":"Run fixture";
    $("pauseBtn").innerHTML=live.speed?icon("play")+"Running":icon("pause")+"Paused";
  }
  renderPlan();
  if (restarted) notice("The fixture restarted. Check for Lift Station or Sand Filter before making changes.");
  if (page==="station") drawStation();
  if (page==="history") historySummary();
  if (page==="history"&&!readingEvents&&historyData?.total!==live.history) {
    readingEvents=true;
    request(live.live_fields?"events":"history").then(data=>{
      if ((data.run??data.state?.run)!==live.run || (historyData&&data.total<historyData.total)) return;
      if (data.log) { live.log.oldest=data.log.oldest; historySummary(); }
      showEvents(data);
    }).catch(()=>connection(false)).finally(()=>readingEvents=false);
  }
}
$("pauseBtn").onclick=()=>send({op:"speed",speed:live.speed?0:lastSpeed});
$("speed").onpointerdown=()=>movingSpeed=true;
$("speed").onpointerup=$("speed").onpointercancel=()=>movingSpeed=false;
$("speed").onchange=()=>{
  movingSpeed=false;
  const rate=live.speeds.at(-1)**(Number($("speed").value)/100);
  send({op:"rate",speed:Number(rate.toFixed(4))});
};
$("inflow").onclick=()=>{
  const paused=inflowOn();
  if (!paused||live.plan.state!=="running") return send({op:"inflow",paused});
  dialog("Stop inflow?", "Stop inflow",()=>({op:"inflow",paused,confirmed:true}),"Keep inflow ON")
    .append(element("p","The experiment stays on schedule. Water stays off until you turn it back on, even after a scheduled pause ends."));
};
$("flowMode").onchange=()=>{
  const flow=$("flowMode").value, current=activeFlow();
  $("flowMode").value=current;
  if (flow===current) return;
  if (live.plan.state!=="running") return send({op:"flow",flow});
  dialog("Change experiment inflow?", "Use "+flowNames[flow],()=>({op:"flow",flow,confirmed:true}),"Keep "+flowNames[current])
    .append(element("p","Change from "+flowNames[current]+" to "+flowNames[flow]+" for the rest of this experiment? Scheduled pauses stay in place."));
};
function notice(message) {
  const out=$("dialog").open?$("error"):$("notice");
  out.textContent=message;
  out.hidden=!message;
}
function connection(online) {
  offline=!online;
  if(online) document.querySelector("main").classList.remove("awaiting");
  $("offline").hidden=online;
  $("link").className=online?"live":"warn";
  $("link").textContent=online?"Fixture online":"Fixture offline";
  document.querySelector("main").inert=offline;
  $("setup").disabled=offline||busy||live?.appliance!=="Pico 2 W";
  $("apply").disabled=offline||busy;
  $("speed").disabled=offline||busy;
}
// Each next URL acknowledges the last piece. Decode UTF-8 only after joining the bytes.
async function request(path,body) {
  const headers={"X-Fixture-Page":"1"};
  const options=body?{method:"POST",body:JSON.stringify(body),headers:{...headers,"Content-Type":"application/json"}}:{headers};
  const parts=[];
  let next="api/"+path;
  while (next) {
    const controller=new AbortController();
    const timeout=setTimeout(()=>controller.abort(),(path==="export"||path==="experiment")?60000:10000);
    try {
      const res=await fetch(next,{...(parts.length?{headers}:options),signal:controller.signal});
      if (!res.ok && (parts.length||path!=="control"||res.status>=500)) throw Error("Could not read fixture state.");
      const cursor=res.headers.get("X-Fixture-Next");
      if (!cursor&&!parts.length) return await res.json();
      if (cursor&&!/^[a-f0-9]+-[0-9]+$/.test(cursor)) throw Error("Invalid transfer.");
      parts.push(await res.arrayBuffer());
      next=cursor?"api/next/"+cursor:null;
    } finally {clearTimeout(timeout);}
  }
  return JSON.parse(await new Blob(parts).text());
}

function updateFields(keys,values) {
  if (keys.length!==values.length) throw Error("Reading format changed.");
  return Object.fromEntries(keys.map((key,i)=>[key,values[i]]));
}

async function readStation(previous) {
  if (!previous?.live_fields) return request("state");
  const reading=await request("live");
  if(reading.boot&&!reading.run) {location.reload();throw Error("Fixture entered test mode.");}
  return unpackReadings(previous,reading);
}

// Only the fixture can supply a new reading. Reuse a plan only for the same run and definition.
function unpackReadings(previous,data) {
  if (data.run!==previous.run || data.definition!==previous.definition ||
      data.steps.length!==previous.plan.rows.length) return request("state");
  const [fields,healthFields]=previous.live_fields;
  const [state,flow,end]=data.plan, [bytes,records,damaged]=data.log;
  const names={a:"active",p:"pending",d:"done",c:"cancelled"};
  const rows=previous.plan.rows.map((row,i)=>({...row,state:names[data.steps[i]]}));
  for (const [i,due,ended] of data.times) Object.assign(rows[i],{due,ended});
  // Older firmware omitted on-time completions. Fetch the recorded time in that case.
  if (rows.some(row=>row.state==="done"&&row.ended==null)) return request("state");
  const log=bytes==null?{indexing:true}:{bytes,records,damaged,oldest:previous.log.oldest};
  return {...previous,...updateFields(fields,data.values),log,next_read_ms:data.next_read_ms,
    health:{...previous.health,...updateFields(healthFields,data.health)},
    plan:{...previous.plan,state,flow,end,rows}};
}
let sequence=0, setupRun=null, pollTimer;
// A deadline schedules a read only. It never changes a panel indication.
function schedulePoll() {
  clearTimeout(pollTimer);
  const wait=!offline && live?.pending && Number.isInteger(live.next_read_ms)?live.next_read_ms+10:750;
  pollTimer=setTimeout(poll,wait);
}
const lostMessage=$("offline").textContent;
// The radio can disappear before the final reply reaches the phone. Never repeat the POST.
function setupHandoff(confirmed) {
  setupRun=live.run;
  $("dialog").close();
  connection(false);
  $("link").textContent=confirmed?"Setup starting":"Check Wi-Fi";
  if (confirmed) $("offline").replaceChildren(
    "System restarting. Join the ",element("strong",live.setup_ssid),
    " Wi-Fi network to continue. If setup doesn’t open, go to http://192.168.4.1/"
  );
  else $("offline").textContent=`Look for ${live.setup_ssid} in Wi-Fi settings. If it appears, join it and open http://192.168.4.1/`;
}
async function send(data,revision=live.revision) {
  if (busy||offline) return;
  if (live.pending) return notice("Waiting for the next simulation reading. Try again in a second.");
  clearTimeout(pollTimer);
  busy=true; $("speed").disabled=true; document.querySelector("main").inert=true; sequence++; notice(""); $("apply").disabled=true;
  try {
    let result;
    try {
      const command={...data,revision};
      if(live.live_fields) command.reply="live";
      result=await request("control",command);
      if(Array.isArray(result.values)) result=await unpackReadings(live,result);
    } catch (error) {
      if (data.op==="setup") return setupHandoff(false);
      throw error;
    }
    if(result.service===true){
      setupRun=live.run;
      $("dialog").close();
      connection(false);
      $("offline").textContent="Restarting in Service Test. Keep the rear power adapter unplugged. Reopen this address if the page does not refresh.";
      return;
    }
    if (result.setup===true) return setupHandoff(true);
    if (data.op==="setup"&&result.error) {
      notice(result.error);
      return;
    }
    // An older, still-running fixture accepts the plan and inlet separately. Never retry on a poll.
    if (data.op==="begin"&&result.plan?.state==="running"&&result.mode==="standby"&&!result.error)
      result=await request("control",{op:"inflow",paused:false,revision:result.revision});
    if (result.error) {
      const message=result.error.replace(/^Restore (\w+) before changing its fault$/,(_,key)=>
        "Clear the current failure for "+(parts[key]||"this equipment")+" first.");
      notice(message+(result.error.includes("fixture changed")&&$("dialog").open?" Close this form and reopen it.":""));
      render(await request("state"));
    } else {
      $("dialog").close(); render(result);
    }
  } catch {
    connection(false);notice("Could not confirm the change. Check the live state before trying again.");
  } finally {
    busy=false;$("speed").disabled=false;document.querySelector("main").inert=offline;$("apply").disabled=offline;
    schedulePoll();
  }
}
async function poll() {
  const id=sequence;
  if (!busy) {
    try {
      const result=await readStation(live);
      if (id===sequence && (!setupRun || result.run!==setupRun || result.setup_pending===false)) {
        const stayedOnline=setupRun===result.run;
        if (setupRun) {
          setupRun=null;
          $("offline").textContent=lostMessage;
        }
        render(result);connection(true);
        if (stayedOnline) notice("Setup did not start. Tap the mountain icon to try again.");
      }
    } catch {if (id===sequence&&!setupRun) connection(false);}
  }
  if(id===sequence && !busy) schedulePoll();
}
document.querySelector("main").inert=true;
poll();
