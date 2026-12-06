import json, pathlib, sys, re, argparse, subprocess
ROOT=pathlib.Path(__file__).resolve().parents[1]
def read(path): return json.loads(path.read_text(encoding="utf-8"))
def validate(d, root=ROOT):
    errors=[]; warnings=[]
    def index(rows, name):
        out={}
        for x in rows:
            k=x.get("id")
            if not k or k in out: errors.append(f"{name}: missing or duplicate ID {k}")
            out[k]=x
        return out
    chars=index(d["characters"],"characters")
    eps=index(d["episodes"],"episodes")
    scenes=index([s for e in eps.values() for s in e["scenes"]],"scenes")
    cues=index(d["soundtrack"]["cues"],"cues")
    areas=index(d["areas"],"areas")
    expected=set("master-story novel screenplays episodes characters relationships timeline bible continuity visual-story soundtrack pitch brief".split())
    if set(areas)!=expected: errors.append("Production area registry differs from required 13 areas")
    for e in eps.values():
        for s in e["scenes"]:
            if not s["id"].startswith(e["id"]+"-S"): errors.append("Scene episode mismatch: "+s["id"])
            source,_,anchor=s["source"].partition("#")
            f=root/source
            if not f.is_file() or (anchor and not re.search(r'id=["\']'+re.escape(anchor)+r'["\']',f.read_text(encoding="utf-8"))): errors.append("Scene source missing: "+s["source"])
        for f in [e["outline"],e["script"]]:
            if f and not (root/f).is_file(): errors.append("Missing episode document: "+f)
    for c in chars.values():
        for s in c.get("sceneIds",[]):
            if s not in scenes or c["id"] not in scenes[s].get("characterIds",[]): errors.append(f"Broken character connection {c['id']} -> {s}")
        if not c.get("sceneIds"): warnings.append("Unassigned character: "+c["id"])
    for s in scenes.values():
        if not s.get("characterIds"): warnings.append("Scene lacks character assignments: "+s["id"])
        for k in s.get("characterIds",[]):
            if k not in chars or s["id"] not in chars[k].get("sceneIds",[]): errors.append("Broken reverse character connection: "+s["id"]+"/"+k)
        for k in s.get("cueIds",[]):
            if k not in cues or cues[k]["sceneId"]!=s["id"]: errors.append("Broken reverse soundtrack connection: "+s["id"]+"/"+k)
    for c in cues.values():
        s=scenes.get(c["sceneId"])
        if not s or c["id"] not in s.get("cueIds",[]) or c["episodeId"] not in eps or not c["sceneId"].startswith(c["episodeId"]+"-S"): errors.append("Broken cue connection: "+c["id"])
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}",c.get("videoId") or ""): errors.append("Missing or malformed video ID: "+c["id"])
    for a in areas.values():
        for f in a["files"]:
            if not (root/f).is_file(): errors.append("Missing area source: "+f)
    for g in d.get("identityReview",{}).get("groups",[]):
        for k in g["characterIds"]:
            if k not in chars: errors.append("Unknown identity member: "+k)
    for issue in d.get("reviewIssues",[]): warnings.append("Author review: "+str(issue))
    for conflict in d.get("conflicts",[]): warnings.append("Canon conflict: "+str(conflict))
    return errors,warnings
def impact(d, ids):
    chars={x["id"]:x for x in d["characters"]}
    scenes={x["id"]:x for e in d["episodes"] for x in e["scenes"]}
    cues={x["id"]:x for x in d["soundtrack"]["cues"]}
    eps={e["id"]:e for e in d["episodes"]}
    valid=set(chars)|set(scenes)|set(cues)|set(eps)
    unknown=set(ids)-valid
    if unknown: raise ValueError("Unknown IDs: "+", ".join(sorted(unknown)))
    people=set(ids)&set(chars)
    for g in d.get("identityReview",{}).get("groups",[]):
        if people.intersection(g["characterIds"]): people.update(g["characterIds"])
    affected=set(ids)&set(scenes)
    for k in people: affected.update(chars[k].get("sceneIds",[]))
    for k in set(ids)&set(cues): affected.add(cues[k]["sceneId"])
    for k in set(ids)&set(eps): affected.update(s["id"] for s in eps[k]["scenes"])
    return {"requestedIds":ids,"characterIds":sorted(people|{k for s in affected for k in scenes[s].get("characterIds",[])}),"sceneIds":sorted(affected),"cueIds":sorted({k for s in affected for k in scenes[s].get("cueIds",[])}),"episodeIds":sorted({s.rsplit("-S",1)[0] for s in affected}|(set(ids)&set(eps))),"areas":[{"id":a["id"],"files":a["files"],"status":"review required","reason":"Assess impact; do not assume creative prose automatically synchronized."} for a in d["areas"]]}
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--impact",nargs="+")
    parser.add_argument("--revision",type=pathlib.Path)
    parser.add_argument("--base")
    args=parser.parse_args()
    d=read(ROOT/"production-data/master.json")
    errors,warnings=validate(d)
    if args.impact: print(json.dumps(impact(d,args.impact),indent=2))
    if args.revision:
        rev=read(args.revision)
        expected={a["id"] for a in d["areas"]}
        entries=rev.get("areas",{})
        if set(entries)!=expected: errors.append("Revision must account for all 13 areas")
        if not rev.get("change") or not rev.get("approval"): errors.append("Revision requires change and approval reference")
        if not rev.get("recordIds"): errors.append("Revision requires affected record IDs")
        else:
            try: impact(d,rev["recordIds"])
            except ValueError as ex: errors.append(str(ex))
        for k,v in entries.items():
            if v.get("status") not in ("changed","unaffected","blocked") or not v.get("reason"): errors.append("Invalid disposition: "+k)
            if v.get("status")=="changed" and not v.get("files"): errors.append("Changed area lacks files: "+k)
            for f in v.get("files",[]):
                if not (ROOT/f).is_file(): errors.append("Revision references missing file: "+f)
            if v.get("status")=="blocked": errors.append("Unresolved revision blocker: "+k)
    if args.base:
        rel=ROOT.relative_to(pathlib.Path.cwd()).as_posix()
        old=json.loads(subprocess.check_output(["git","show",args.base+":"+rel+"/production-data/master.json"],text=True))
        for key in ("characters","episodes"):
            removed={x["id"] for x in old[key]}-{x["id"] for x in d[key]}
            if removed: errors.append("Permanent IDs removed: "+str(sorted(removed)))
        removed={s["id"] for e in old["episodes"] for s in e["scenes"]}-{s["id"] for e in d["episodes"] for s in e["scenes"]}
        if removed: errors.append("Permanent scene IDs removed: "+str(sorted(removed)))
        removed={x["id"] for x in old.get("soundtrack",{}).get("cues",[])}-{x["id"] for x in d["soundtrack"]["cues"]}
        if removed: errors.append("Permanent cue IDs removed: "+str(sorted(removed)))
    for w in warnings: print("REVIEW:",w)
    for e in errors: print("ERROR:",e,file=sys.stderr)
    print(f"Validation: {len(errors)} errors, {len(warnings)} review warnings")
    return bool(errors)
if __name__=="__main__": sys.exit(main())
