"""Synchronize the scanner dropdown, Python aliases and build assets from methods.toml."""
from pathlib import Path
import json
import re
import shlex
import tomllib

import yaml


def install(name, destination):
    return f'install -D -m 0644 "{{{{ get_file({json.dumps(name)}) }}}}" {shlex.quote(destination)}'


def prepare(root):
    registry = tomllib.loads((root / 'methods.toml').read_text())
    methods = registry['methods']
    ids = [method['id'] for method in methods]
    if not ids or len(ids) != len(set(ids)) or registry['default'] not in ids:
        raise ValueError('Methods need unique ids and a listed default')
    recipe = yaml.safe_load((root / 'build.yaml').read_text())
    recipe['variables']['default_method'] = registry['default']
    files = [file for file in recipe['files'] if not file['name'].startswith('method_')]
    commands, warmups = [], []
    staged_warmups = {}
    for method in methods:
        id = method['id']
        if not re.fullmatch(r'[a-z][a-z0-9_]*', id) or id == 'bios214multirecon':
            raise ValueError(f'Invalid method id: {id}')
        folder = root / 'methods' / id
        assets = sorted(path for path in folder.rglob('*') if path.suffix in ('.jl','.seq') and path.is_file())
        if not (folder / 'recon.jl').is_file() or not any(path.suffix == '.seq' for path in assets):
            raise ValueError(f'{id} needs recon.jl and an accompanying .seq')
        for index, path in enumerate(assets):
            name = f'method_{id}_{index}{path.suffix}'
            relative = path.relative_to(root).as_posix()
            files.append(dict(name=name, filename=relative))
            commands.append(install(name, '/opt/recon/julia/' + relative))
        alias = f'method_{id}.py'
        files.append(dict(name=alias, contents=(
            'from bios214multirecon import process as reconstruct\n\n'
            'def process(connection, config, metadata):\n'
            f'    return reconstruct(connection, config, metadata, method={id!r})\n')))
        commands.append(install(alias, f'/opt/code/python-ismrmrd-server/{id}.py'))
        if 'warmup' in method:
            fixture = root / method['warmup']
            if not fixture.is_file():
                raise ValueError(f'Missing MRD warm-up data for {id}: {fixture}')
            name = staged_warmups.get(fixture.resolve())
            if name is None:
                name = f'method_{id}_warmup.h5'
                files.append(dict(name=name, filename=method['warmup']))
                staged_warmups[fixture.resolve()] = name
            warmups.append(install(name, f'/opt/recon/julia/warmup/{id}.h5'))
        elif not method.get('placeholder', False):
            raise ValueError(f'Add warmup="training/{id}.h5" for real method {id}')
    recipe['files'] = files
    for directive in recipe['build']['directives']:
        options = directive.get('with', {})
        if options.get('multirecon_methods'):
            directive['group'] = [dict(run=commands)]
        elif options.get('multirecon_sysimage'):
            directive['group'] = [dict(run=[
                install('build_sysimage.jl','/opt/recon/julia/build_sysimage.jl'),
                install('precompile.jl','/opt/recon/julia/precompile.jl'),
                *warmups,
                'OMP_NUM_THREADS=1 JULIA_NUM_THREADS=1 JULIA_IMAGE_THREADS=1 julia --startup-file=no --threads=1,0 --gcthreads=1,0 /opt/recon/julia/build_sysimage.jl',
                'rm -rf /opt/recon/julia/warmup',
                'chmod -R a+rX /opt/recon /opt/julia-depot'])]
    label = json.loads((root / 'OpenReconLabel.json').read_text())
    choice = next(p for p in label['parameters'] if p['id'] == 'config')
    choice['default'] = registry['default']
    choice['values'] = [dict(id=m['id'],name=dict(en=m['name'])) for m in methods]
    (root / 'OpenReconLabel.json').write_text(json.dumps(label,indent=2)+'\n')
    (root / 'build.yaml').write_text(yaml.safe_dump(recipe,sort_keys=False,width=110))
    print('Prepared scanner methods: ' + ', '.join(ids))


if __name__ == '__main__':
    prepare(Path(__file__).resolve().parent)
