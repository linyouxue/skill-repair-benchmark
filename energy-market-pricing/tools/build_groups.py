"""Generate four private GTs. Stop on a tie or any failed price audit."""

from concurrent.futures import ProcessPoolExecutor, as_completed
from tempfile import TemporaryDirectory
from pathlib import Path
import json
import numpy as np
import argparse
from flex import make, Pool, fixed_lp, describe, certificate
from offers import URL, COMMON_NET_MW
from snapshots import SPLITS, TARGETS, read_snapshots
from crosscheck import verify_price

CASES = ("base_case", "counterfactual")


def save(file, value):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(
        json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf8", newline="\n"
    )


def generate(i):
    group = f"group_{i:02d}"
    x = make(i)
    snapshot, scale = SPLITS[i]
    spec = dict(
        snapshot=snapshot,
        load_multiplier=scale,
        net_load_mw=round(sum(b[2] for b in x["bus"]), 6),
        native_net_load_mw=round(sum(b[2] for b in read_snapshots()[snapshot]["bus"]), 6),
        target_line=list(TARGETS[snapshot]),
        rating_multiplier=1.2,
        buses=len(x["bus"]),
        items=2 * len(x["bus"]),
        **x["security"],
    )
    ref, proof = {}, {}
    line = spec["target_line"]
    for case, ratio in zip(CASES, (1.0, 1.2)):
        problem = Pool(x)
        m = problem.h.m
        idx = m.line_index(line)
        bus = int(np.flatnonzero(m.bus_ids == line[0]).item())
        rates = m.rates.copy()
        rates[idx] *= ratio
        chosen, dispatch = problem.solve(rates)
        schedule, mode, lots, payment = describe(x, chosen)
        if ratio == 1:
            assert mode != "off"
            original = chosen
        else:
            assert mode == "off" and original != chosen
        station_bus = x["startup_pool"]["station"]["bus"]
        print(group, case, "dispatch", round(dispatch.fun, 4), schedule, flush=True)
        # Exclude this *entire* profile vector and bound every alternative.
        other, alt = problem.solve(rates, exclude=chosen)
        assert chosen != other and alt.mip_dual_bound - dispatch.fun > 0.05
        fixed, fee, *_ = fixed_lp(x, chosen, "physical")
        conventional = fixed.solve(rates)
        delta = abs(conventional.fun + fee - dispatch.fun)
        assert delta < 0.005, (case, "dispatch mismatch", delta)
        lp = fixed_lp(x, chosen)
        j, constant = lp[:2]
        r = j.solve(rates)
        cert = certificate(lp, r, rates)
        assert cert["simultaneous_charge_discharge_mw"] < 1e-6
        if ratio == 1:
            assert abs(abs(r.flows[1, 0, idx]) - rates[idx]) < 1e-4
        overall, prices, solver = verify_price(x, line, ratio, schedule)
        err = float(np.max(abs(prices - r.prices)))
        cost_err = abs(overall - r.fun - constant)
        assert err < 1e-4 and cost_err < 0.001, (group, case, err, cost_err)
        # Avoid cancellation when differencing two multi-million dollar
        # objectives. Shrink only if a perturbation crosses a price breakpoint.
        for step in (0.05, 0.02, 0.01, 0.005, 0.001):
            slopes = []
            end_prices = []
            for shift in (-step, step):
                loads = j.loads.copy()
                loads[1, bus] += shift
                new = j.solve(rates, loads)
                slopes.append(float((new.fun - r.fun) / (shift * j.d[1])))
                end_prices.append(float(new.lmp[bus]))
            if max(abs(np.array(end_prices) - r.lmp[bus])) < 1e-5:
                break
        else:
            raise ValueError("No locally linear neighborhood")
        assert max(abs(np.array(slopes) - r.lmp[bus])) < 0.01, (group, case, slopes, r.lmp[bus])
        gt = {str(b): round(float(p), 8) for b, p in zip(m.bus_ids, r.lmp, strict=True)}
        assert len(gt) == 2869 and gt.keys() == {str(int(b[0])) for b in x["bus"]}
        ref[case] = gt
        hits = {
            "conventional_pricing": sum(
                abs(v - p) <= 0.01 for v, p in zip(gt.values(), conventional.lmp)
            )
        }
        for error in ("no_fuel", "average"):
            wrong = fixed_lp(x, chosen, error)[0].solve(rates)
            hits[error] = int(np.sum(abs(wrong.lmp - np.array(list(gt.values()))) <= 0.01))
        if ratio > 1:
            stale = fixed_lp(x, original)[0].solve(rates)
            hits["reused_base_plan"] = int(
                np.sum(abs(stale.lmp - np.array(list(gt.values()))) <= 0.01)
            )
        hits = {k: int(v) for k, v in hits.items()}
        proof[case] = dict(
            cert,
            dispatch_usd=dispatch.fun,
            pricing_usd=r.fun + constant,
            dispatch_mip_gap=dispatch.mip_gap,
            dispatch_fixed_schedule_error_usd=delta,
            runner_up_lower_bound_usd=alt.mip_dual_bound,
            minimum_schedule_gap_usd=alt.mip_dual_bound - dispatch.fun,
            selected_profiles=schedule,
            station_mode=mode,
            station_bus=station_bus,
            fuel_lots=lots,
            pool_payment_usd=payment,
            physical_station_mw=float(conventional.x.reshape(3, -1)[1, 510:513].sum()),
            pricing_station_mw=float(r.x.reshape(3, -1)[1, 510:513].sum()),
            physical_flow_mw=float(conventional.flows[1, 0, idx]),
            priced_flow_mw=float(r.flows[1, 0, idx]),
            target_limit_mw=float(rates[idx]),
            max_price_error_usd_mwh=err,
            explicit_solver=solver,
            second_formulation_cost_difference_usd=cost_err,
            marginal_check=dict(
                bus=line[0],
                delta_mw=step,
                slopes_usd_mwh=slopes,
                endpoint_prices_usd_mwh=end_prices,
            ),
            control_hits=hits,
        )
        print(
            group,
            case,
            "verified",
            round(alt.mip_dual_bound - dispatch.fun, 4),
            err,
            hits,
            flush=True,
        )
    spec["control_hits"] = {
        key: sum(p["control_hits"][key] for p in proof.values())
        for key in proof["base_case"]["control_hits"]
    }
    spec["reuse_plan_counterfactual_hits"] = hits["reused_base_plan"]
    spec["changed_units"] = [
        k
        for k, v in proof["base_case"]["selected_profiles"].items()
        if k.startswith("g") and v != proof["counterfactual"]["selected_profiles"][k]
    ]
    spec["station_bus"] = station_bus
    spec["station_mode_before"] = proof["base_case"]["station_mode"]
    spec["station_mode_after"] = proof["counterfactual"]["station_mode"]
    spec["fuel_lots"] = [proof[k]["fuel_lots"] for k in CASES]
    spec["target_ratings_mw"] = [float(m.rates[idx]), round(float(m.rates[idx]) * 1.2, 6)]
    assert spec["control_hits"]["conventional_pricing"] < 5738
    assert hits["reused_base_plan"] < 2869
    spec["dispatch_saving_usd"] = proof[CASES[0]]["dispatch_usd"] - proof[CASES[1]]["dispatch_usd"]
    spec["changed_bus_prices_above_0.01"] = sum(
        abs(v - ref[CASES[1]][k]) > 0.01 for k, v in ref[CASES[0]].items()
    )
    assert spec["dispatch_saving_usd"] > 0.01 and spec["changed_bus_prices_above_0.01"] > 0
    return group, spec, x, ref, proof


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, required=True, help="New directory for the four groups and manifest"
    )
    parser.add_argument("--workers", type=int, default=2, choices=range(1, 5))
    args = parser.parse_args()
    dst = args.output.resolve()
    if dst.exists():
        raise FileExistsError(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    manifest = dict(
        source_task="energy-market-pricing",
        training_group="group_00",
        test_groups=["group_01", "group_02", "group_03"],
        common_net_load_mw=COMMON_NET_MW,
        absolute_tolerance_usd_per_mwh=0.01,
        groups={},
        scored_period=2,
        price_unit="USD/MWh",
        hours=[1, 0.5, 1],
        load_factors=[0.88, 1, 0.92],
        unit_source=URL,
        optional_units=12,
        fast_start_units=7,
        max_starts_per_period=3,
        market="joint commitment with mode selection and pooled startup fuel",
        extra_stations=1,
        mutually_exclusive_modes=3,
        fuel_price_rule="avoidable fuel cost per online fast start",
    )
    with TemporaryDirectory(dir=dst.parent) as tmp, ProcessPoolExecutor(args.workers) as pool:
        results = [pool.submit(generate, i) for i in range(4)]
        folder = Path(tmp) / "evaluation"
        for future in as_completed(results):
            group, spec, x, ref, proof = future.result()
            save(folder / group / "inputs/network.json", x)
            save(folder / group / "verifier/reference.json", ref)
            save(folder / group / "verifier/uniqueness.json", proof)
            manifest["groups"][group] = spec
        manifest["groups"] = dict(sorted(manifest["groups"].items()))
        save(folder / "manifest.json", manifest)
        folder.rename(dst)
    print("Verified all four groups.")


if __name__ == "__main__":
    main()
