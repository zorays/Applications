"""Quote scenarios. Powers are interval averages in kW; cash flows are year-end PKR."""
from math import isfinite
from decimal import Decimal


def fraction(value, name, positive=False):
    if not isfinite(value) or not 0 <= value <= 1 or (positive and value == 0):
        raise ValueError(f"Invalid {name}")
    return value


def outage_hours(intervals, *, capacity_kwh, start_soc, reserve_soc, pr,
                 charge_eff, discharge_eff, charge_kw, discharge_kw, backup_ac_kw):
    """Return hours continuously served and whether the input horizon was exhausted.

    Each interval is (hours, ideal PV kW, essential AC load kW). PR converts
    ideal array power to available AC bus power. Use PR=1 for net AC profiles.
    Charge/discharge caps are measured at the AC bus. Assumes an island-capable
    system and a single common backup output limit. No grid or generator.
    """
    for value in (capacity_kwh, charge_kw, discharge_kw, backup_ac_kw):
        if not isfinite(value) or value < 0:
            raise ValueError("Invalid equipment rating")
    fraction(pr, "PR")
    fraction(start_soc, "initial SOC")
    fraction(reserve_soc, "reserve SOC")
    fraction(charge_eff, "charge efficiency", True)
    fraction(discharge_eff, "discharge efficiency", True)
    if reserve_soc > start_soc:
        raise ValueError("Reserve exceeds starting SOC")
    available = capacity_kwh * (start_soc - reserve_soc)
    usable = capacity_kwh * (1 - reserve_soc)
    hours = 0.0
    for duration, pv, load in intervals:
        if not all(isfinite(x) and x >= 0 for x in (duration, pv, load)) or duration == 0:
            raise ValueError("Invalid interval")
        deficit = load - pr * pv
        if load > backup_ac_kw or deficit > discharge_kw:
            return hours, False
        if deficit > 0:
            required = deficit * duration / discharge_eff
            if required > available + 1e-10:
                return hours + available * discharge_eff / deficit, False
            available = max(0, available - required)
        else:
            available = min(usable, available + min(-deficit, charge_kw) * duration * charge_eff)
        hours += duration
    return hours, True


def price_line(cost, gross_margin, discount, tax):
    """Decimal inputs. Return before-discount, discounted, and tax-inclusive amounts."""
    cost, margin, discount, tax = map(lambda x: Decimal(str(x)), (cost, gross_margin, discount, tax))
    if not all(x.is_finite() for x in (cost, margin, discount, tax)) or not (
            cost >= 0 and 0 <= margin < 1 and 0 <= discount <= 1 and tax >= 0):
        raise ValueError("Invalid pricing inputs")
    list_price = cost / (1 - margin)
    selling_price = list_price * (1 - discount)
    return list_price, selling_price, selling_price * (1 + tax)


def npv(initial_cost, annual_net_flows, benchmark, spread=0):
    """Nominal PKR flows. Benchmark and approved risk spread are annual fractions."""
    rate = benchmark + spread
    flows = list(annual_net_flows)
    if not all(isfinite(x) for x in (initial_cost, benchmark, spread, rate, *flows)) or rate <= -1 or initial_cost < 0:
        raise ValueError("Invalid cash flows or discount rate")
    return -initial_cost + sum(flow / (1 + rate) **year for year, flow in enumerate(flows, 1))
