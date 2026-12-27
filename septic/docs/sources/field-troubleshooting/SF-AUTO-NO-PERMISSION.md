## Confirm the tank is calling and the timer is due

1. Record the water level and pump switch positions. Normal automatic operation requires Redundant Off to be up to enable pumping and Stop to be up to pass that supply. Confirm a Lead request and an expected dose. If High Water is active, address it first. Exclude that condition from this comparison because the HL relay can supply automatic permission through another path.

2. If available and current, record **IN2** (control power after the Relays Breaker), **IN8** (automatic permission before Stop), **IN3** (on the far side of Stop) and **IN9** (timed Lead request). With control power present, a missing IN8 signal points upstream of Stop. If IN8 is on but IN3 is off, check the Stop path. With IN3 on, check timer and demand before suspecting both pump circuits.

3. There are no documented installed run lamps. The alarm relay faces are shown for identification. Read a relay LED as coil or indicator evidence only after verifying the full model and its legend. If qualified access is needed, write down the observed float conditions and transfer at step 4. Do not test by running in MAN with low water.

<!-- electrical-tests -->
## 4 · Qualified electrician · Divide the automatic supply path

**VAC, relays installed.** Black on **R1 socket 7** (IN.COM1), red as listed. Confirm LL = R1 and HL = R2 by wiring tags. Expect nominal 120 VAC at each endpoint.

| Red probe | If the previous checkpoint is live and this one is absent |
|---|---|
| R1 **6** (IN2) | First checkpoint. Trace the IN2 control feed from the Relays Breaker under isolation. |
| R2 **1** | Check the Redundant Off float path to R2 using isolated wiring tests. |
| R2 **4** or R1 **2** | R2 should be released with High Water inactive. Check the R2 NC path 1–4 and the connection to R1 2. If R2 is actuated unexpectedly, investigate its High Water input first. |
| R1 **8** and then R3 **6** | With R1 2 across 7 powered and 6 live, loss at 8 points to R1 transfer or socket. With 8 live but R3 6 absent, isolate and check F4 (Stop), its terminals and leads. |

**Bench.** If R1 fails transfer, isolate, prove dead and remove it. Identify the full model and test the isolated coil and released contacts, or use a verified compatible spare. Removing R2 opens its normal 1–4 path and High Water 6–8 path. Reinstall before a functional test.

If R3 6 is live and Lead demand persists without a dose, check **Time_Delay_Relay 2 to 7** (timer input) and **3 to 7** (timed output) during the expected ON interval. Expect nominal 120 VAC at both. Loss at 2 leads back to R3 and Lead. Output absent with input present leads to timing configuration, timer and socket.

**Return to service.** Restore the confirmed relay, timer and pump settings. Verify automatic delivery, Stop shutoff and low-water protection through approved functional checks.
