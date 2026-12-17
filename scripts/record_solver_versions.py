"""Write the commit of each solver repo, and a hash of any edits that aren't
committed, to JSON."""

import hashlib
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(os.environ["DYNAMIKS_WORKSPACE"]).expanduser()


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args])


versions = {}
skipped = []
for repo in [ROOT / "dynamiks", *sorted((ROOT / "reference_repos").iterdir())]:
    name = repo.relative_to(ROOT).as_posix()
    if not (repo / ".git").exists():
        if repo.is_dir():
            skipped.append(name)
        continue
    edits = hashlib.sha256(git(repo, "diff", "HEAD", "--submodule=diff"))
    # New files, other than ones Git ignores, e.g., builds
    untracked = git(
        repo, "ls-files", "--others", "--exclude-standard", "-z"
    ).split(b"\0")
    for path in sorted(filter(None, untracked)):
        file = repo / os.fsdecode(path)
        if file.is_file():
            edits.update(path + hashlib.sha256(file.read_bytes()).digest())
    versions[name] = {
        "commit": git(repo, "rev-parse", "HEAD").decode().strip(),
        "edits_sha256": edits.hexdigest(),
    }
out = Path("results/solver-versions.json")
out.parent.mkdir(exist_ok=True)
out.write_text(
    json.dumps({"repos": versions, "not_in_git": skipped}, indent=2) + "\n"
)
if skipped:
    print("Not Git repos, so changes to them aren't tracked:", *skipped)
