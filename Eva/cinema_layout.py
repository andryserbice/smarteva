"""Display roles for the two kiosks and mpv. Never reconfigure physical outputs."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

HOME = Path.home() / ".local/share/eva"
FILE = HOME / "cinema-layout.json"
NAME = re.compile(r"[A-Za-z0-9._-]{1,80}")
DEFAULT = dict(main="eDP-1", allowed=["DP-1"], controls="DP-1", button="auto",
               opacity=30, timeout=6, semantic=True)


def screens(items):
    result = []
    for output in sorted(items, key=lambda x: x.get("priority") or 99999):
        name = output.get("name")
        if (not output.get("connected") or not output.get("enabled")
                or output.get("replicationSource") or not isinstance(name, str)
                or not NAME.fullmatch(name) or name in {s["name"] for s in result}):
            continue
        scale = output.get("scale") or 1
        size = output["size"]
        width, height = (round(size[key]/scale) for key in ("width", "height"))
        if min(width, height)>0:
            screen=dict(name=name, width=width, height=height)
            pos=output.get("pos",{})
            if all(type(pos.get(axis)) is int for axis in ("x","y")):
                screen.update(x=pos["x"],y=pos["y"])
            result.append(screen)
    if not result:
        raise ValueError("No screen available")
    return result


def desktop(args, timeout=8):
    env = {k:v for k,v in os.environ.items() if k not in ("LD_LIBRARY_PATH","OCL_ICD_VENDORS")}
    return subprocess.run(args, check=True, timeout=timeout, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL).stdout


def discover():
    return screens(json.loads(desktop(["/usr/bin/kscreen-doctor","-j"], 3))["outputs"])


def validate(d, names=None):
    if (not isinstance(d,dict) or set(d)!=set(DEFAULT) or type(d["semantic"]) is not bool
            or d["button"] not in ("always","auto","hidden")
            or type(d["timeout"]) is not int or not 2<=d["timeout"]<=30
            or type(d["opacity"]) is not int or not 5<=d["opacity"]<=100
            or not isinstance(d["allowed"],list) or not isinstance(d["controls"],str)):
        raise ValueError
    enabled = [d["main"],*d["allowed"]]
    if (any(not isinstance(n,str) or not NAME.fullmatch(n) for n in enabled)
            or len(set(enabled))!=len(enabled) or (names is not None and not set(enabled)<=set(names))
            or d["controls"] not in (d["allowed"] or [""])):
        raise ValueError
    return d


def resolve(outputs, settings=None):
    names = [s["name"] for s in outputs]
    if settings is None:
        settings = DEFAULT
        if not {"eDP-1","DP-1"}<=set(names):
            settings = dict(DEFAULT, main=names[0], allowed=[], controls="", semantic=False)
    permitted = [s for s in settings["allowed"] if s in names]
    main = settings["main"] if settings["main"] in names else next(iter(permitted), names[0])
    allowed = [s for s in permitted if s!=main]
    controls = settings["controls"] if settings["controls"] in allowed else next(iter(allowed),"")
    width = outputs[names.index(main)]["width"]
    # Firefox ESR on Wayland enforces a 500 logical pixel minimum for a normal window.
    side = max(500, min(600, round(width*.275)))
    gaze=[-0.94,0.2]
    if controls:
        a,b=outputs[names.index(main)],outputs[names.index(controls)]
        dx=a.get("x",0)-b.get("x",0)+(a["width"]-b["width"])/2
        dy=a.get("y",0)-b.get("y",0)+(a["height"]-b["height"])/2
        distance=(dx*dx+dy*dy)**.5
        gaze=[round(dx*.92/distance,3),round(dy*.92/distance,3)] if distance else [0,-.92]
    return dict(settings, outputs=outputs, main=main, allowed=allowed, controls=controls,
                single=not controls, side=side, gaze=gaze)


def read():
    try:
        return validate(json.loads(FILE.read_bytes()))
    except (OSError,ValueError,TypeError):
        return None


def current():
    return resolve(discover(), read())


def save(settings):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    out=tempfile.NamedTemporaryFile(dir=FILE.parent,delete=False)
    path=Path(out.name)
    try:
        with out:
            out.write(json.dumps(settings).encode())
        os.replace(path,FILE)
    finally:
        path.unlink(missing_ok=True)


def apply():
    desktop([HOME/"eva-window","show"],4)
    desktop([HOME/"player-window","lower"],5)


def configure(settings):
    outputs=discover()
    validate(settings, [s["name"] for s in outputs])
    previous=read()
    save(settings)
    try:
        apply()
    except Exception:
        if previous is None:
            FILE.unlink(missing_ok=True)
        else:
            save(previous)
        apply()
        raise
    return resolve(outputs,settings)


if __name__=="__main__":
    # A maintenance terminal may be outside the graphical session.
    if not os.environ.get("WAYLAND_DISPLAY"):
        lines=desktop(["systemctl","--user","show-environment"],3).splitlines()
        for line in lines:
            if line.startswith(b"WAYLAND_DISPLAY="):
                os.environ["WAYLAND_DISPLAY"]=line.partition(b"=")[2].decode()
                break
        if not os.environ.get("WAYLAND_DISPLAY"):
            raise SystemExit("No Wayland session")
    d=current()
    print(d["main"],d["controls"] or d["main"],int(d["single"]),d["side"])
