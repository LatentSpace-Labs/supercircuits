# Gate drive rows

| Topic | Check |
|---|---|
| Drive level | Minimum driver supply >= the lowest Vgs at which Rds(on) is specified; maximum (with ringing) <= Vgs abs max. |
| UVLO | Driver UVLO falling (min) >= that Vgs, or the switch runs in its linear region during brown-out and overheats. High-side UVLO on the bootstrap rail too. |
| Peak current | Ipk = Vdrive / (R_driver + Rg + Rg_int). It sets the Miller plateau time: t ~ Qgd / I_plateau. |
| Gate loop ringing | Series RLC of loop inductance, total gate resistance and Ciss. zeta = (R/2) sqrt(C/L); critical R = 2 sqrt(L/C). The checker gives both. Short loop first, resistance second. |
| Separate on/off | Rg_on sets dv/dt and EMI at turn-on; Rg_off (often with a diode) keeps the off-state hold strong. |
| Miller turn-on | On the off switch: dv/dt x Cgd x (Rg_off + R_sink + Rg_int) against Vth min at the hottest Tj. Fixes: lower off-path R, negative off voltage, Miller clamp pin, slower dv/dt on the other switch. |
| Common-source inductance | Any inductance shared by the gate return and the power current (a sense resistor, a shared via, a TO-247 source lead) adds L x di/dt to the gate loop. Use a Kelvin source pin or route the driver return to the source pad, not the plane. |
| Bootstrap | C >= (Qg + I_load x t_on_max) / allowed droop, with DC-bias retention. Refresh needs a minimum low-side on-time; series R slows it. 100 % duty needs a charge pump or isolated supply. First pulse needs a precharge (low-side on first). Bootstrap diode reverse recovery adds to switch-node ringing. |
| Isolated drivers | CMTI above the measured switch-node dv/dt with margin; isolated supply with its own UVLO; creepage and clearance for the working voltage (compliance checklist). |
| Dead time | >= turn-off delay and fall of the switch at your Rg (datasheet, not the front page) + driver delay mismatch over temperature. Too long costs body-diode or reverse-conduction loss and reverse recovery. |
| Pull-down | Gate-source resistor at the switch so a missing driver supply cannot let the gate float on. |
