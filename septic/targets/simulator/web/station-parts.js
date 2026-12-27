"use strict";
// Common panel artwork and labels. Each station supplies its own states, counts and controls.
const StationParts = Object.freeze({
  floatFields: [['high_water','High Water','Water above the high-water float'],['lag_float','Lag','Additional pumping request'],['lead_float','Lead','Lead pumping request'],['stop_float','Stop','Normal pumping cutoff'],['redundant_off_float','Redundant Off','Physical simulation only; not read by the lakeside monitor']],
  floatNames: {high_water:'high',lag_float:'lag',lead_float:'lead',stop_float:'stop',redundant_off_float:'ro'},
  float: '<svg viewBox="0 0 46 26" aria-hidden="true"><circle cx="5" cy="13" r="3" fill="currentColor"/><g class="float-arm"><path d="M5 13h12" stroke="currentColor" stroke-width="2"/><rect x="17" y="8" width="22" height="10" rx="4" fill="currentColor"/><path class="hold-mark" d="m24 10 7 6m0-6-7 6" stroke="#ff6868" stroke-width="2"/></g></svg>',
  pump: '<svg viewBox="0 0 56 44" aria-hidden="true"><path d="M19 13h20v25H19ZM22 13V7h14v6M26 7V3h6v4M16 41h26" fill="none" stroke="currentColor" stroke-width="3" stroke-linejoin="round"/><path class="pump-outlet" d="M39 30h12V20h-5v5h-7" fill="none" stroke="currentColor" stroke-width="3"/><path d="M24 20h10M24 25h10M24 30h10" fill="none" stroke="currentColor" stroke-width="2"/><path class="outlet-x" d="M48 16l7 7m0 -7l-7 7" stroke="#c72525" stroke-width="2"/></svg>',
  relay: '<div class="relay" id="alternator" aria-label="Alternator selector"><div class="relay-title">Alternator</div><button class="relay-position" data-alternator="A" title="Set the alternating relay to A">A</button><span class="relay-led" data-led="A" title="Alternator A selection light"></span><button class="relay-position" data-alternator="ALTERNATE" title="Set the alternating relay to ALTERNATE">ALTERNATE</button><button class="relay-knob" aria-label="Rotate alternator" title="Move to the next alternating relay setting"><span class="relay-handle"></span></button><button class="relay-position" data-alternator="B" title="Set the alternating relay to B">B</button><span class="relay-led" data-led="B" title="Alternator B selection light"></span></div>',
  meter: '<span><b class=hours><span class=whole-hours>0000</span><span class=fraction-hours>0</span></b><small>h</small></span><span><b class=cycles>0</b><small title="Pump starts"><svg viewBox="0 0 12 10" role="img" aria-label="Pump starts"><title>Pump starts</title><path d="M0 8H4V1H12" fill="none" stroke="currentColor" stroke-width="1.4"/></svg></small></span>',
  // Show tenths of an hour and whole starts on the panel's two mechanical counters.
  drawMeter(meter, seconds, cycles) {
    const hours=(seconds/3600).toFixed(1).split('.');
    meter.querySelector('.whole-hours').textContent=hours[0].padStart(4,'0');
    meter.querySelector('.fraction-hours').textContent=hours[1];
    meter.querySelector('.hours').setAttribute('aria-label',hours.join('.')+' hours');
    meter.querySelector('.cycles').textContent=String(cycles).padStart(6,'0');
  }
});
