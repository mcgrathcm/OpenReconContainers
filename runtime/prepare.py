"""Stage the shared runtime and derive build settings from OpenReconLabel.json."""
import json
import re
import shlex
import shutil
from pathlib import Path

import jsonschema
import yaml


def install(name, destination):
    return f'install -D -m 0644 "{{{{ get_file({json.dumps(name)}) }}}}" {shlex.quote(destination)}'


def prepare(root, repository=None):
    root = Path(root).resolve()
    repository = Path(repository).resolve() if repository is not None else root.parents[1]
    label = json.loads((root / "OpenReconLabel.json").read_text())
    schema = json.loads((repository / "vendor/openrecon/recipes/OpenReconSchema_1.1.0.json").read_text())
    jsonschema.validate(label, schema)
    definitions = label["parameters"]
    ids = [item["id"] for item in definitions]
    if len(ids) != len(set(ids)):
        raise ValueError("UI parameter ids must be unique")
    for item in definitions:
        if item["type"] == "choice" and item["default"] not in [value["id"] for value in item["values"]]:
            raise ValueError(f"Invalid default choice: {item['id']}")
        if item["type"] in ("int", "double") and not item["minimum"] <= item["default"] <= item["maximum"]:
            raise ValueError(f"Default outside range: {item['id']}")
    selector = next(item for item in definitions if item["id"] == "config")
    if len(selector["values"]) != 1:
        raise ValueError("This template has one recon.jl entry point; use another choice parameter for algorithm selection")
    config = selector["default"]
    if not re.fullmatch(r"[a-z][a-z0-9_]*", config) or config == "julia_runtime":
        raise ValueError("config must be a Python-compatible module name")
    recipe = yaml.safe_load((root / "build.yaml").read_text())
    if recipe["version"] != label["general"]["version"]:
        raise ValueError("build.yaml and OpenReconLabel.json versions must agree")
    variables = recipe["variables"]
    threads = variables.get("julia_threads", 1)
    if type(threads) is not int or threads < 1:
        raise ValueError("julia_threads must be a positive integer")
    sysimage = variables.get("use_sysimage", True)
    if type(sysimage) is not bool:
        raise ValueError("use_sysimage must be a Boolean")
    mode = variables.get("sysimage_mode", "deployment" if sysimage else "none")
    if mode not in ("none", "baseline", "deployment") or sysimage != (mode != "none"):
        raise ValueError("sysimage_mode must agree with use_sysimage")
    cpus = label["reconstruction"]["min_count_required_cpu_cores"]
    memory = label["reconstruction"]["min_required_memory"]
    variables["default_config"] = config
    variables["runtime_bart_threads"] = cpus
    generated = root / "generated"
    generated.mkdir(exist_ok=True)
    files = [entry for entry in recipe["files"] if not entry["name"].startswith("runtime_") and not entry["name"].startswith("asset_")]
    for name in ("bridge.py", "run.jl", "install.jl", "build_sysimage.jl", "precompile_baseline.jl", "src/OpenReconRuntime.jl"):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repository / "runtime" / name, path)
        files.append(dict(name="runtime_" + Path(name).name, filename=path.relative_to(root).as_posix()))
    alias = generated / "selector.py"
    alias.write_text("from julia_runtime import process\n")
    files.append(dict(name="runtime_selector.py", filename=alias.relative_to(root).as_posix()))
    settings = dict(julia_threads=threads, bart_threads=cpus, memory_mb=memory, sysimage=sysimage)
    (generated / "runtime.json").write_text(json.dumps(settings, indent=2) + "\n")
    files.append(dict(name="runtime_settings.json", filename="generated/runtime.json"))
    defaults = {item["id"]: item["default"] for item in definitions}
    (generated / "defaults.json").write_text(json.dumps(defaults, indent=2) + "\n")
    files.append(dict(name="runtime_defaults.json", filename="generated/defaults.json"))
    asset_commands = []
    if (root / "assets").is_dir():
        for index, asset in enumerate(sorted((root / "assets").rglob("*"))):
            if asset.is_file():
                key = f"asset_{index}{asset.suffix}"
                files.append(dict(name=key, filename=asset.relative_to(root).as_posix()))
                asset_commands.append(install(key, "/opt/recon/julia/" + asset.relative_to(root).as_posix()))
    for directive in recipe["build"]["directives"]:
        options = directive.get("with", {})
        if options.get("runtime_assets"):
            directive["group"] = [dict(run=["mkdir -p /opt/recon/julia/assets", *asset_commands])]
        elif options.get("runtime_sysimage"):
            commands = [install("runtime_build_sysimage.jl", "/opt/recon/julia/build_sysimage.jl"),
                        install("precompile.jl", "/opt/recon/julia/precompile.jl"),
                        install("runtime_defaults.json", "/opt/recon/julia/defaults.json"),
                        install("runtime_precompile_baseline.jl", "/opt/recon/julia/precompile_baseline.jl")]
            if sysimage:
                commands.append(f"OMP_NUM_THREADS=1 JULIA_NUM_THREADS=1 JULIA_IMAGE_THREADS=1 julia --startup-file=no --threads=1,0 --gcthreads=1,0 /opt/recon/julia/build_sysimage.jl {mode}")
            commands.append("chmod -R a+rX /opt/recon /opt/julia-depot")
            directive["group"] = [dict(run=commands)]
        elif options.get("runtime_selector"):
            directive["group"] = [dict(run=[install("runtime_selector.py", f"/opt/code/python-ismrmrd-server/{config}.py")])]
    recipe["files"] = files
    (root / "build.yaml").write_text(yaml.safe_dump(recipe, sort_keys=False, width=110))
    tool = recipe["name"]
    version = recipe["version"]
    (root / "params.sh").write_text(f'#!/usr/bin/env bash\nexport toolName={shlex.quote(tool)}\nexport version={shlex.quote(version)}\nexport baseDockerImage={shlex.quote(tool + ":" + version)}\nexport localDockerImage=${{baseDockerImage}}\n')
    print(f"Prepared {tool}: {cpus} BART threads, {memory} MB RAM, {threads} Julia threads, sysimage={sysimage}")
