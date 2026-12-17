"""Check generated build ordering and base-image reuse without building Docker."""
import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / 'containers/general-template'
spec = importlib.util.spec_from_file_location('prepare_template', SOURCE / 'prepare.py')
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)


@pytest.fixture
def repository(tmp_path):
    shutil.copytree(ROOT / 'runtime', tmp_path / 'runtime')
    destination = tmp_path / 'vendor/openrecon/recipes'
    destination.mkdir(parents=True)
    shutil.copy2(ROOT / 'vendor/openrecon/recipes/OpenReconSchema_1.1.0.json', destination)
    shutil.copytree(SOURCE, tmp_path / 'containers/general-template',
                    ignore=shutil.ignore_patterns('generated', 'src', '__pycache__'))
    return tmp_path


def commands(recipe):
    return [cmd for directive in recipe['build']['directives']
            for cmd in (directive['group'][0]['run'] if 'group' in directive else directive.get('run', []))]


@pytest.mark.parametrize('variant', ['reference', 'sysimage', 'deployment'])
@pytest.mark.parametrize('base', [None, 'ghcr.io/example/general-template-sysimage@sha256:' + 'a' * 64])
def test_build_modes_and_reuse(repository, variant, base):
    source = repository / 'containers/general-template'
    target = prepare.prepare_variant(variant, base, source=source, repository=repository)
    recipe = yaml.safe_load((target / 'build.yaml').read_text())
    cmds = commands(recipe)
    calls = [i for i, cmd in enumerate(cmds) if '/build_sysimage.jl ' in cmd]
    recon = next(i for i, cmd in enumerate(cmds) if cmd.startswith('install') and 'get_file("recon.jl")' in cmd)
    asset = next(i for i, cmd in enumerate(cmds) if cmd.startswith('install') and 'get_file("asset_0.seq")' in cmd)
    if variant == 'reference' or (variant == 'sysimage' and base):
        assert calls == []
    else:
        index, = calls
        assert (' baseline' if variant == 'sysimage' else ' deployment') in cmds[index]
        assert (index < recon and index < asset) if variant == 'sysimage' else (index > recon and index > asset)
    if variant == 'sysimage' and not base:
        assert not any('runtime_defaults.json' in cmd for cmd in cmds[:calls[0]])
    if base:
        assert recipe['build']['base-image'] == base
        assert not any('apt-get' in cmd or '/install.jl' in cmd for cmd in cmds)
        assert any('cmp /opt/recon/julia/Manifest.toml' in cmd for cmd in cmds)
        if variant == 'sysimage':
            assert any('sysimage-mode)' in cmd and '= baseline' in cmd for cmd in cmds)
    settings = json.loads((target / 'generated/runtime.json').read_text())
    assert settings['sysimage'] == (variant != 'reference')
    assert recipe['name'] == 'general-template-' + variant
    label = json.loads((target / 'OpenReconLabel.json').read_text())
    assert label['general']['name']['en'] == recipe['name']
    assert (target / 'generated/selector.py').read_bytes() == (source / 'generaltemplate.py').read_bytes()
    for item in recipe['files']:
        if 'filename' in item:
            assert (target / item['filename']).is_file(), item
    marker = next(cmd for cmd in cmds if cmd.startswith('printf'))
    expected = {'reference': 'none', 'sysimage': 'baseline', 'deployment': 'deployment'}[variant]
    result = subprocess.check_output(['bash', '-c', marker.split(' > ')[0]])
    assert result == (expected + '\n').encode()


def test_ui_and_recon_edits_preserve_baseline_compile_stage(repository):
    source = repository / 'containers/general-template'
    target = prepare.prepare_variant('sysimage', source=source, repository=repository)
    def compilation():
        recipe = yaml.safe_load((target / 'build.yaml').read_text())
        return next(d for d in recipe['build']['directives'] if d.get('with', {}).get('runtime_sysimage'))
    before = compilation()
    (source / 'recon.jl').write_text('recon(raw; params, context) = []\n')
    label = json.loads((source / 'OpenReconLabel.json').read_text())
    label['parameters'].append(dict(id='iterations', label={'en':'Iterations'}, type='int', minimum=1, maximum=100, default=5))
    (source / 'OpenReconLabel.json').write_text(json.dumps(label))
    prepare.prepare_variant('sysimage', source=source, repository=repository)
    assert compilation() == before
    assert json.loads((target / 'generated/defaults.json').read_text())['iterations'] == 5
    assert (target / 'recon.jl').read_bytes() == (source / 'recon.jl').read_bytes()
