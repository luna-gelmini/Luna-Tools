import argparse
import datetime
import json
import os
import re
import shutil
import struct
import sys

DLL = [
    ('VRC.SDK3.Dynamics.PhysBone', '2a2c05204084d904aa4945ccff20d8e5'),
    ('VRC.SDK3.Dynamics.Constraint', '58e2f01a24261a14cb82e6d3399e8b16'),
    ('VRC.SDK3.Dynamics.Contact', '80f1b8067b0760e4bb45023bc2e9de66'),
    ('VRC.Core', '4ecd63eff847044b68db9453ce219299'),
    ('VRC.SDK3', '67cc4cb7839cd3741b63733d5adf0442'),
]
YAML = ('.asset', '.controller', '.prefab', '.unity', '.anim', '.mat', '.overrideController', '.mask')
PACKAGES = ['com.vrchat.avatars', 'com.vrchat.base', 'com.vrchat.core.vpm-resolver', 'gogoloco',
            'nadena.dev.modular-avatar', 'nadena.dev.ndmf', 'vrchat.blackstartx.gesture-manager']
EXTRA_DEPS = {
    'dev.ladyluh.questkit': 'https://github.com/luna-gelmini/QuestKit.git',
    'dev.ladyluh.lunatools': 'https://github.com/luna-gelmini/Luna-Tools.git',
}
POIYOMI_TOON = os.path.join('Assets', '_PoiyomiShaders', 'Shaders', '9.3', 'Toon', 'Poiyomi Toon.shader.meta')

log = []


def say(*parts):
    line = ' '.join(str(p) for p in parts)
    print(line)
    log.append(line)


def md4(msg):
    def f(x, y, z): return (x & y) | (~x & z)
    def g(x, y, z): return (x & y) | (x & z) | (y & z)
    def h(x, y, z): return x ^ y ^ z
    def rotl(x, n): return ((x << n) | (x >> (32 - n))) & 0xffffffff

    length = len(msg) * 8
    msg += b'\x80'
    while len(msg) % 64 != 56:
        msg += b'\0'
    msg += struct.pack('<Q', length)
    a, b, c, d = 0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476
    rounds = [
        (f, 0, [3, 7, 11, 19], list(range(16))),
        (g, 0x5a827999, [3, 5, 9, 13], [0, 4, 8, 12, 1, 5, 9, 13, 2, 6, 10, 14, 3, 7, 11, 15]),
        (h, 0x6ed9eba1, [3, 9, 11, 15], [0, 8, 4, 12, 2, 10, 6, 14, 1, 9, 5, 13, 3, 11, 7, 15]),
    ]
    for i in range(0, len(msg), 64):
        x = struct.unpack('<16I', msg[i:i + 64])
        aa, bb, cc, dd = a, b, c, d
        for fn, k, shifts, order in rounds:
            for step in range(16):
                s = shifts[step % 4]
                j = order[step]
                if step % 4 == 0:
                    a = rotl((a + fn(b, c, d) + x[j] + k) & 0xffffffff, s)
                elif step % 4 == 1:
                    d = rotl((d + fn(a, b, c) + x[j] + k) & 0xffffffff, s)
                elif step % 4 == 2:
                    c = rotl((c + fn(d, a, b) + x[j] + k) & 0xffffffff, s)
                else:
                    b = rotl((b + fn(c, d, a) + x[j] + k) & 0xffffffff, s)
        a, b, c, d = (a + aa) & 0xffffffff, (b + bb) & 0xffffffff, (c + cc) & 0xffffffff, (d + dd) & 0xffffffff
    return struct.pack('<4I', a, b, c, d)


def file_id(namespace, cls):
    return struct.unpack('<i', md4(b's\0\0\0' + (namespace + cls).encode())[:4])[0]


def dll_for(namespace):
    return next((g for prefix, g in DLL if namespace.startswith(prefix)), None)


def read(path):
    with open(path, encoding='utf-8', errors='surrogateescape') as fh:
        return fh.read()


def write(path, text):
    with open(path, 'w', encoding='utf-8', errors='surrogateescape', newline='') as fh:
        fh.write(text)


def guid_of(meta):
    m = re.search(r'^guid: ([0-9a-f]{32})', read(meta), re.M)
    return m.group(1) if m else None


def yaml_files(root, skip=()):
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in skip]
        for name in files:
            if name.endswith(YAML):
                yield os.path.join(folder, name)


def find_stubs(assets):
    stubs = {}
    for folder, _, files in os.walk(os.path.join(assets, 'Scripts')):
        for name in files:
            if not name.endswith('.cs'):
                continue
            path = os.path.join(folder, name)
            m = re.search(r'^\s*namespace\s+([\w.]+)', read(path), re.M)
            namespace = m.group(1) if m else ''
            cls = name[:-3]
            dll, guid = dll_for(namespace), guid_of(path + '.meta')
            if dll and guid:
                stubs[guid] = (file_id(namespace, cls), dll)
            else:
                say('  ! unmapped stub (left alone):', namespace + '.' + cls)
    return stubs


def remap(assets, stubs, dry):
    changed = 0
    for path in yaml_files(assets, skip=('Scripts', '_PoiyomiShaders')):
        text = original = read(path)
        for guid, (fid, dll) in stubs.items():
            text = text.replace('{fileID: 11500000, guid: %s, type: 3}' % guid, '{fileID: %d, guid: %s, type: 3}' % (fid, dll))
        if text != original:
            changed += 1
            if not dry:
                write(path, text)
    say('remapped script refs in', changed, 'files')


def placeholder_shaders(assets):
    found = {}
    folder = os.path.join(assets, 'Shader')
    if os.path.isdir(folder):
        for name in os.listdir(folder):
            if name.endswith('.shader'):
                path = os.path.join(folder, name)
                m = re.search(r'Shader\s+"([^"]+)"', read(path))
                found[guid_of(path + '.meta')] = m.group(1) if m else name
    return found


def get_float(text, key):
    m = re.search(r'\n\s*- %s: ([-\d.eE]+)' % re.escape(key), text)
    return float(m.group(1)) if m else None


def set_float(text, key, value):
    return re.sub(r'(\n\s*- %s: )[-\d.eE]+' % re.escape(key), r'\g<1>%s' % value, text)


def get_tex(text, key):
    m = re.search(r'\n\s*- %s:\n\s*m_Texture: (\{[^}]*\})' % re.escape(key), text)
    return m.group(1) if m else None


def set_tex(text, key, ref):
    return re.sub(r'(\n\s*- %s:\n\s*m_Texture: )\{[^}]*\}' % re.escape(key), lambda m: m.group(1) + ref, text)


def fix_materials(assets, poi_guid, placeholders, dry):
    poiyomi = {g for g, n in placeholders.items() if 'poiyomi' in n.lower()}
    for g, n in placeholders.items():
        if g not in poiyomi:
            say('  ! non-Poiyomi shader needs a manual swap:', n)
    for folder, dirs, files in os.walk(assets):
        dirs[:] = [d for d in dirs if d != '_PoiyomiShaders']
        for name in files:
            if not name.endswith('.mat'):
                continue
            path = os.path.join(folder, name)
            text = original = read(path)
            notes = []
            m = re.search(r'm_Shader: \{fileID: \d+, guid: ([0-9a-f]{32})', text)
            shader = m.group(1) if m else None
            if shader in poiyomi and poi_guid:
                text = text.replace(m.group(0), 'm_Shader: {fileID: 4800000, guid: ' + poi_guid)
                notes.append('-> Poiyomi 9.3')
            if shader in poiyomi or shader == poi_guid:
                if get_float(text, '_ShaderOptimizerEnabled'):
                    text = set_float(text, '_ShaderOptimizerEnabled', 0)
                    notes.append('unlocked')
                if get_float(text, '_AlphaForceOpaque') and (get_float(text, '_Mode') or 0) >= 2:
                    text = set_float(text, '_AlphaForceOpaque', 0)
                    notes.append('alpha on')
                if get_float(text, '_LightingMode') == 4:
                    main = get_tex(text, '_MainTex')
                    for key in ('_1st_ShadeMap', '_2nd_ShadeMap'):
                        current = get_tex(text, key)
                        if main and current and 'fileID: 0' in current:
                            text = set_tex(text, key, main)
                            notes.append(key + '=main')
            if text != original:
                say('  mat', name, ', '.join(notes))
                if not dry:
                    write(path, text)


def archive_stubs(assets, target):
    os.makedirs(target, exist_ok=True)
    for name in ('Scripts', 'Shader'):
        src = os.path.join(assets, name)
        if os.path.isdir(src):
            shutil.move(src, os.path.join(target, name))
            if os.path.exists(src + '.meta'):
                shutil.move(src + '.meta', os.path.join(target, name + '.meta'))
    say('stubs/placeholders archived ->', target)


def install_packages(project, template, dry):
    packages = os.path.join(project, 'Packages')
    for name in PACKAGES:
        if not os.path.isdir(os.path.join(packages, name)):
            say('package', name)
            if not dry:
                shutil.copytree(os.path.join(template, 'Packages', name), os.path.join(packages, name))
    if dry:
        return
    shutil.copy(os.path.join(template, 'Packages', 'vpm-manifest.json'), packages)
    manifest_path = os.path.join(packages, 'manifest.json')
    with open(manifest_path) as fh:
        manifest = json.load(fh)
    with open(os.path.join(template, 'Packages', 'manifest.json')) as fh:
        template_deps = json.load(fh)['dependencies']
    for key, value in list(template_deps.items()) + list(EXTRA_DEPS.items()):
        manifest['dependencies'].setdefault(key, value)
    with open(manifest_path, 'w') as fh:
        json.dump(manifest, fh, indent=2)


def main():
    ap = argparse.ArgumentParser(description='Prepare an AssetRipper avatar project before opening it in Unity.')
    ap.add_argument('project', help='the AssetRipper project folder')
    ap.add_argument('--template', required=True, help='a working avatar project to copy packages from')
    ap.add_argument('--name', help='avatar name (default: the project folder name)')
    ap.add_argument('--archive', help='backup folder (default: _archive next to the project)')
    ap.add_argument('--dry', action='store_true', help='only report what would change')
    args = ap.parse_args()

    project = os.path.abspath(args.project)
    args.template = os.path.abspath(args.template)
    args.archive = os.path.abspath(args.archive or os.path.join(os.path.dirname(project), '_archive'))
    if not os.path.isfile(os.path.join(args.template, 'Packages', 'manifest.json')):
        sys.exit('template is not a Unity project: ' + args.template)
    assets = os.path.join(project, 'Assets')
    name = args.name or os.path.basename(project.rstrip('/\\'))
    if not os.path.isdir(assets):
        sys.exit('no Assets folder in ' + project)
    if os.path.exists(os.path.join(project, 'Temp', 'UnityLockfile')):
        say('! Unity seems to have this project open; close it first for a clean import')

    backup = os.path.join(args.archive, '%s_original_%s' % (name, datetime.date.today().isoformat()))
    if os.path.exists(backup):
        say('backup exists, kept:', backup)
    elif not args.dry:
        shutil.copytree(assets, os.path.join(backup, 'Assets'))
        shutil.copytree(os.path.join(project, 'Packages'), os.path.join(backup, 'Packages'))
        say('backup ->', backup)

    stubs = find_stubs(assets)
    placeholders = placeholder_shaders(assets)
    say('stub scripts:', len(stubs), '| placeholder shaders:', len(placeholders))
    remap(assets, stubs, args.dry)

    poiyomi_dir = os.path.join(assets, '_PoiyomiShaders')
    template_poi = os.path.join(args.template, 'Assets', '_PoiyomiShaders')
    if not os.path.isdir(poiyomi_dir) and os.path.isdir(template_poi) and not args.dry:
        shutil.copytree(os.path.join(args.template, 'Assets', '_PoiyomiShaders'), poiyomi_dir)
        shutil.copy(os.path.join(args.template, 'Assets', '_PoiyomiShaders.meta'), assets)
        say('copied Poiyomi from template')
    poi_metas = [m for m in (os.path.join(assets, POIYOMI_TOON), os.path.join(args.template, POIYOMI_TOON)) if os.path.isfile(m)]
    poi_guid = guid_of(poi_metas[0]) if poi_metas else None
    if poi_guid is None:
        say('! Poiyomi 9.3 not found in the project or template; Poiyomi materials keep their shader')
    fix_materials(assets, poi_guid, placeholders, args.dry)

    if not args.dry:
        archive_stubs(assets, os.path.join(args.archive, name + '_stubs'))
    install_packages(project, args.template, args.dry)

    hashed = sum(read(p).count('blendShape.path_0x') for p in yaml_files(assets) if p.endswith('.anim'))
    say('hashed blendshape bindings:', hashed, '(fix in Unity: Tools > Luna Tools > Rip Prep)')
    if not args.dry:
        with open(os.path.join(project, 'LunaTools_rip_prep.log'), 'w', encoding='utf-8') as fh:
            fh.write('\n'.join(log))
    say('done. Open the project in Unity, select the avatar root, run Tools > Luna Tools > Rip Prep.')


if __name__ == '__main__':
    main()
