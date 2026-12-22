"""The simulated building and the control logic inside each field controller.

Nothing here knows about BACnet. A Pt is one point with a 16-level priority array; controllers run their
sequences by commanding their own points at priority 16, so an override at 8 wins and the building responds.
The sequences are written out in docs/VIRTUAL_JACE.md, so tools that infer sequences have a known answer.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, tzinfo

AIR = 1.2 * 1.006 / 1000.0  # kW per (L/s · K)


def clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else hi if x > hi else x


@dataclass
class Pt:
    """One point. Binary values are 0/1, multistate 1..N."""

    name: str
    kind: str                       # AI AO AV BI BO BV MSI MSO MSV
    units: str | None = None
    value: float = 0.0
    desc: str = ""
    states: list[str] | None = None
    commandable: bool = False       # has a priority array on the wire
    writable: bool = False          # accepts present-value writes
    # how the station treats it
    export_at: frozenset = frozenset()   # BACnet Writable priorities of the station's export descriptor
    limits: tuple | None = None     # analog: (low, high); binary: (None, alarm value)
    his: float | None = None        # station history interval in seconds; 0 = on change
    exported: bool = True
    inst: int = 0
    pa: list = field(default_factory=lambda: [None] * 16)
    default: float = 0.0
    fault: bool = False
    alarm: bool = False
    oos: bool = False

    def __post_init__(self):
        self.value = float(self.value)
        self.default = self.value

    def active(self) -> tuple[int, float] | None:
        for i, v in enumerate(self.pa):
            if v is not None:
                return i + 1, v
        return None

    def command(self, value: float | None, priority: int = 16) -> None:
        """Set or (None) release one priority level. A point with no array just takes the value."""
        if not self.commandable:
            if value is not None:
                self.value = float(value)
            return
        self.pa[priority - 1] = None if value is None else float(value)
        a = self.active()
        self.value = a[1] if a else self.default


class PI:
    def __init__(self, kp: float, ti: float, lo: float = 0.0, hi: float = 100.0):
        self.kp, self.ti, self.lo, self.hi, self.i = kp, ti, lo, hi, 0.0

    def run(self, err: float, dt: float) -> float:
        self.i = clamp(self.i + self.kp * err * dt / self.ti, self.lo, self.hi)
        return clamp(self.kp * err + self.i, self.lo, self.hi)

    def reset(self, value: float = 0.0) -> None:
        self.i = value


def approach(now: float, target: float, dt: float, tau: float) -> float:
    return target + (now - target) * math.exp(-dt / tau)


def lin(x: float, x0: float, y0: float, x1: float, y1: float) -> float:
    return y0 + (clamp(x, x0, x1) - x0) * (y1 - y0) / (x1 - x0)


class Controller:
    """One field controller: identity, address and points. Subclasses add control() and physics()."""

    net = 2001
    vendor_id, vendor, model, firmware = 999, "Simulated Controls", "SIM-1", "1.0"
    max_apdu, segmentation = 480, "noSegmentation"
    av_arrays = True     # do AV/BV objects carry priority arrays?

    def __init__(self, plant: "Plant", name: str, mac: int):
        self.plant, self.name, self.mac = plant, name, mac
        self.online = True
        self.instance = self.net * 1000 + mac
        self.points: dict[str, Pt] = {}
        self._next: dict[str, int] = {}
        self.build()

    def add(self, name: str, kind: str, value: float = 0.0, units: str | None = None, desc: str = "", *,
            w: bool = False, export=(), limits=None, his=None, states=None, exported=True, prefix: str | None = None) -> Pt:
        full = f"{prefix or self.name}_{name}" if prefix != "" else name
        is_out = kind in ("AO", "BO", "MSO")
        pt = Pt(full, kind, units or ("noUnits" if kind[0] == "A" else None), value, desc, states=states,
                commandable=is_out or (w and self.av_arrays), writable=is_out or w,
                export_at=frozenset(export), limits=limits, his=his, exported=exported)
        pt.inst = self._next[kind] = self._next.get(kind, 0) + 1
        self.points[full] = pt
        return pt

    def build(self) -> None: ...

    def control(self, dt: float) -> None: ...

    def physics(self, dt: float) -> None: ...


class Vav(Controller):
    """Single-duct VAV with hot water reheat, modelled on a classic Spyder: 206-byte APDU, no segmentation,
    and AV/BV objects with no priority array (a write there is a plain write)."""

    net = 2001
    vendor_id, vendor, model, firmware = 17, "Honeywell", "Spyder", "1.07 (build 01)"
    max_apdu, av_arrays = 206, False
    FMAX, FMIN, FHEAT = 300.0, 60.0, 130.0

    def build(self) -> None:
        a = self.add
        self.znt = a("ZNT", "AI", 21.4, "degreesCelsius", "Zone temperature", limits=(14.0, 28.0), his=900)
        self.dat = a("DAT", "AI", 16.0, "degreesCelsius", "Discharge air temperature", his=900)
        self.flow = a("Flow", "AI", 60.0, "litersPerSecond", "Airflow", his=900)
        self.sp = a("ZNT_SP", "AV", 21.5, "degreesCelsius", "Occupied zone temperature setpoint", w=True, export={8})
        self.eff = a("ZNT_Eff_SP", "AV", 21.5, "degreesCelsius", "Effective zone temperature setpoint", his=900)
        self.flow_sp = a("Flow_SP", "AV", 60.0, "litersPerSecond", "Airflow setpoint", his=900)
        self.occ = a("Occ_Cmd", "BV", 1, desc="Occupancy command from the station", his=0, w=True)
        self.dmpr = a("Dmpr", "AO", 40.0, "percent", "Damper position command", export={8}, his=900)
        self.vlv = a("HW_Vlv", "AO", 0.0, "percent", "Reheat valve", export={8}, his=900)
        self.real_pos = 40.0
        self.cool, self.heat, self.flow_pi = PI(18, 900), PI(22, 900), PI(0.12, 60)
        self.t = 21.4 + 0.2 * math.sin(self.mac * 2.0)
        self.ua = 0.040 + 0.004 * (self.mac % 3)

    def control(self, dt: float) -> None:
        occ = self.occ.value > 0
        self.eff.value = self.sp.value if occ else min(self.sp.value, 17.0)
        cool_sp = self.eff.value + 1.0 if occ else 28.0
        c = self.cool.run(self.znt.value - cool_sp, dt)
        h = self.heat.run(self.eff.value - self.znt.value, dt)
        airflow = self.plant.ahu.sf_sts.value > 0
        fmin = self.FMIN if occ else 0.0
        target = max(fmin + c / 100 * (self.FMAX - fmin), h / 100 * self.FHEAT if airflow else 0.0)
        self.flow_sp.value = round(target if airflow else 0.0, 1)
        if airflow:
            self.dmpr.command(round(self.flow_pi.run(self.flow_sp.value - self.flow.value, dt), 1))
        else:
            self.flow_pi.reset(30.0)
            self.dmpr.command(30.0)
        self.vlv.command(round(h, 1) if airflow else 0.0)

    def physics(self, dt: float) -> None:
        p = self.plant
        if f"{self.name}:damper_stuck" not in p.faults:
            self.real_pos = approach(self.real_pos, self.dmpr.value, dt, 25)
        dsp = max(0.0, p.ahu.dsp_true)
        flow = self.FMAX * 1.15 * (self.real_pos / 100) * math.sqrt(dsp / 250.0)
        self.flow.value = round(max(0.0, flow + p.noise(self.mac) * 1.5 if flow > 5 else 0.0), 1)
        hw = p.plant_hw.coil_factor()
        rise = min(28.0, (self.vlv.value / 100) * 5.0 * hw / max(AIR * max(flow, 25.0), 1e-6)) if flow > 5 else 0.0
        self.heat_kw = AIR * flow * rise
        self.dat.value = round(approach(self.dat.value, (p.ahu.sat_true if flow > 5 else self.t) + rise, dt, 60), 2)
        q = AIR * flow * (self.dat.value - self.t) + p.gains(self.mac) - self.ua * (self.t - p.oat)
        self.t += q * dt / 6500.0
        if f"{self.name}:sensor_open" in p.faults:
            self.znt.value, self.znt.fault = -40.0, True
        else:
            self.znt.value, self.znt.fault = round(self.t + p.noise(self.mac + 40) * 0.05, 2), False


class Ahu(Controller):
    net = 2002
    vendor_id, vendor, model, firmware = 364, "Distech Controls, Inc.", "ECB-650", "1.0.19.1"
    av_arrays = True

    def build(self) -> None:
        a = self.add
        self.sat = a("SAT", "AI", 14.0, "degreesCelsius", "Supply air temperature", his=900)
        self.rat = a("RAT", "AI", 22.0, "degreesCelsius", "Return air temperature", his=900)
        self.mat = a("MAT", "AI", 15.0, "degreesCelsius", "Mixed air temperature", his=900)
        self.oat = a("OAT", "AI", -10.0, "degreesCelsius", "Outside air temperature", his=900)
        self.dsp = a("DSP", "AI", 250.0, "pascals", "Duct static pressure", his=900)
        self.fdp = a("Filter_DP", "AI", 90.0, "pascals", "Filter differential pressure", limits=(None, 250.0))
        self.sf_sts = a("SF_Sts", "BI", 1, desc="Supply fan status", his=0)
        self.frz = a("Freeze_Alm", "BI", 0, desc="Freezestat, mixed air below 2 °C", limits=(None, 1))
        self.sat_sp = a("SAT_SP", "AV", 14.0, "degreesCelsius", "Supply air temperature setpoint", w=True, export={8}, his=900)
        self.dsp_sp = a("DSP_SP", "AV", 250.0, "pascals", "Duct static pressure setpoint", w=True, export={8})
        self.occ = a("Occ_Cmd", "BV", 1, desc="Occupancy command from the station", his=0, w=True, export={8})
        self.mode = a("Mode_Sts", "MSI", 1, desc="Operating mode", states=["Off", "Heating", "Economizer", "Cooling"])
        self.sf_cmd = a("SF_Cmd", "BO", 1, desc="Supply fan start/stop", export={8}, his=0)
        self.sf_spd = a("SF_Spd", "AO", 60.0, "percent", "Supply fan VFD speed", export={8}, his=900)
        self.oad = a("OA_Dmpr", "AO", 20.0, "percent", "Outside air damper", export={8}, his=900)
        self.hwv = a("HW_Vlv", "AO", 0.0, "percent", "Hot water valve", export={8}, his=900)
        self.chwv = a("CHW_Vlv", "AO", 0.0, "percent", "Chilled water valve", export={8}, his=900)
        self.sat_true, self.dsp_true, self.on_for, self.kw, self.heat_kw, self.cool_kw = 14.0, 250.0, 999.0, 0.0, 0.0, 0.0
        self.temp_pi, self.dsp_pi = PI(2.0, 150, -100, 100), PI(0.08, 40, 0, 100)
        self.dsp_pi.reset(60)
        self.night, self.frozen = False, 0.0

    def control(self, dt: float) -> None:
        p = self.plant
        temps = [v.t for v in p.vavs]
        if min(temps) < 16.0:
            self.night = True
        elif min(temps) > 18.0:
            self.night = False
        occ = self.occ.value > 0
        run = (occ or self.night) and not self.frz.value
        self.sf_cmd.command(1 if run else 0)
        self.sat_sp.command(round(lin(p.oat_sensor, 0.0, 16.0, 18.0, 13.0), 1))  # reset: 16 °C at 0 OAT to 13 °C at 18
        if self.sf_sts.value > 0:
            self.sf_spd.command(round(max(25.0, self.dsp_pi.run(self.dsp_sp.value - self.dsp.value, dt)), 1))
            u = self.temp_pi.run(self.sat_sp.value - self.sat.value, dt)
            oa_min = 20.0 if occ else 0.0
            econ = occ and p.oat_sensor < 18.0
            oa, chw, hw = oa_min, 0.0, max(0.0, u)
            if u < 0:
                if econ:
                    # the colder it is, the less damper a degree of cooling needs
                    reach = min(1.0, 8.0 / max(1.0, self.rat.value - p.oat_sensor))
                    oa = oa_min + clamp(-u / 50, 0, 1) * (100 - oa_min) * reach
                    chw = clamp((-u - 50) * 2, 0, 100)
                else:
                    chw = -u
            oa *= clamp((self.mat.value - 5.0) / 4.0, 0.0, 1.0)  # mixed air low limit
            if chw > 0 and p.oat_sensor < 12.0:  # mechanical cooling lockout
                chw = 0.0
            self.mode.value = 2 if hw > 1 else 4 if chw > 1 else 3 if oa > oa_min + 1 else 3 if econ and u < 0 else 2
        else:
            self.sf_spd.command(25.0 if run else 0.0)
            self.dsp_pi.reset(45)
            self.temp_pi.reset(0)
            oa, chw, hw = 0.0, 0.0, 0.0
            self.mode.value = 1
        hw *= clamp((38.0 - self.sat_true) / 3.0, 0.0, 1.0)  # duct high limit, on its own sensor
        self.oad.command(round(oa, 1))
        self.hwv.command(round(hw, 1))
        self.chwv.command(round(chw, 1))

    def physics(self, dt: float) -> None:
        p = self.plant
        commanded = self.sf_cmd.value > 0 and "AHU1:fan_fail" not in p.faults
        self.on_for = self.on_for + dt if commanded else 0.0
        self.sf_sts.value = 1.0 if self.on_for > 8 else 0.0
        spd = self.sf_spd.value if self.sf_sts.value else 0.0
        flow = sum(v.flow.value for v in p.vavs)
        opening = sum(v.real_pos for v in p.vavs) / (100.0 * len(p.vavs))
        self.dsp_true = approach(self.dsp_true, 1100 * (spd / 100) ** 2 / (1 + 1.6 * opening), dt, 10)
        self.dsp.value = round(max(0.0, self.dsp_true + (p.noise(1) * 2.5 if spd else 0)), 1)
        self.kw = 7.5 * (spd / 100) ** 2.7
        self.fdp.value = round((40 + 60 * (flow / 1200) ** 1.5) * (6.5 if "AHU1:filter" in p.faults else 1.0) if spd else 0.0, 1)
        ret = sum(v.t * max(v.flow.value, 1) for v in p.vavs) / sum(max(v.flow.value, 1) for v in p.vavs)
        self.rat.value = round(approach(self.rat.value, ret + 0.4, dt, 120), 2)
        oaf = self.oad.value / 100
        mat = oaf * p.oat + (1 - oaf) * self.rat.value if spd else self.rat.value - 2
        self.mat.value = round(approach(self.mat.value, mat, dt, 45), 2)
        hv = max(self.hwv.value, 35.0 if "AHU1:hw_valve_leak" in p.faults else 0.0)
        heat = hv / 100 * 32.0 * p.plant_hw.coil_factor()
        cool = self.chwv.value / 100 * 14.0 * p.plant_chw.coil_factor()
        self.heat_kw, self.cool_kw = AIR * flow * heat, AIR * flow * cool
        sat = self.mat.value + heat - cool + 0.8 * spd / 100 if spd else ret - 1.0
        self.sat_true = approach(self.sat_true, sat, dt, 50)
        if "AHU1:sat_frozen" not in p.faults:
            self.sat.value = round(self.sat_true + p.noise(2) * 0.08, 2)
        self.oat.value = round(p.oat_sensor, 2)
        self.frozen = self.frozen + dt if self.mat.value < 2.0 and spd else 0.0
        if self.frozen > 60:
            self.frz.value = 1.0      # manual reset, like a real freezestat: see the bench page
        if "AHU1:freeze_trip" in p.faults:
            self.frz.value = 1.0


class HotWater(Controller):
    net = 2002
    vendor_id, vendor, model, firmware = 5, "Johnson Controls, Inc.", "FX-PCA2513-0", "10.4"
    KW = 65.0

    def build(self) -> None:
        def a(n, *args, **k):
            return self.add(n, *args, prefix="", **k)
        c = "degreesCelsius"
        self.hws = a("HW_HWS_T", "AI", 68.0, c, "Hot water supply temperature", limits=(45.0, 95.0), his=900)
        self.hwr = a("HW_HWR_T", "AI", 58.0, c, "Hot water return temperature", his=900)
        self.dp = a("HW_DP", "AI", 60.0, "kilopascals", "Hot water loop differential pressure", his=900)
        self.gas = a("Gas_Meter_m3", "AI", 31877.0, "cubicMeters", "Natural gas meter", his=3600)
        self.b_sts = [a(f"BLR{i}_Sts", "BI", 0, desc=f"Boiler {i} status", his=0) for i in (1, 2)]
        self.b_alm = [a(f"BLR{i}_Alm", "BI", 0, desc=f"Boiler {i} lockout alarm", limits=(None, 1)) for i in (1, 2)]
        self.p_sts = a("HWP1_Sts", "BI", 0, desc="Hot water pump status", his=0)
        self.sp = a("HW_HWS_SP", "AV", 70.0, c, "Hot water supply temperature setpoint", w=True, export={8}, his=900)
        self.dp_sp = a("HW_DP_SP", "AV", 60.0, "kilopascals", "Hot water differential pressure setpoint", w=True, export={8})
        self.ena = a("HW_Plant_Ena", "BV", 1, desc="Hot water plant enable from the station", w=True, his=0)
        # boiler enables are exported with nothing under BACnet Writable: an MCP write must be refused by the station
        self.b_ena = [a(f"BLR{i}_Ena", "BO", 0, desc=f"Boiler {i} enable", his=0) for i in (1, 2)]
        self.fire = [a(f"BLR{i}_Firing", "AO", 0, "percent", f"Boiler {i} firing rate", his=900) for i in (1, 2)]
        self.p_cmd = a("HWP1_Cmd", "BO", 1, desc="Hot water pump start/stop", export={8}, his=0)
        self.p_spd = a("HWP1_Spd", "AO", 60.0, "percent", "Hot water pump VFD speed", export={8}, his=900)
        self.fire_pi, self.short, self.on_for, self.kw = PI(6, 300, 0, 200), 0.0, 0.0, 0.0
        self.t, self.burn = 68.0, True

    def coil_factor(self) -> float:
        return clamp((self.t - 25) / 45, 0, 1.3) if self.p_sts.value and self.p_spd.value > 5 else 0.0

    def control(self, dt: float) -> None:
        ena = self.ena.value > 0
        self.sp.command(round(lin(self.plant.oat_sensor, -20.0, 80.0, 10.0, 55.0), 1))  # reset: 80 at -20 to 55 at 10
        self.p_cmd.command(1 if ena else 0)
        proven = ena and self.p_sts.value > 0
        err = self.sp.value - self.hws.value
        lead_out = self.b_alm[0].value > 0
        self.short = self.short + dt if err > 4 else 0.0
        lag = self.b_ena[1].value > 0
        if self.short > 300 or lead_out:
            lag = True
        elif lag and err < -1:
            lag = False
        self.b_ena[0].command(1 if proven else 0)
        self.b_ena[1].command(1 if proven and lag else 0)
        u = self.fire_pi.run(err, dt) if proven else 0.0
        if not proven:
            self.fire_pi.reset(0)
        # the burners cycle on their own aquastat when the load is below minimum fire
        self.burn = proven and (self.hws.value < self.sp.value + (4.0 if self.burn else -1.0))
        running = [i for i in (0, 1) if self.b_sts[i].value > 0] if self.burn else []
        for i in (0, 1):
            self.fire[i].command(round(clamp(u / max(1, len(running)), 20, 100), 1) if i in running else 0.0)

    def physics(self, dt: float) -> None:
        p = self.plant
        self.b_alm[0].value = 1.0 if "BLR1:lockout" in p.faults else 0.0
        self.b_alm[1].value = 1.0 if "BLR2:lockout" in p.faults else 0.0
        self.on_for = self.on_for + dt if self.p_cmd.value > 0 and "HWP1:pump_fail" not in p.faults else 0.0
        self.p_sts.value = 1.0 if self.on_for > 5 else 0.0
        q = 0.0
        for i in (0, 1):
            on = self.b_ena[i].value > 0 and not self.b_alm[i].value and self.p_sts.value > 0 and self.t < 93
            self.b_sts[i].value = 1.0 if on else 0.0
            q += self.KW * self.fire[i].value / 100 if on else 0.0
        load = p.ahu.heat_kw + sum(v.heat_kw for v in p.vavs) + p.fcu.heat_kw + max(0.0, (self.t - 22) * 0.12)
        self.t += (q - load) * dt / 2400.0
        flow = 3.2 * self.p_spd.value / 100 if self.p_sts.value else 0.0
        self.hws.value = round(self.t + p.noise(5) * 0.15, 2)
        self.hwr.value = round(approach(self.hwr.value, self.t - load / (4.19 * flow) if flow > 0.2 else self.t - 1, dt, 60), 2)
        opening = (p.ahu.hwv.value + sum(v.vlv.value for v in p.vavs) + p.fcu.vlv.value) / (100 * (len(p.vavs) + 2))
        self.dp.value = round(max(0.0, 170 * (flow / 3.2) ** 2 / (1 + 1.5 * opening) + (p.noise(6) * 0.4 if flow else 0)), 2)
        self.kw = 2.2 * (self.p_spd.value / 100) ** 2.7 if self.p_sts.value else 0.0
        self.gas.value = round(self.gas.value + q / 0.88 / 10.35 * dt / 3600, 4)


class ChilledWater(Controller):
    net = 2002
    vendor_id, vendor, model, firmware = 5, "Johnson Controls, Inc.", "FX-PCG2611-0", "10.4"

    def build(self) -> None:
        def a(n, *args, **k):
            return self.add(n, *args, prefix="", **k)
        self.chws = a("CHW_CHWS_T", "AI", 16.0, "degreesCelsius", "Chilled water supply temperature", his=900)
        self.chwr = a("CHW_CHWR_T", "AI", 16.5, "degreesCelsius", "Chilled water return temperature", his=900)
        self.sts = a("CH1_Sts", "BI", 0, desc="Chiller status", his=0)
        self.p_sts = a("CHWP1_Sts", "BI", 0, desc="Chilled water pump status", his=0)
        self.sp = a("CHW_CHWS_SP", "AV", 7.0, "degreesCelsius", "Chilled water supply temperature setpoint", w=True, export={8})
        self.ena = a("CHW_Plant_Ena", "BV", 0, desc="Chilled water plant enable from the station", w=True, his=0)
        self.c_ena = a("CH1_Ena", "BO", 0, desc="Chiller enable")
        self.p_cmd = a("CHWP1_Cmd", "BO", 0, desc="Chilled water pump start/stop", export={8}, his=0)
        self.t, self.on_for, self.kw, self.cap = 16.0, 0.0, 0.0, PI(12, 240)

    def coil_factor(self) -> float:
        return clamp((18 - self.t) / 11, 0, 1.15) if self.p_sts.value else 0.0

    def control(self, dt: float) -> None:
        self.p_cmd.command(1 if self.ena.value > 0 else 0)
        self.c_ena.command(1 if self.ena.value > 0 and self.p_sts.value > 0 and self.on_for > 60 else 0)

    def physics(self, dt: float) -> None:
        p = self.plant
        self.on_for = self.on_for + dt if self.p_cmd.value > 0 else 0.0
        self.p_sts.value = 1.0 if self.on_for > 5 else 0.0
        on = self.c_ena.value > 0 and self.p_sts.value > 0
        self.sts.value = 1.0 if on else 0.0
        load = p.ahu.cool_kw
        q = 0.55 * self.cap.run(self.t - self.sp.value, dt) if on and self.t > self.sp.value - 1 else 0.0
        if not on:
            self.cap.reset(0)
        self.t += (load - q + (18 - self.t) * 0.12) * dt / 2100.0
        self.chws.value = round(self.t + p.noise(8) * 0.06, 2)
        self.chwr.value = round(self.t + (load / (4.19 * 2.0) if self.p_sts.value else 0.3), 2)
        self.kw = q / 3.6 + (1.5 if self.p_sts.value else 0)


class Fcu(Controller):
    """Lobby fan coil plus the washroom exhaust fan, on the terminal-unit trunk."""

    net = 2001
    vendor_id, vendor, model, firmware = 28, "KMC Controls, Inc.", "BAC-9301C", "R1.1.0.0"
    segmentation = "segmentedBoth"

    def build(self) -> None:
        a = self.add
        self.znt = a("ZNT", "AI", 20.5, "degreesCelsius", "Lobby temperature", limits=(12.0, 30.0), his=900)
        self.dat = a("DAT", "AI", 25.0, "degreesCelsius", "Discharge air temperature")
        self.f_sts = a("SF_Sts", "BI", 0, desc="Fan status", his=0)
        self.sp = a("ZNT_SP", "AV", 21.0, "degreesCelsius", "Lobby temperature setpoint", w=True, export={8}, his=900)
        self.occ = a("Occ_Cmd", "BV", 1, desc="Occupancy command from the station", his=0, w=True)
        self.f_cmd = a("SF_Cmd", "BO", 0, desc="Fan start/stop", export={8}, his=0)
        self.vlv = a("HW_Vlv", "AO", 0.0, "percent", "Hot water valve", export={8}, his=900)
        self.ef_sts = a("Sts", "BI", 0, desc="Washroom exhaust fan status", prefix="EF1", his=0)
        self.ef_cmd = a("Cmd", "BO", 0, desc="Washroom exhaust fan start/stop", prefix="EF1", export={8}, his=0)
        self.t, self.pi, self.heat_kw, self.on_for, self.ef_for, self.night = 20.5, PI(25, 600), 0.0, 0.0, 0.0, False

    def control(self, dt: float) -> None:
        h = self.pi.run(self.sp.value - self.znt.value, dt)
        self.night = self.znt.value < self.sp.value - (0.2 if self.night else 1.0)   # cycles on demand when unoccupied
        self.f_cmd.command(1 if self.occ.value > 0 or self.night else 0)
        self.vlv.command(round(h, 1) if self.f_sts.value else 0.0)
        self.ef_cmd.command(1 if self.occ.value > 0 else 0)

    def physics(self, dt: float) -> None:
        p = self.plant
        self.on_for = self.on_for + dt if self.f_cmd.value > 0 else 0.0
        self.ef_for = self.ef_for + dt if self.ef_cmd.value > 0 and "EF1:fan_fail" not in p.faults else 0.0
        self.f_sts.value = 1.0 if self.on_for > 4 else 0.0
        self.ef_sts.value = 1.0 if self.ef_for > 3 else 0.0
        self.heat_kw = 9.0 * self.vlv.value / 100 * p.plant_hw.coil_factor() if self.f_sts.value else 0.0
        self.dat.value = round(approach(self.dat.value, self.t + self.heat_kw / (AIR * 260), dt, 40), 2)
        self.t += (self.heat_kw + p.gains(7) * 0.5 - 0.13 * (self.t - p.oat)) * dt / 7000.0
        self.znt.value = round(self.t + p.noise(9) * 0.05, 2)


class Rtu(Controller):
    """Gym rooftop unit: a BACnet/IP controller, not on a trunk."""

    net = 0
    vendor_id, vendor, model, firmware = 28, "KMC Controls, Inc.", "BAC-9311CE", "R1.1.0.0"
    max_apdu, segmentation = 1476, "segmentedBoth"

    def build(self) -> None:
        self.instance = 3001
        a = self.add
        c = "degreesCelsius"
        self.znt = a("ZNT", "AI", 20.0, c, "Gym temperature", limits=(12.0, 30.0), his=900)
        self.sat = a("SAT", "AI", 20.0, c, "Supply air temperature", his=900)
        self.f_sts = a("SF_Sts", "BI", 0, desc="Supply fan status", his=0)
        self.c_sts = a("Comp1_Sts", "BI", 0, desc="Compressor 1 status", his=0)
        self.sp = a("ZNT_SP", "AV", 20.0, c, "Gym temperature setpoint", w=True, export={8}, his=900)
        self.occ = a("Occ_Cmd", "BV", 1, desc="Occupancy command from the station", his=0, w=True, export={8})
        self.f_cmd = a("SF_Cmd", "BO", 0, desc="Supply fan start/stop", export={8}, his=0)
        self.c_cmd = a("Comp1_Cmd", "BO", 0, desc="Compressor 1 start/stop", his=0)
        self.htg = a("Htg_Cmd", "BO", 0, desc="Gas heat stage 1", export={8}, his=0)
        self.t, self.on_for, self.kw, self.cyc, self.last = 20.0, 0.0, 0.0, 0.0, 0.0

    def control(self, dt: float) -> None:
        occ = self.occ.value > 0
        sp = self.sp.value if occ else self.sp.value - 4
        heat = self.znt.value < sp - 0.5 or (self.htg.pa[15] == 1 and self.znt.value < sp + 0.3)
        cool = occ and (self.znt.value > sp + 2.5 or (self.c_cmd.pa[15] == 1 and self.znt.value > sp + 1.5))
        if "RTU2:short_cycle" in self.plant.faults:
            self.cyc += dt
            cool, heat = (self.cyc % 240) < 90, False
        self.f_cmd.command(1 if occ or heat or cool else 0)
        self.htg.command(1 if heat and self.f_sts.value else 0)
        self.c_cmd.command(1 if cool and self.f_sts.value else 0)

    def physics(self, dt: float) -> None:
        p = self.plant
        self.on_for = self.on_for + dt if self.f_cmd.value > 0 else 0.0
        self.f_sts.value = 1.0 if self.on_for > 6 else 0.0
        on = self.f_sts.value > 0
        self.c_sts.value = 1.0 if on and self.c_cmd.value > 0 else 0.0
        heat = 30.0 if on and self.htg.value > 0 else 0.0
        cool = 14.0 if self.c_sts.value else 0.0
        self.sat.value = round(approach(self.sat.value, self.t + (heat - cool) / (AIR * 1100), dt, 45), 2)
        self.t += (heat - cool + p.gains(11) * 2.5 - 0.42 * (self.t - p.oat)) * dt / 18000.0
        self.znt.value = round(self.t + p.noise(12) * 0.05, 2)
        self.kw = (3.0 if on else 0) + (4.5 if self.c_sts.value else 0)


class Meter(Controller):
    """Power meter. The station exports its points under their full slot path, energy and frequency with no units,
    which is what the bench JACE did with a real meter."""

    net = 2002
    vendor, model, firmware = "Simulated Metering", "SIM-PM3", "2.1"
    SLOT = "Drivers.BacnetNetwork.PM1.points."

    def build(self) -> None:
        def a(n, *args, **k):
            return self.add(self.SLOT + n, *args, prefix="", **k)
        self.kwp = a("Active Power", "AI", 40.0, "kilowatts", his=900)
        self.kwh = a("Active Energy", "AI", 48210.5, "noUnits", his=3600)
        self.amps = a("Current L1", "AI", 120.0, "amperes")
        self.volts = a("Voltage L1-N", "AI", 347.0, "volts")
        self.hz = a("Frequency", "AI", 60.0, "noUnits")

    def physics(self, dt: float) -> None:
        p = self.plant
        kw = 9 + (16 if p.occupied_people() else 0) + p.ahu.kw + p.plant_hw.kw + p.plant_chw.kw + p.rtu.kw + p.noise(20) * 0.6
        self.kwp.value = round(kw, 2)
        self.kwh.value = round(self.kwh.value + kw * dt / 3600, 4)
        self.volts.value = round(347 + p.noise(21) * 0.8, 1)
        self.amps.value = round(kw * 1000 / (3 * 347 * 0.93), 1)
        self.hz.value = round(60 + p.noise(22) * 0.01, 3)


# id -> what a technician would see. "offline:<controller>" is handled separately.
FAULTS = {
    "AHU1:fan_fail": "AHU-1 supply fan fails to prove (broken belt)",
    "AHU1:hw_valve_leak": "AHU-1 heating valve leaking by at 35% (command still reads 0)",
    "AHU1:sat_frozen": "AHU-1 supply air sensor stuck at its last value",
    "AHU1:filter": "AHU-1 filter loaded (DP alarm)",
    "AHU1:freeze_trip": "AHU-1 freezestat tripped (clears when the fault is removed)",
    "AHU1:oat_bad": "Outside air sensor reads 25 °C high (setpoint resets and plant enable go wrong)",
    "VAV1_03:damper_stuck": "VAV1_03 damper stuck at its present position",
    "VAV1_05:sensor_open": "VAV1_05 zone sensor open circuit (point in fault)",
    "BLR1:lockout": "Boiler 1 locked out (lag boiler should take over)",
    "BLR2:lockout": "Boiler 2 locked out",
    "HWP1:pump_fail": "Hot water pump fails to prove (coils lose heat, boilers stay off)",
    "EF1:fan_fail": "Washroom exhaust fan fails to prove",
    "RTU2:short_cycle": "RTU-2 compressor short-cycling",
    "JACE:cpu_high": "Station CPU at 95% and heap nearly full",
}


class Plant:
    """Weather, every controller, and the clock they share."""

    def __init__(self, tz: tzinfo, oat_offset: float = 0.0):
        self.tz, self.oat_offset = tz, oat_offset
        self.now, self.oat, self.faults = 0.0, -10.0, set()
        self.local = datetime.fromtimestamp(0, tz)
        self._phase = 0.0
        self.vavs = [Vav(self, f"VAV1_{i:02d}", i) for i in range(1, 7)]
        self.fcu = Fcu(self, "FCU1", 7)
        self.ahu = Ahu(self, "AHU1", 1)
        self.plant_hw = HotWater(self, "HWPLANT", 4)
        self.plant_chw = ChilledWater(self, "CHWPLANT", 5)
        self.meter = Meter(self, "PM1", 10)
        self.rtu = Rtu(self, "RTU2", 0)
        self.controllers: list[Controller] = [*self.vavs, self.fcu, self.ahu, self.plant_hw, self.plant_chw, self.meter, self.rtu]
        for v in self.vavs:
            v.heat_kw = 0.0

    def noise(self, seed: int) -> float:
        """Smooth repeatable wobble in about -1..1."""
        x = self.now
        return 0.6 * math.sin(x / (37 + seed * 1.7) + seed) + 0.4 * math.sin(x / (11 + seed * 0.9) + seed * 3)

    def occupied_people(self) -> bool:
        return self.local.weekday() < 5 and 8 <= self.local.hour < 17

    def gains(self, seed: int) -> float:
        h = self.local.hour + self.local.minute / 60
        sun = max(0.0, math.sin((h - 7) / 11 * math.pi)) if 7 < h < 18 else 0.0
        return (1.1 + 0.25 * math.sin(seed) if self.occupied_people() else 0.2) + 0.5 * sun * (1 if seed % 2 else 0.4)

    @property
    def oat_sensor(self) -> float:
        return self.oat + (25.0 if "AHU1:oat_bad" in self.faults else 0.0)

    def weather(self) -> float:
        """A Winnipeg-like year: about -15 °C mid-January, +21 °C mid-July, with day/night swing and passing fronts."""
        d = self.local.timetuple().tm_yday + self.local.hour / 24
        h = self.local.hour + self.local.minute / 60
        days = self.now / 86400
        return (3.0 - 18.0 * math.cos((d - 17) / 365 * 2 * math.pi) + 4.0 * math.cos((h - 15) / 24 * 2 * math.pi)
                + 3.5 * math.sin(days * 1.17) + 2.0 * math.sin(days * 2.9 + 1) + self.oat_offset)

    def step(self, now: float, dt: float) -> None:
        """Advance the building by dt seconds, ending at wall-clock time now."""
        self.now, self.local = now, datetime.fromtimestamp(now, self.tz)
        self.oat = self.weather()
        for c in self.controllers:
            c.control(dt)
        for c in self.controllers:
            c.physics(dt)
