run cases by: 

```PowerShell
python3 01_run_uniform.py --solver=VF-H2 --blade=flex
```

solver-options:

* H2/OF/wiFI = HAWC2/OpenFAST/wiFI-flex standalone (i.e., BEM-based standalone tool)
* VF-H2/VF-OF/VF-wiFI = VirtualFluids-based aeroelastic runs
* VF-H2/wLB-H2/Kyn-H2 = HAWC2-based aeroelastic runs

blade flexibility

* stiff = blade is rigid (no movement)
* flex = blade is flexible and will deform under inflow

## Pipeline

`calkit.yaml` says which inputs and scripts make each result, so
[Calkit](https://docs.calkit.org) can tell you what a change makes out of date.

On the machine with the solvers, from this folder:

```sh
export DYNAMIKS_WORKSPACE="$(cd .. && pwd)"  # The folder with dynamiks and reference_repos
calkit run solver-versions                   # Records the commit of each solver
python scripts/list_matching_runs.py         # Compares existing runs with the current inputs
```

The last one says which runs match, and what it couldn't check, e.g., most solvers' versions, which weren't saved.
It ends with a `calkit update stage ... --mark-repro` command for the ones that match.
Running that records that you vouch for them, so they aren't run again.
For one that differs only in ways that don't change its results, add its name to the command and say why.

`run-precursor` and `fit-precursor` need marking too, and come first, since the sheared runs depend on them:

```sh
calkit update stage run-precursor fit-precursor --mark-repro "<why these are still right>"
```

Then do the same for the `plot-` stages.
A notebook can be marked if it was saved after running all of its cells in order.

After that:

* `calkit status` shows what's out of date and why, without running anything
* `calkit run <stage>` brings one stage up to date, **along with anything it needs, including simulations**, so check `calkit status` first
* `calkit describe project` summarizes the questions, results, and what's out of date

`calkit run` on its own runs everything that's out of date.
