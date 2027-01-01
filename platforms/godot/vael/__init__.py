"""Lower the authored Vael campaign into indexed APP1 data, without a VM."""

import base64
import json
import math
from pathlib import Path
import re
import struct
from PIL import Image, ImageDraw, ImageFont

from .geometry import library

KINDS = "prop tree pebble harvest breakable enemy campfire npc chime chest song_seed forage portal landmark building_site shrine pickup boss workshop bed well practice".split()


def quote(text):
    return text.replace("—","-").replace("…","...").replace("“",'"').replace("”",'"').replace("’","'").encode("latin-1","replace")


def data_literal(data):
    return '\n'.join('"' + ''.join('\\%03o'%n for n in data[i:i+512]) + '"' for i in range(0,len(data),512))


def glyphs():
    font=ImageFont.truetype("DejaVuSansMono-Bold.ttf",15,layout_engine=ImageFont.Layout.BASIC)
    src=[]
    for i in range(256):
        img=Image.new("1",(10,18))
        ImageDraw.Draw(img).text((0,0),chr(i) if i>=32 else ' ',fill=1,font=font)
        src.append([sum(img.getpixel((x,y))<<x for x in range(10)) for y in range(18)])
    return src


def emit(c,models,index,folder):
    source=Path(c["source"])
    names=json.loads((source/"data/entities.json").read_text())["names"]
    texts=bytearray(b"\0")
    offsets={"":0}
    def text(value):
        if value not in offsets:
            offsets[value]=len(texts)
            texts.extend(quote(value)+b'\0')
        return offsets[value]

    output=[]
    def write(type_,name,rows):
        if not rows:
            raise ValueError("Vael sem dados para "+name)
        output.append(f"static constexpr {type_} {name}[]={{\n"+",\n".join(
            "{"+",".join(map(str,row))+"}" for row in rows)+"};")

    def const(name,value):
        output.append(f"constexpr int {name}={int(value)};")

    def point(x,z):
        return [round(x*8),round(z*8)]
    for key,n in [("low",1001),("high",513)]:
        raw=base64.b64decode(c[key],validate=True)
        if len(raw)!=n*n*2:
            raise ValueError("Grade do terreno truncada")
        output.append(f"alignas(4) static const char {key}[]=\n{data_literal(raw)};")

    items=list(c["items"])
    def item(key):
        return items.index(key) if key in items else -1
    for key in ("gold","potion","stone","wood","berry","twig"):
        const(key,item(key))
    write("Item","items",[[text(o["label"]),min(65535,int(o.get("cap",99))),int(c["starting"].get(key,0))]
                          for key,o in c["items"].items()])
    costs=[]
    recipes=[]
    for recipe in c["recipes"].values():
        cost=recipe["cost"]
        out=recipe["out"]
        if out=="espada":
            out="sword"
        recipes.append([text(recipe["id"].replace("_"," ")),text(recipe["station"]),item(out),int(recipe.get("count",1)),len(costs),len(cost)])
        costs.extend([item(k),int(n)] for k,n in cost.items())
    write("Cost","costs",costs)
    write("Recipe","recipes",recipes)
    rewards,quests,visits=[],[],[]
    for key in c["order"]:
        q=c["quests"][key]
        objective=q["objective"]
        r=q["rewards"]
        req=q.get("requires")
        prize=r.get("items",[])
        target=objective["target"]
        visit=target.split() if objective["type"]=="visit" else []
        quests.append([text(q["title"]),text(q["npc"]),text(target),
                       *(text(" ".join(q.get("lines_"+s,[]))) for s in ["intro","progress","complete"]),
                       c["order"].index(req) if req else -1,["kill","collect","visit","craft","interact"].index(objective["type"]),
                       int(objective["count"]),item(target),int(r.get("gold",0)),int(r.get("xp",0)),len(rewards),len(prize),len(visits),len(visit)])
        for key in visit:
            pos=names[key]
            visits.append(point(pos[0],pos[2])+[int(objective.get("radius",10))])
        for string in prize:
            name,_,count=string.partition(":")
            rewards.append([item(name),int(count or 1)])
    write("Cost","prizes",rewards)
    write("Visit","visits",visits)
    write("Quest","quests",quests)
    enemies=list(c["enemies"])
    write("Enemy","types",[[text(d["title"]),int(d["hp"]),int(d["damage"]),round(100*d["chase"]),
                            round(100*d["range"]),round(30*d["cooldown"]),round(30*d["windup"]),round(d["aggro"])]
                           for d in c["enemies"].values()])
    rooms=["",*c["rooms"]]
    write("Point","entries",[point(p[0],p[2]) for p in [c["spawn"],*c["rooms"].values()]])
    marks=[]
    for key,p in c["places"].items():
        marks.append([*point(p[0],p[2]),text(c["landmarks"][key]["label"])])
    write("Mark","marks",marks)
    cells={}
    records=[]
    dialogs=[]
    for name,kind,x,z,yaw,scale,room,info,model in c["rows"]:
        if kind in ["room_roof","piece","ribbon","carillon"]:
            continue
        if kind not in KINDS:
            raise ValueError("Tipo sem adaptador "+kind)
        material=info.get("item",dict(pebble="stone",forage="berry",breakable="wood").get(kind,""))
        info_target=info.get("target")
        metadata=0
        if kind=="portal":
            metadata=0 if info_target=="main" else rooms.index(info_target)
        elif kind=="enemy":
            metadata=enemies.index(name)
        elif kind=="npc":
            script=info.get("props",{}).get("dialogue_id",name)
            if re.fullmatch(r"[\w-]+",script):
                path=source/"game/dialogues"/(script+".dialogue")
                if path.exists():
                    start=path.read_text().split("~ start")[-1].split("\n~")[0]
                    lines=[l for l in start.splitlines() if ": " in l and not l.startswith(("#","-","do "))]
                    if lines:
                        metadata=text(" ".join(lines))
        model=model or "marker"
        if kind=="prop" and model=="marker":
            continue
        cell=(rooms.index(room),math.floor(x/32),math.floor(z/32))
        count=int(info.get("amount",1))
        records.append((cell,[*point(x,z),round(-yaw*65536/math.tau)%65536,
                              max(1,round(scale*getattr(models[model],"scale",1)*256)),index[model]["id"],
                              KINDS.index(kind),item(material),count,int(info.get("gold",0)),int(info.get("xp",0)),
                              metadata,text(name) if kind!="prop" and kind!="tree" else 0]))
    records.sort(key=lambda row:row[0])
    for i,(key,row) in enumerate(records):
        cells.setdefault(key,[*key,i,0])[-1]+=1
    write("Sector","sectors",list(cells.values()))
    write("Entry","objects",[r for _,r in records])
    write("Segment","fences",[[round(v*8) for v in seg] for seg in c["fences"]])
    const("groundId",index["ground"]["id"])
    const("postId",index["post"]["id"])
    const("radius",c["border"]["radius"])
    for key,value in zip(("maxHp","stamina","startHour","power","baseXp","flasks"),c["stats"]):
        const(key,value)
    const("growth",round(c["progression"]["xp"]["growth"]*100))
    write("Glyph","font",glyphs())
    output.append("static const char words[]=\n"+data_literal(texts)+";")
    if len(records)>=65535 or len(items)>128 or len(quests)>48:
        raise ValueError("Vael excedeu a capacidade de persistência do APP1")
    (folder/"campaign.inc").write_text("\n".join(output))
    print(f"Vael · {len(c['cells'])} células · {len(records)} instâncias · {len(quests)} missões · {len(items)} itens · {len(recipes)} receitas")
