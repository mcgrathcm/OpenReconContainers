"""Generate one named template variant; build output stays outside source control."""
import argparse
import json
import runpy
import shutil
from pathlib import Path

import yaml

SOURCE = Path(__file__).resolve().parent
REPOSITORY = SOURCE.parents[1]
VARIANTS = {"reference": "none", "sysimage": "baseline", "deployment": "deployment"}


def prepare_variant(variant, base_image=None, *, source=SOURCE, repository=REPOSITORY):
    mode = VARIANTS[variant]
    source, repository = Path(source), Path(repository)
    name = f"general-template-{variant}"
    target = repository / "build/recipes" / name
    target.mkdir(parents=True, exist_ok=True)
    for filename in ("Project.toml", "Manifest.toml", "recon.jl", "precompile.jl", "stream.jl"):
        shutil.copy2(source / filename, target / filename)
    # Replace staged assets so removing a source asset cannot leave stale bundled files.
    if (target / "assets").exists():
        shutil.rmtree(target / "assets")
    shutil.copytree(source / "assets", target / "assets")
    recipe = yaml.safe_load((source / "build.yaml").read_text())
    label = json.loads((source / "OpenReconLabel.json").read_text())
    version = label["general"]["version"]
    if recipe["version"] != version:
        raise ValueError("build.yaml and OpenReconLabel.json versions must agree")
    recipe.update(name=name, version=version)
    recipe["variables"].update(use_sysimage=mode != "none", sysimage_mode=mode)
    recipe["deploy"]["bins"][0] = name
    general = label["general"]
    general["name"]["en"] = name
    general["id"] = name.replace("-", "")
    general["information"]["en"] = {
        "reference": "General Template: editable reconstruction, no custom sysimage",
        "sysimage": "General Template: editable reconstruction, reusable dependency sysimage",
        "deployment": "General Template: final deployment, reconstruction embedded in rebuilt sysimage",
    }[variant]
    general["regulatory_information"].update(device_trade_name=name, material_number=f"{name}_{version}")
    (target / "OpenReconLabel.json").write_text(json.dumps(label, indent=2) + "\n")
    (target / "OpenReconREADME.md").write_text(
        f"# {name} {version}\n\n{general['information']['en']}.\n\n"
        "Disable Prio Recon. Select the acquisition mode matching the bundled sequence.\n"
        "[README](https://github.com/mcgrathcm/OpenReconContainers/blob/main/"
        "containers/general-template/README.md).\n")
    tests = yaml.safe_load((source / "fulltest.yaml").read_text())
    tests.update(name=name, version=version)
    for test in tests["tests"]:
        test["command"] = test["command"].replace("general-template --", f"{name} --")
        if "expected_output_contains" in test:
            test["expected_output_contains"] = test["expected_output_contains"].replace("general-template ", name + " ")
    (target / "fulltest.yaml").write_text(yaml.safe_dump(tests, sort_keys=False))
    directives = recipe["build"]["directives"]
    support_index = next(i for i, d in enumerate(directives)
                         if any('runtime_OpenReconRuntime.jl' in cmd for cmd in d.get("run", [])))
    compile_index = next(i for i, d in enumerate(directives) if d.get("with", {}).get("runtime_sysimage"))
    before, after = directives[:support_index], directives[compile_index + 1:]
    support = [{"run": ['install -D -m 0644 "{{ get_file("runtime_OpenReconRuntime.jl") }}" /opt/recon/julia/src/OpenReconRuntime.jl']}]
    if base_image:
        recipe["build"]["base-image"] = base_image
        recipe["files"] = [entry for entry in recipe["files"] if entry["name"] != "julia"]
        checks = [f'cmp /opt/recon/julia/{name} "{{{{ get_file("{key}") }}}}"'
                  for name, key in (("Project.toml", "Project.toml"), ("Manifest.toml", "Manifest.toml"),
                                    ("src/OpenReconRuntime.jl", "runtime_OpenReconRuntime.jl"))]
        if mode == "baseline":
            checks += ['test "$(cat /opt/recon/julia/sysimage-mode)" = baseline',
                       'test -s /opt/recon/julia/recon.so']
        before = [{"run": checks}, {"environment": {
            "OPENRECON_SOFTWARE_VERSION": version, "OPENRECON_CONTAINER_VERSION": version}}]
        support = []
    reconstruction = [{"run": ['install -D -m 0644 "{{ get_file("recon.jl") }}" /opt/recon/julia/recon.jl']}]
    assets = [{"group": [{"run": []}], "with": {"runtime_assets": True}}]
    compilation = [{"group": [{"run": []}], "with": {"runtime_sysimage": True}}]
    if mode == "none" or (base_image and mode == "baseline"):
        compilation = []
    middle = [*reconstruction, *assets, *compilation] if mode == "deployment" else [*compilation, *reconstruction, *assets]
    marker = {"run": [f"printf '%s\\n' {mode} > /opt/recon/julia/sysimage-mode"]}
    if mode == "none":
        marker["run"].insert(0, "rm -f /opt/recon/julia/recon.so")
    recipe["build"]["directives"] = [*before, *support, *middle, *after[:-2], marker, *after[-2:]]
    (target / "build.yaml").write_text(yaml.safe_dump(recipe, sort_keys=False, width=110))
    prepare = runpy.run_path(str(repository / "runtime/prepare.py"))["prepare"]
    prepare(target, repository=repository)
    shutil.copy2(source / "generaltemplate.py", target / "generated/selector.py")
    recipe = yaml.safe_load((target / "build.yaml").read_text())
    # Baseline compilation must not depend on user code, assets or UI defaults.
    for directive in recipe["build"]["directives"]:
        if directive.get("with", {}).get("runtime_sysimage") and mode == "baseline":
            directive["group"][0]["run"] = [cmd for cmd in directive["group"][0]["run"]
                if 'get_file("precompile.jl")' not in cmd and 'runtime_defaults.json' not in cmd]
    (target / "build.yaml").write_text(yaml.safe_dump(recipe, sort_keys=False, width=110))
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("variant", choices=VARIANTS)
    parser.add_argument("--base-image")
    args = parser.parse_args()
    print(prepare_variant(args.variant, args.base_image))
