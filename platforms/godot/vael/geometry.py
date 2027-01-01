"""Static GLB LODs shared across world cells. Animated actors use the Puppet path."""
import ctypes as ct
from ctypes.util import find_library
import io
import json
import math
import struct
from pathlib import Path

import numpy as np
from PIL import Image
from modelkit import Mesh, DOUBLE
from .. import flora


def reduce_faces(vertices, indices, target):
    if len(indices) <= target * 3:
        return indices
    api = ct.CDLL(find_library("meshoptimizer")).meshopt_simplifySloppy
    api.restype = ct.c_size_t
    api.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_size_t,
                    ct.c_size_t, ct.c_size_t, ct.c_float, ct.c_void_p]
    reduced = np.empty_like(indices)
    for budget in (target, target*2, target*4):
        n = api(reduced.ctypes.data, indices.ctypes.data, indices.size, vertices.ctypes.data,
                len(vertices), 12, min(indices.size,budget*3), 1., None)
        if n >= 3:
            return reduced[:n]
    raise ValueError("Malha vazia após redução")


def mesh():
    return Mesh([("root",None,(0,0,0))])


def transform(node):
    if "matrix" in node:
        return np.array(node["matrix"]).reshape(4,4).T
    x,y,z,w=node.get("rotation",[0,0,0,1])
    m=np.eye(4)
    m[:3,:3]=np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],
                       [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],
                       [2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])*node.get("scale",[1,1,1])
    m[:3,3]=node.get("translation",[0,0,0])
    return m


def glb(path, budget, atlas):
    raw=path.read_bytes()
    magic,version,total,n,kind=struct.unpack_from("<5I",raw)
    if magic!=0x46546c67 or version!=2 or total!=len(raw) or kind!=0x4e4f534a:
        raise ValueError(f"GLB inválido: {path}")
    g=json.loads(raw[20:20+n])
    binary=memoryview(raw)[28+n:]
    def access(i):
        a=g["accessors"][i]
        v=g["bufferViews"][a["bufferView"]]
        dtype=np.dtype({5126:"<f4",5125:"<u4",5123:"<u2",5121:"u1"}[a["componentType"]])
        width={"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4}[a["type"]]
        offset=v.get("byteOffset",0)+a.get("byteOffset",0)
        data=np.ndarray((a["count"],width),dtype,binary,offset,(v.get("byteStride",width*dtype.itemsize),dtype.itemsize))
        return data.astype(float)/np.iinfo(dtype).max if a.get("normalized") else data

    positions,colors,triangles=[],[],[]
    images={}
    def visit(i,parent):
        node=g["nodes"][i]
        mat=parent@transform(node)
        for child in node.get("children",[]):
            visit(child,mat)
        if "mesh" not in node:
            return
        for part in g["meshes"][node["mesh"]]["primitives"]:
            if part.get("mode",4)!=4:
                continue
            att=part["attributes"]
            pts=access(att["POSITION"])@mat[:3,:3].T+mat[:3,3]
            indices=access(part["indices"]).ravel() if "indices" in part else np.arange(len(pts))
            if indices.dtype.kind not in "ui" or indices.size%3 or (indices.size and indices.max()>=len(pts)) or not np.isfinite(pts).all():
                raise ValueError(f"Primitiva inválida: {path}")
            triangles.append(indices.astype(np.uint32)+sum(map(len,positions)))
            positions.append(pts)
            material=g["materials"][part["material"]] if "material" in part else {}
            pbr=material.get("pbrMetallicRoughness",{})
            rgb=np.ones_like(pts)*pbr.get("baseColorFactor",[.55,.47,.34])[:3] if "baseColorTexture" not in pbr else np.ones_like(pts)
            if "COLOR_0" in att:
                rgb*=access(att["COLOR_0"])[:,:3]
            if "baseColorTexture" in pbr and "TEXCOORD_0" in att:
                texture=g["textures"][pbr["baseColorTexture"]["index"]]
                if "source" not in texture:
                    if isinstance(atlas,str):
                        import base64
                        image=np.frombuffer(base64.b64decode(atlas),np.uint8,count=64*64*3).reshape(64,64,3)
                        u,v=(access(att["TEXCOORD_0"])*64).astype(int).T%64
                        rgb*=(image[v,u]/255.)**2
                    else:
                        rgb*=[.39,.27,.15]
                    colors.append(rgb)
                    continue
                img=texture["source"]
                if img not in images:
                    source=g["images"][img]
                    if "bufferView" in source:
                        v=g["bufferViews"][source["bufferView"]]
                        start=v.get("byteOffset",0)
                        image=Image.open(io.BytesIO(binary[start:start+v["byteLength"]]))
                    else:
                        local=(path.parent/source["uri"]).resolve()
                        if not local.is_relative_to(path.parents[2].resolve()):
                            raise ValueError("Textura fora dos assets")
                        image=Image.open(local)
                    images[img]=np.asarray(image.convert("RGB").resize((64,64)),float)/255
                u,v=(access(att["TEXCOORD_0"])*64).astype(int).T%64
                rgb*=images[img][v,u]**2
            colors.append(rgb)
    for i in g["scenes"][g.get("scene",0)]["nodes"]:
        visit(i,np.eye(4))
    pts=np.ascontiguousarray(np.concatenate(positions),dtype=np.float32)
    faces=reduce_faces(pts,np.concatenate(triangles),budget).reshape(-1,3)
    if len(faces)>2*budget:
        faces=faces[:2*budget]
    unique,ind=np.unique(faces.ravel(),return_inverse=True)
    ind=ind.reshape(-1,3)
    rgb=(np.sqrt(np.clip(np.concatenate(colors)[faces].mean(axis=1),0,1))*255).astype(int)
    scale=max(1,math.ceil(float(np.abs(pts).max())/15))
    m=mesh()
    m.scale=scale
    m.add("root",-pts[unique][:,[2,0,1]]*[1,1,-1]/scale,
          [(f,(r<<16)|(g<<8)|b,DOUBLE) for f,(r,g,b) in zip(ind,rgb)])
    m.cuts=[(0,0),(len(m.verts),len(m.faces))]
    if not m.faces:
        raise ValueError("Modelo vazio: "+str(path))
    return m


def landscape():
    m=mesh()
    # One reusable grid. The controller samples the terrain around the player.
    # Each core only projects its own vertices. Duplicate the joining row.
    for y in range(17):
        if y==9:
            m.verts.extend(m.verts[-17:])
        for x in range(17):
            m.verts.append((((x-8)*1.8,(y-8)*1.8,0),(0,0,1),0))
            if x and y:
                i=len(m.verts)-1
                for f in [(i-18,i-17,i-1),(i-1,i-17,i)]:
                    m.faces.append((*f,(48,87,24),DOUBLE))
    m.cuts=[(0,0),(153,256)]
    return m


def library(data):
    root=Path(data["source"]).resolve()
    models={"ground":landscape()}
    for i,t in enumerate(data["trees"]):
        models["tree"+str(i)]=flora.model(t,"Flora")
    for path in sorted(data["models"]):
        file=(root/path.removeprefix("res://")).resolve()
        if not any(file.is_relative_to((root/folder).resolve()) for folder in ("assets","game")) or file.suffix!=".glb":
            raise ValueError("Esperado um GLB em assets ou game: "+path)
        models[path]=glb(file,132 if "/characters/" in path or "/monsters/" in path else 76,data["models"][path])
    for key,box,color in [("marker",(.25,.25,.55),0xf4bf54),("post",(.5,.055,.58),0x956444)]:
        m=mesh()
        x,y,z=box
        m.box("root",(-x,-y,0),(x,y,z),color,DOUBLE)
        m.cuts=[(0,0),(len(m.verts),len(m.faces))]
        models[key]=m
    return models
