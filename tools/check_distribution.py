"""Verify the sdist, its wheel and installed user journeys without model or index access."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from email.parser import BytesParser
from hashlib import sha256
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from packaging.requirements import Requirement


ROOT = Path(__file__).resolve().parents[1]
EXTENSION = ".github/extensions/tinytroupe-studio"
BIN = "Scripts" if os.name == "nt" else "bin"
EXE = ".exe" if os.name == "nt" else ""


def run(*args, cwd, env):
    proc = subprocess.run(args, cwd=cwd, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode:
        raise SystemExit(f"{args[0]} returned {proc.returncode}:\n{proc.stdout}\n{proc.stderr}")
    return proc.stdout


def stage(source):
    """Exclude the checkout's stale build products, environments, notebooks and private data."""
    source.mkdir()
    for name in ("README.md", "LICENSE", "pyproject.toml", "MANIFEST.in"):
        shutil.copy2(ROOT / name, source / name)
    for name in ("tinytroupe", ".agents/skills", EXTENSION):
        shutil.copytree(ROOT / name, source / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"))


def verify_inventories(source, sdist, wheel):
    expected = {p.relative_to(source).as_posix() for p in (source / "tinytroupe").rglob("*") if p.is_file()}
    inventory = json.loads((source / "tinytroupe/studio/assets/version.json").read_bytes())["files"]
    skills = {Path(p).parts[2] for p in inventory if p.startswith(".agents/skills/")}
    portable = {p.relative_to(source).as_posix() for root in [*(f".agents/skills/{s}" for s in skills), EXTENSION]
                for p in (source / root).rglob("*") if p.is_file()}
    if portable != {p for p in inventory if p.startswith((".agents/skills/", EXTENSION + "/"))}:
        raise ValueError("The kit inventory does not include every file in its skills and extension.")
    with tarfile.open(sdist) as archive:
        members = {m.name.partition("/")[2]: m for m in archive if m.isfile()}
        source_files = expected | portable | {"README.md", "LICENSE", "pyproject.toml", "MANIFEST.in"}
        payload = {m for m in members if not m.startswith("tinytroupe.egg-info/") and m not in {"PKG-INFO", "setup.cfg"}}
        if payload != source_files:
            raise ValueError(f"Unexpected sdist inventory: {payload ^ source_files}")
        for name in sorted(source_files):
            if name not in members or archive.extractfile(members[name]).read() != (source / name).read_bytes():
                raise ValueError(f"Missing or changed sdist resource: {name}")
    with ZipFile(wheel) as archive:
        metadata_path, = [name for name in archive.namelist() if name.endswith(".dist-info/METADATA")]
        metadata = BytesParser().parsebytes(archive.read(metadata_path))
        tests = [r for s in metadata.get_all("Requires-Dist", []) if (r := Requirement(s)).name.startswith("pytest")]
        if not tests or any(not r.marker or r.marker.evaluate({"extra": ""}) for r in tests):
            raise ValueError("The test runner must be optional, not an ordinary installation dependency.")
        members = {name: name for name in archive.namelist() if ".dist-info/" not in name}
        for name in portable:
            path = "share/tinytroupe/" + name.split("/", 1)[1]
            member, = [m for m in members if m.endswith(".data/data/" + path)]
            members[name] = members.pop(member)
        if members.keys() != expected | portable:
            raise ValueError(f"Unexpected wheel inventory: {members.keys() ^ (expected | portable)}")
        for name, member in members.items():
            if archive.read(member) != (source / name).read_bytes():
                raise ValueError(f"Changed wheel resource: {name}")
    return len(expected), len(portable)


def environment(base, dest, env, *, inherit=False):
    run(base, "-m", "venv", "--without-pip", *(["--system-site-packages"] if inherit else []), dest,
        cwd=dest.parent, env=env)
    return dest / BIN / ("python" + EXE)


def replay(cli, dest, env, source):
    def command(*args, cwd=dest):
        return json.loads(run(cli, *args, cwd=cwd, env=env))

    command("project", "init", dest, cwd=dest.parent)
    marker = json.loads((dest / ".tinytroupe/kit.json").read_bytes())
    inventory = json.loads((source / "tinytroupe/studio/assets/version.json").read_bytes())
    assert set(marker["managed"]) == set(inventory["files"])
    for name, digest in marker["managed"].items():
        assert sha256((dest / name).read_bytes()).hexdigest() == digest, name
    active = command("replay")["recorded_run"]
    record = command("context")["run"]
    fixture = json.loads((source / "tinytroupe/studio/assets/recording.json").read_bytes())
    assert (record["id"], record["kind"], record["turns"]) == (active, "recorded", fixture["turns"])
    report = Path(command("export")["report"]).read_text(encoding="utf-8")
    assert fixture["findings"][0]["title"] in report and fixture["turns"][0]["speaker"] in report
    with ThreadPoolExecutor(1) as pool, subprocess.Popen(
            [cli, "serve"], cwd=dest, env=env, stdout=subprocess.PIPE, text=True) as server:
        try:
            address = pool.submit(server.stdout.readline).result(timeout=15).strip()
            match = re.fullmatch(r"http://127\.0\.0\.1:(\d+)/", address)
            assert match, f"Unexpected Studio address: {address!r}"
            with closing(HTTPConnection("127.0.0.1", int(match[1]), timeout=5)) as http:
                http.request("GET", "/")
                page = http.getresponse()
                assert page.status == 200 and fixture["findings"][0]["title"] in page.read().decode()
        finally:
            server.terminate()


APPLICATION = """
import sys
from pathlib import Path
def offline(event, args):
    if event == 'socket.connect':
        raise RuntimeError('No network is permitted in the application smoke test')
sys.addaudithook(offline)
import tinytroupe
from tinytroupe.agent import TinyPerson
from tinytroupe.environment import TinyWorld
assert Path(tinytroupe.__file__).is_relative_to(sys.prefix)
people = [TinyPerson('Morgan'), TinyPerson('Sam')]
team = TinyWorld('Morning handoff', people)
message = 'The incoming team needs the inspection notes.'
team.broadcast(message)
for person in people:
    delivered = [s['content'] for event in person.episodic_memory.retrieve_all('stimulus')
                 for s in event['content']['stimuli'] if s['type'] == 'CONVERSATION']
    assert delivered == [message], delivered
assert 'tinytroupe.studio' not in sys.modules and not Path('.tinytroupe').exists()
"""


def verify(work, library_python, dist):
    work.joinpath("home").mkdir()
    env = {k: os.environ[k] for k in ("PATH", "SystemRoot", "COMSPEC", "WINDIR", "LANG") if k in os.environ}
    env.update(HOME=str(work / "home"), USERPROFILE=str(work / "home"), PIP_NO_INDEX="1",
               PIP_CONFIG_FILE=os.devnull, PIP_DISABLE_PIP_VERSION_CHECK="1",
               PYTHONNOUSERSITE="1", HF_HUB_OFFLINE="1", MPLCONFIGDIR=str(work / "mpl"))
    source = work / "source"
    stage(source)
    run(sys.executable, "-Im", "build", "--no-isolation", "--outdir", dist, source, cwd=work, env=env)
    sdist, = dist.glob("*.tar.gz")
    wheel, = dist.glob("*.whl")
    counts = verify_inventories(source, sdist, wheel)
    pip = [sys.executable, "-Im", "pip", "--python"]
    viewer = environment(sys.executable, work / "viewer", env)
    run(*pip, viewer, "install", "--no-deps", wheel, cwd=work, env=env)
    replay(viewer.with_name("tinytroupe" + EXE), work / "viewer-study", env, source)

    user_env = {**env, "PYTHONUSERBASE": str(work / "userbase")}
    del user_env["PYTHONNOUSERSITE"]
    user = environment(sys.executable, work / "user-test", user_env, inherit=True)
    run(*pip, user, "install", "--user", "--ignore-installed", "--no-deps", wheel, cwd=work, env=user_env)
    prefix = run(user, "-c", "import site, tinytroupe.studio; from pathlib import Path; "
                 "assert Path(tinytroupe.studio.__file__).is_relative_to(site.getusersitepackages()); "
                 "import sysconfig; print(sysconfig.get_path('scripts', sysconfig.get_preferred_scheme('user')))",
                 cwd=work, env=user_env).strip()
    replay(Path(prefix) / ("tinytroupe" + EXE), work / "user-study", user_env, source)

    full = environment(library_python, work / "library", env, inherit=True)
    # A venv created from another venv inherits the system interpreter, not that
    # venv's dependencies. Expose its installed packages after the fresh wheel.
    sites = "import site; print('\\n'.join(site.getsitepackages()))"
    provisioned = run(library_python, "-Ic", sites, cwd=work, env=env)
    own_site = run(full, "-Ic", "import sysconfig; print(sysconfig.get_path('purelib'))", cwd=work, env=env).strip()
    (Path(own_site) / "provisioned-dependencies.pth").write_text(provisioned, encoding="utf-8")
    run(*pip, full, "install", wheel, cwd=work, env=env)
    if not (Path(own_site) / "tinytroupe").is_dir():
        # pip accepted an identical version in the provisioned environment.
        # Requirements were resolved normally; the program must exercise *this* wheel.
        run(*pip, full, "install", "--no-deps", "--force-reinstall", wheel, cwd=work, env=env)
    application = work / "application"
    application.mkdir()
    run(full, "-Ic", APPLICATION, cwd=application, env=env)
    cli = full.with_name("tinytroupe" + EXE)
    offline = work / "recorded-analysis"
    run(cli, "project", "init", offline, "--example", "focus-group", cwd=work, env=env)
    result = json.loads(run(cli, "run", "--allow-model-calls", "--max-model-calls", "0", cwd=offline, env=env))
    record = json.loads(run(cli, "context", cwd=offline, env=env))["run"]
    assert record["id"] == result["run"] and record["status"] == "completed" and record["model_settings"]["model_free"]
    return {"sdist": sdist.name, "wheel": wheel.name, "wheel_sha256": sha256(wheel.read_bytes()).hexdigest(),
            "package_files": counts[0], "portable_resources": counts[1],
            "passed": ["sdist to wheel", "normal library install and Python application", "zero-call CLI JSON",
                       "isolated recording replay, export and serve", "--user kit, replay, export and serve"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, epilog="Requires build, setuptools, wheel and pip >= 22.3.")
    parser.add_argument("--library-python", type=Path, default=sys.executable,
                        help="Base Python with the ordinary runtime dependencies already installed (default: current).")
    parser.add_argument("--dist-dir", type=Path, help="Keep checked distributions in this empty directory.")
    args = parser.parse_args()
    with TemporaryDirectory() as folder:
        work = Path(folder).resolve()
        dist = args.dist_dir.resolve() if args.dist_dir else work / "dist"
        dist.mkdir(parents=True, exist_ok=True)
        if any(dist.iterdir()):
            parser.error("--dist-dir must be empty")
        print(json.dumps(verify(work, args.library_python, dist), indent=2))
