"""Importador offline glTF 2.0 para modelkit. Uma malha em repouso por arquivo,
transformacoes aplicadas, skin rigida opcional. Os clipes continuam em Mesh.clip.
"""
import base64
import json
import struct
from pathlib import Path

import numpy as np
from modelkit import DOUBLE, GLOW, Mesh

# glTF Y para cima -> C3D Z para cima (frente do modelo continua em +X).
AXES = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]])
TYPES = {5121: 'u1', 5123: '<u2', 5125: '<u4', 5126: '<f4'}


def document(path):
    raw = path.read_bytes()
    binary = None
    if raw.startswith(b'glTF'):
        if len(raw) < 28 or struct.unpack_from('<II', raw, 4) != (2, len(raw)):
            raise ValueError('Cabecalho GLB invalido')
        size, tag = struct.unpack_from('<I4s', raw, 12)
        if tag != b'JSON' or size + 28 > len(raw):
            raise ValueError('JSON do GLB ausente')
        length, tag = struct.unpack_from('<I4s', raw, 20 + size)
        if tag != b'BIN\0' or length + size + 28 != len(raw):
            raise ValueError('BIN do GLB invalido')
        binary, raw = raw[28 + size:], raw[20:20 + size]
    doc = json.loads(raw)
    if doc['asset']['version'] != '2.0' or doc.get('extensionsRequired'):
        raise ValueError('Requer glTF 2.0 sem extensoes obrigatorias')
    buffers = []
    for buf in doc['buffers']:
        uri = buf.get('uri')
        data = binary
        if uri and uri.startswith('data:'):
            data = base64.b64decode(uri.split(';base64,', 1)[-1], validate=True)
        elif uri:
            target = (path.parent / uri).resolve()
            if not target.is_relative_to(path.parent.resolve()):
                raise ValueError('Buffer externo fora da pasta do modelo')
            data = target.read_bytes()
        if data is None or len(data) < buf['byteLength']:
            raise ValueError('Buffer truncado')
        buffers.append(data[:buf['byteLength']])

    def read(index, kind):
        acc = doc['accessors'][index]
        if acc['type'] != kind or 'sparse' in acc or acc['componentType'] not in TYPES:
            raise ValueError('Accessor incompativel')
        n = acc['count']
        width = {'SCALAR': 1, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}[kind]
        dtype = np.dtype(TYPES[acc['componentType']])
        view = doc['bufferViews'][acc['bufferView']]
        data = buffers[view['buffer']]
        start, size = view.get('byteOffset', 0), view['byteLength']
        offset, stride = acc.get('byteOffset', 0), view.get('byteStride', width*dtype.itemsize)
        if (start < 0 or start + size > len(data) or offset < 0 or n < 1 or stride < width*dtype.itemsize
                or offset + (n-1)*stride + width*dtype.itemsize > size):
            raise ValueError('Accessor fora do buffer')
        a = np.ndarray((n, width), dtype, data, start + offset, (stride, dtype.itemsize))
        if not np.isfinite(a).all():
            raise ValueError('Coordenada nao finita')
        return a / np.iinfo(dtype).max if acc.get('normalized') else a

    return doc, read


def skeleton(doc, read, node):
    if 'skin' not in node:
        return [('raiz', None, (0, 0, 0))], ['raiz'], np.zeros((1, 3))
    skin = doc['skins'][node['skin']]
    joints, nodes = skin['joints'], doc['nodes']
    bind = read(skin['inverseBindMatrices'], 'MAT4').reshape(-1, 4, 4).transpose(0, 2, 1)
    if not 1 <= len(joints) <= 24 or len(bind) != len(joints):
        raise ValueError('Numero de ossos invalido')
    # Os eixos locais do C3D sao paralelos aos do mundo na pose de repouso.
    # Remover a orientacao de bind e usar apenas os pivos em metros.
    origins = np.linalg.inv(bind)[:, :3, 3] @ AXES.T
    names = [nodes[i]['name'] for i in joints]
    parents = {joints.index(c): i for i, j in enumerate(joints)
               for c in nodes[j].get('children', []) if c in joints}
    if len(set(names)) != len(names) or len(parents) != len(joints)-1:
        raise ValueError('Use nomes unicos e uma raiz')
    bones, visited = [], set()
    while len(bones) < len(names):
        for i, name in enumerate(names):
            p = parents.get(i)
            if i not in visited and (p is None or p in visited):
                bones.append((name, None if p is None else names[p],
                              origins[i] if p is None else origins[i] - origins[p]))
                visited.add(i)
                break
        else:
            raise ValueError('Ciclo na armadura')
    return bones, names, origins


def load_mesh(path, max_tris=2048):
    doc, read = document(Path(path))
    node, = [n for n in doc['nodes'] if 'mesh' in n]
    if any(k in node for k in ('matrix', 'translation', 'rotation', 'scale')):
        raise ValueError('Aplique as transformacoes da malha antes de exportar')
    bones, names, origins = skeleton(doc, read, node)
    mesh = Mesh(bones)
    for part in doc['meshes'][node['mesh']]['primitives']:
        if part.get('mode', 4) != 4 or 'targets' in part:
            raise ValueError('Use TRIANGLES sem morph targets')
        attrs = part['attributes']
        xyz = read(attrs['POSITION'], 'VEC3') @ AXES.T
        ix = read(part['indices'], 'SCALAR').ravel() if 'indices' in part else np.arange(len(xyz))
        if ix.dtype.kind not in 'iu' or len(ix) % 3 or ix.max() >= len(xyz) or len(mesh.faces) + len(ix)//3 > max_tris:
            raise ValueError('Indices ou limite de triangulos invalido')
        joint = np.zeros(len(xyz), dtype=int)
        if 'skin' in node:
            w = read(attrs['WEIGHTS_0'], 'VEC4')
            j = read(attrs['JOINTS_0'], 'VEC4')
            if (len(w) != len(xyz) or len(j) != len(w) or 'WEIGHTS_1' in attrs or j.dtype.kind != 'u'
                    or not np.allclose(w.max(axis=1), 1) or not np.allclose(w.sum(axis=1), 1)):
                raise ValueError('Use um unico peso 1 por vertice')
            joint = j[np.arange(len(w)), w.argmax(axis=1)]
            if joint.max() >= len(names):
                raise ValueError('Osso inexistente')
        tris = ix.reshape(-1, 3)
        if not np.all(joint[tris] == joint[tris[:, :1]]):
            raise ValueError('Triangulo entre ossos diferentes')
        mat = doc['materials'][part['material']] if 'material' in part else {}
        rgb = mat.get('pbrMetallicRoughness', {}).get('baseColorFactor', [1]*4)
        color = sum(round(c**.5 * 255) << shift for c, shift in zip(rgb, (16,8,0)))
        flags = (DOUBLE if mat.get('doubleSided') else 0) | (GLOW if any(mat.get('emissiveFactor', [])) else 0)
        for i in np.unique(joint[tris[:, 0]]):
            ids, local = np.unique(tris[joint[tris[:, 0]] == i], return_inverse=True)
            mesh.add(names[i], xyz[ids] - origins[i], [(t, color, flags) for t in local.reshape(-1, 3)])
    if not mesh.faces or len(mesh.verts) > 2048:
        raise ValueError('Malha vazia ou acima de 2048 vertices')
    return mesh
