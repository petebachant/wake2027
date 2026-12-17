"""Compare HTC files handed to collaborators with the study's input YAMLs.

Parses the HTC text directly, so it needs neither HAWC2 nor a GPU.
"""

import json
import re
from pathlib import Path

import yaml

CASES = {
    "emily/01_uniform_inflow/case1_stiff.htc": "01_inputs_uniform.yaml",
    "emily/01_uniform_inflow/case1_flexible.htc": "01_inputs_uniform.yaml",
    "christian/01_uniform_inflow/case1_flexible.htc": "01_inputs_uniform.yaml",
    "emily/02_sheared_laminar_inflow/case2_flexible.htc": (
        "inputs_sheared_laminar.yaml"
    ),
    "emily/03_sheared_turbulent_inflow/case3_flexible.htc": (
        "04_inputs_sheared_turbulent.yaml"
    ),
}
EULER = r"mbdy2_eulerang\s+(\S+)\s+(\S+)\s+([^\s;]+)"


def read_htc(path):
    text = Path(path).read_text(errors="replace")
    blocks = re.findall(r"begin relative;(.*?)end relative;", text, flags=re.S)

    def last_angle(child):
        for block in blocks:
            if re.search(rf"mbdy2\s+{child}\b", block):
                return float(re.findall(EULER, block)[-1][0])
        raise ValueError(f"{path}: no orientation for {child}")

    def number(pattern):
        return float(re.search(pattern + r"\s+([^\s;]+)", text, flags=re.S).group(1))

    gravity = {float(g) for g in re.findall(r"gravity\s+([^\s;]+)", text)}
    if len(gravity) != 1:
        raise ValueError(f"{path}: bodies disagree on gravity: {gravity}")
    return {
        "tilt_in_deg": last_angle("connector"),
        "cone_in_deg": last_angle("hub1"),
        "gravity_in_m_s2": gravity.pop(),
        "time_stop_in_s": number("time_stop"),
        "turbine_step_in_s": number("deltat"),
        # Of the sensors saved over time
        "output_stop_in_s": number(r"begin output;.*?\n\s*time\s+\S+"),
    }


rows = []
for htc, inputs in CASES.items():
    settings = yaml.safe_load(Path(inputs).read_text())
    want = {
        k: settings["turbine"][k]
        for k in ("tilt_in_deg", "cone_in_deg", "gravity_in_m_s2")
    }
    want["time_stop_in_s"] = settings["simulation"]["time_stop_in_s"]
    coupling = settings["coupling"]
    want["turbine_step_in_s"] = (
        coupling["dt_coupling_in_s"] / coupling["n_turbine_steps_per_coupling"]
    )
    got = read_htc(htc)
    # The whole run should be saved, however long it is
    want["output_stop_in_s"] = got["time_stop_in_s"]
    for name, value in want.items():
        rows.append(
            dict(
                htc=htc,
                inputs=inputs,
                parameter=name,
                in_htc=got[name],
                expected=value,
                match=abs(got[name] - value) < 1e-9,
            )
        )
bad = [r for r in rows if not r["match"]]
Path("results").mkdir(exist_ok=True)
Path("results/handoff-check.json").write_text(
    json.dumps(
        dict(n_checked=len(rows), n_mismatched=len(bad), mismatches=bad),
        indent=2,
    )
    + "\n"
)
for r in bad:
    print(
        f"{r['htc']}: {r['parameter']} = {r['in_htc']} but should be "
        f"{r['expected']} going by {r['inputs']}"
    )
print(f"{len(bad)} of {len(rows)} parameters mismatched")
