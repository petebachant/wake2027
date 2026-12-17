"""List the existing runs whose saved inputs, code, and settings match the
current ones, so their stages can be marked up to date without rerunning.

Each run saves copies of these beside its output. Comments and formatting are
ignored. What wasn't saved, e.g., most solvers' versions, is listed for you to
judge.
"""

import ast
import json
import subprocess
from pathlib import Path

import yaml

STAGES = {
    "run-uniform": ("01_inputs_uniform.yaml", "01_run_uniform.py"),
    "run-sheared-laminar": (
        "inputs_sheared_laminar.yaml",
        "02_run_sheared_laminar.py",
    ),
    "run-sheared-turbulent": (
        "04_inputs_sheared_turbulent.yaml",
        "04_run_sheared_turbulent.py",
    ),
}
# What a wiFI run uses from helpers.py, which it saves a copy of
WIFI_HELPERS = [
    "CouplingDiagnostics",
    "ElasticRootMoments",
    "SmearingVelocities",
    "setup_wifi_flex",
]
WIFI_REPO = Path("../reference_repos/wifi-flex")


def flatten(node, prefix=""):
    if not isinstance(node, dict):
        return {prefix: node}
    out = {}
    for key, value in node.items():
        out |= flatten(value, f"{prefix}.{key}" if prefix else str(key))
    return out


def read_inputs(path, keys):
    inputs = flatten(yaml.safe_load(path.read_text()))
    # Added by the run scripts from their arguments
    inputs.pop("turbine.blade_flexibility", None)
    return {
        name: value
        for name, value in inputs.items()
        if not keys or any(f"{name}.".startswith(f"{k}.") for k in keys)
    }


def read_code(path, names=None):
    return [
        ast.dump(node)
        for node in ast.parse(path.read_text()).body
        if names is None or getattr(node, "name", None) in names
    ]


def read_data(path):
    return yaml.safe_load(path.read_text())


def get_run_path(folder):
    """The run a folder's results come from, even if it has been moved."""
    latest = folder / "latest.json"
    if latest.is_file():
        run_path = Path(json.loads(latest.read_text())["run_path"])
        for candidate in [run_path, folder / run_path.name]:
            if (candidate / "inputs.yaml").is_file():
                return candidate
    return folder


def is_complete(run_path):
    """Whether a run got to the end, which each script records its own way."""
    record = run_path / "run.json"
    if record.is_file():
        return json.loads(record.read_text()).get("status") == "completed"
    return (run_path / "performance.json").is_file()


def compare(run_path, inputs_path, script_path, keys):
    """What differs from the current files, and what can't be compared."""
    if not (run_path / "inputs.yaml").is_file():
        return ["no saved inputs"], []
    if not is_complete(run_path):
        return ["no record that it finished"], []
    differences = []
    unchecked = []
    saved = read_inputs(run_path / "inputs.yaml", keys)
    current = read_inputs(inputs_path, keys)
    for key in sorted(saved.keys() | current.keys()):
        if saved.get(key) != current.get(key):
            differences.append(
                f"{key}: {saved.get(key)} then, {current.get(key)} now"
            )
    paths = read_data(inputs_path)["paths"]
    manifest = Path(paths.get("precursor_manifest", "none"))
    fit = Path("none")
    if manifest.is_file():
        run_id = read_data(manifest).get("run_id")
        fit = Path(paths.get("post_data", "post/data"))
        fit /= f"precursor_{run_id}.json"
    is_wifi = (run_path / "turbine/wifi_source.json").is_file()
    # Each saved copy, the current file, how to read them, and whether the
    # run should have one
    for copy, path, read, expected in [
        (script_path.name, script_path, read_code, True),
        ("settings.py", Path("settings.py"), read_code, True),
        (
            "turbine/helpers.py",
            Path("helpers.py"),
            lambda p: read_code(p, WIFI_HELPERS),
            True,
        ),
        (
            "reference.yaml",
            Path(paths.get("reference", "none")),
            read_data,
            "reference" in paths,
        ),
        (
            "precursor.yaml",
            manifest,
            read_data,
            "precursor_manifest" in paths,
        ),
        (
            "precursor_fit.json",
            fit,
            lambda p: read_data(p)["power_law"],
            "post_data" in paths,
        ),
    ]:
        if not expected:
            continue
        if not (run_path / copy).is_file():
            unchecked.append(f"{Path(copy).name} (not saved)")
        elif not path.is_file():
            unchecked.append(f"{Path(copy).name} (no current one)")
        elif read(run_path / copy) != read(path):
            differences.append(f"{Path(copy).name} changed")
    if is_wifi and WIFI_REPO.is_dir():
        then = read_data(run_path / "turbine/wifi_source.json")["commit"]
        now, patch = [
            subprocess.check_output(
                ["git", "-C", str(WIFI_REPO), *args], text=True
            )
            for args in (["rev-parse", "HEAD"], ["diff"])
        ]
        saved_patch = run_path / "turbine/wifi_local.patch"
        if then != now.strip():
            differences.append(f"wifi-flex: {then[:7]} then, {now[:7]} now")
        elif not saved_patch.is_file() or saved_patch.read_text() != patch:
            differences.append("wifi-flex has different uncommitted edits")
        unchecked.append("versions of the other solvers")
    else:
        unchecked.append("solver versions")
    return differences, unchecked


def main():
    stages = read_data(Path("calkit.yaml"))["pipeline"]["stages"]
    matching = []
    for name, (inputs_path, script_path) in STAGES.items():
        stage = stages[name]
        keys = next(
            i.get("key")
            for i in stage["inputs"]
            if isinstance(i, dict) and i.get("path") == inputs_path
        )
        arg_names = stage["iterate_over"][0]["arg_name"]
        for values in stage["iterate_over"][0]["values"]:
            case = dict(zip(arg_names, values))
            folder = Path(stage["outputs"][0]["path"].format(**case))
            item = f"{name}@{'-'.join(values)}"
            if not folder.is_dir():
                print(f"{item}: not run")
                continue
            differences, unchecked = compare(
                get_run_path(folder), Path(inputs_path), Path(script_path), keys
            )
            print(f"{item}: {'differs' if differences else 'matches'}")
            for difference in differences:
                print(f"    {difference}")
            if unchecked:
                print(f"    Couldn't check: {', '.join(unchecked)}")
            if not differences:
                matching.append(item)
    print("\nTo mark runs up to date, if you're satisfied they are:\n")
    print("calkit update stage \\")
    for item in matching or ["<stage>@<item>"]:
        print(f"  {item} \\")
    print('  --mark-repro "<why these are still right>"')


if __name__ == "__main__":
    main()
