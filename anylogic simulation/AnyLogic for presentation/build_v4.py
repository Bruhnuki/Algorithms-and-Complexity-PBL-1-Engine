"""Builds FixItWithScrum-UserJourney-v4.alp: the REAL flowchart of the Main model (Process Modeling Library blocks) is cloned
into a new agent type UserJourney and runs as the simulation engine. The tiles, charts, metrics table and control window follow it.

Main, Student and Experiments 1-3 stay byte for byte as they are. Run: python build_v4.py
"""
import json, os, re
from PIL import Image
import build_v3 as B
import engine_java as E
import ui_java as U
import ui_java4 as U4

HERE = B.HERE
SRC = B.SRC
OUT = os.path.join(HERE, "FixItWithScrum-UserJourney-v4.alp")
B.OFF = 262
B.CH = 1262
for _t in B.TIERS:
    _t["y0"] = 62
FLOW_DY, POOL_DY = 290, 530          # Main coordinates -> canvas (flowchart band starts at about y = 545)
nid, cd = B.nid, B.cd

MAIN_PARAMS = ["user_arrival_rate", "authWorkers", "llmSlots", "numSandboxWorkers", "budgetedContext", "baseTurns", "lazyExtraTurns",
               "passProbLazy", "passProbPerfectionist", "loginSuccessProb", "patienceSeconds", "sandboxPatience", "warmupSeconds"]
NEW_PARAMS = [("population", "int", "60", 100), ("runLength", "double", "86400", 172800)]


def make_assets_v4():
    from PIL import ImageDraw
    files = []
    A = {"pages": {}, "rips": {}, "cur": {}}
    raw = {int(os.path.basename(f).split("_")[1][:3]): f for f in __import__("glob").glob(os.path.join(B.RAW, "p*.png"))}
    bases = [B.base_screen(n, raw) for n in U.SCREENS]
    cur0 = Image.new("RGBA", (16, 24), (0, 0, 0, 0))
    ImageDraw.Draw(cur0).polygon([(1, 1), (1, 19), (5, 15), (8, 22), (11, 21), (8, 14), (14, 14)], fill=(255, 255, 255, 255), outline=(0, 0, 0, 255))
    for t in B.TIERS:
        n = t["n"]
        foot = 27 if n == 1 else 1
        tw, th_, hd = t["w"], t["h"], t["hdr"]
        pages = []
        for i, im in enumerate(bases):
            tile = Image.new("RGB", (tw, hd + th_ + foot), (255, 255, 255))
            d = ImageDraw.Draw(tile)
            d.rectangle((0, 0, tw - 1, hd - 1), fill=(233, 237, 242))
            q = max(3, hd // 4)
            d.line((tw - 3 * q - 2, q, tw - 2 * q, 3 * q), fill=(120, 132, 150), width=1 if n > 2 else 2)
            d.line((tw - 2 * q, q, tw - 3 * q - 2, 3 * q), fill=(120, 132, 150), width=1 if n > 2 else 2)
            tile.paste(im.resize((tw, th_), Image.LANCZOS), (0, hd))
            d.rectangle((0, 0, tw - 1, hd + th_ + foot - 1), outline=B.LINE)
            fn = f"fy{n}_s{i:02d}.png"
            tile.save(os.path.join(HERE, fn), optimize=True)
            pages.append(fn)
        A["pages"][n] = pages
        files += pages
        cn = f"fx{n}_cur.png"
        cur0.resize(t["cur"], Image.LANCZOS).save(os.path.join(HERE, cn)); files.append(cn); A["cur"][n] = cn
        rips = []
        for k in range(5):
            im = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
            if k:
                r = 3 + k * 3.5
                ImageDraw.Draw(im).ellipse((20 - r, 20 - r, 20 + r, 20 + r), outline=(37, 99, 235, 255), width=3)
            rn = f"fx{n}_rip{k}.png"
            im.resize((t["rip"], t["rip"]), Image.LANCZOS).save(os.path.join(HERE, rn)); rips.append(rn)
        A["rips"][n] = rips
        files += rips
    b = Image.new("RGBA", (130, 28), (0, 0, 0, 0))
    dd = ImageDraw.Draw(b)
    dd.rounded_rectangle((0, 0, 129, 27), 5, fill=(30, 41, 59, 255))
    dd.text((65, 14), "Controls window", font=B.pil_font(13, True), fill=(255, 255, 255, 255), anchor="mm")
    b.save(os.path.join(HERE, "fxb_controls.png")); files.append("fxb_controls.png")
    return files, A


def view_java_v4():
    out = []
    for t in B.TIERS:
        n = t["n"]
        for i in range(t["cap"]):
            v = f"(tier == {n} && {i} < tileCount)"
            line = f"p{n}_{i}.setVisible({v}); " + ("" if n == 4 else f"h{n}_{i}.setVisible({v}); ") + f"c{n}_{i}.setVisible({v}); r{n}_{i}.setVisible({v});"
            if n == 1:
                line += f" s1_{i}.setVisible({v});"
            out.append(line)
    out.append("for (int k = 0; k < 100; k++) { tSlot[k] = -1; tId[k] = 0; tHold[k] = 0; tShown[k] = %IDLE%; tMode[k] = 0; tRip[k] = 0; }")
    out.append("return true;")
    return chr(10).join(out)


def block_re(name):
    return re.compile(r"<EmbeddedObject>\s*<Id>\d+</Id>\s*<Name><!\[CDATA\[" + re.escape(name) + r"\]\]></Name>.*?</EmbeddedObject>", re.S)


def edit_param(blk, pname, extra=None, value=None, unit_value=False):
    """append code to a block parameter (keeps what the Main model already has) or set it when empty"""
    pat = re.compile(r"(<Parameter>\s*<Name><!\[CDATA\[" + pname + r"\]\]></Name>)(\s*<Value Class=\"CodeValue\">\s*<Code><!\[CDATA\[)?(.*?)(\]\]></Code>\s*</Value>)?(\s*</Parameter>)", re.S)
    m = pat.search(blk)
    assert m, pname
    if m.group(2):                                    # has code already
        old = m.group(3)
        new = old + extra if extra else old
        rep = m.group(1) + m.group(2) + new + m.group(4) + m.group(5)
    else:                                             # empty placeholder
        code = value if value is not None else extra
        rep = m.group(1) + '\n\t\t\t\t\t\t\t<Value Class="CodeValue">\n\t\t\t\t\t\t\t\t<Code><![CDATA[' + code + ']]></Code>\n\t\t\t\t\t\t\t</Value>' + "\n\t\t\t\t\t\t</Parameter>"
    return blk[:m.start()] + rep + blk[m.end():]


def clone_main(s):
    m = re.search(r"\t\t<!--   =========   Active Object Class   ========  -->\n\t\t<ActiveObjectClass>\n\t\t\t<Id>1794036250515</Id>.*?\n\t\t</ActiveObjectClass>\n", s, re.S)
    c = m.group(0)
    # 1. fresh ids and the new class name
    old_ids = sorted(set(re.findall(r"<Id>(\d{10,})</Id>", c)))
    idmap = {o: str(nid()) for o in old_ids}
    c = re.sub(r"\b(\d{10,})\b", lambda x: idmap.get(x.group(1), x.group(1)), c)
    cls_id = idmap["1794036250515"]
    c = c.replace("<Name><![CDATA[Main]]></Name>", "<Name><![CDATA[UserJourney]]></Name>", 1)
    c = c.replace("<ClassName><![CDATA[Main]]></ClassName>", "<ClassName><![CDATA[UserJourney]]></ClassName>")
    # 2. hide the design-time icons (variables, events, functions, statistics) so only the flowchart stays visible
    for sec in ("Variables", "Events", "Functions", "AnalysisData"):
        a = c.index(f"<{sec}>")
        b = c.index(f"</{sec}>", a)
        c = c[:a] + c[a:b].replace("<PresentationFlag>true</PresentationFlag>", "<PresentationFlag>false</PresentationFlag>") + c[b:]
    # 3. hooks: record which block every student is in (existing code of the blocks is kept, hooks are appended)
    for name, code in U4.HOOKS.items():
        mm = block_re(name).search(c)
        assert mm, name
        c = c[:mm.start()] + edit_param(mm.group(0), "onEnter", extra=code) + c[mm.end():]
    mm = block_re("studentSource").search(c)
    blk = edit_param(mm.group(0), "onExit", extra=U4.SOURCE_ONEXIT)
    blk = edit_param(blk, "limitArrivals", value="population > 0")
    blk = edit_param(blk, "maxArrivals", value="population")
    c = c[:mm.start()] + blk + c[mm.end():]
    # 4. the warm-up reset only belongs to the paper's continuous 24 h run (population = 0)
    a = c.index("<Action><![CDATA[nArrived = 0; nCompleted = 0;")
    c = c[:a] + "<Action><![CDATA[if (population <= 0) {\n" + c[a + len("<Action><![CDATA["):]
    b = c.index("statUtilAuth.reset();\n]]></Action>", a)
    c = c[:b] + "statUtilAuth.reset();\n}\n]]></Action>" + c[b + len("statUtilAuth.reset();\n]]></Action>"):]
    # 5. move the flowchart (and its pools) below the student tabs
    pos = re.compile(r"(<Name><!\[CDATA\[([^\]]*)\]\]></Name>\s*<X>)([-\d.]+)(</X><Y>)([-\d.]+)(</Y>)")

    def shifter(pools):
        def f(mt):
            dy = POOL_DY if (pools and mt.group(2) in ("authPool", "llmPool", "sandboxPool")) else FLOW_DY
            return mt.group(1) + mt.group(3) + mt.group(4) + str(float(mt.group(5)) + dy).rstrip("0").rstrip(".") + mt.group(6)
        return f
    for sec, pools in (("EmbeddedObjects", True), ("Connectors", False)):
        a = c.index(f"<{sec}>")
        b = c.index(f"</{sec}>", a)
        c = c[:a] + pos.sub(shifter(pools), c[a:b]) + c[b:]
    return c, cls_id


def presentation():
    dark, mut = B.argb(*B.INK), B.argb(*B.MUTED)
    amber, red, green = "new java.awt.Color(180, 83, 9)", "new java.awt.Color(190, 40, 40)", "new java.awt.Color(21, 128, 61)"
    OFF = B.OFF
    pres = ""
    pres += B.text_shape("title", 16, 8, '"Fix it with Scrum: transactional core simulation"', 16, dark, bold=True)
    pres += B.text_shape("hdrTopT", 16, 30, "hdrTop", 11, dark)
    pres += B.text_shape("hdrSubT", 16, 45, "hdrSub", 9, mut)
    pres += B.image_shape("btnCtl", 1366, 12, 130, 28, ["fxb_controls.png"], None, "openControls();")
    colr = lambda i: f"tCol[{i}] == 3 ? {red} : (tCol[{i}] == 1 ? {amber} : (tCol[{i}] == 2 ? {green} : new java.awt.Color(51, 65, 85)))"
    for t in B.TIERS:
        n = t["n"]
        for i in range(t["cap"]):
            x, y = B.tile_xy(t, i)
            pres += B.image_shape(f"p{n}_{i}", x, y, t["w"], t["hdr"] + t["h"] + (27 if n == 1 else 1), A["pages"][n], f"tShown[{i}]")
            if n == 1:
                pres += B.text_shape(f"h1_{i}", x + 6, y + 3, f"tHdr[{i}]", t["hs"], dark, bold=True)
                pres += B.text_shape(f"s1_{i}", x + 6, y + t["hdr"] + t["h"] + 6, f"tStat[{i}]", 9, dark, color_code=colr(i))
            elif n < 4:                                    # the 84 px tabs are too small for text, so no text shape is created for them
                pres += B.text_shape(f"h{n}_{i}", x + 3, y + 1, f"tHdrS[{i}]", t["hs"], dark, bold=True, color_code=colr(i))
            pres += B.image_shape(f"r{n}_{i}", -3000, -3000, t["rip"], t["rip"], A["rips"][n], f"tRip[{i}]")
            pres += B.image_shape(f"c{n}_{i}", -3000, -3000, t["cur"][0], t["cur"][1], [A["cur"][n]])
    pres += B.text_shape("flowLbl", 16, 538, '"PROCESS FLOW: the blocks of the Main model, running live (the number under a block is how many students are in it)"', 9, mut, bold=True)
    pres += B.text_shape("secRes", 16, 553 + OFF, '"RESULTS (paper metrics)"', 9, mut, bold=True)
    pres += B.text_shape("colNow", 300, 553 + OFF, '"This run"', 9, mut, bold=True)
    pres += B.text_shape("colPap", 392, 553 + OFF, '"Paper"', 9, mut, bold=True)
    labels = ["M1  Turn response (s)", "M2  Session time (min)", "M3  Throughput (students/h)", "M4  LLM pool utilization (%)",
              "M5  Sandbox utilization (%)", "M6  Average LLM queue", "M7  Maximum LLM queue", "M8  Wait for an LLM slot (s)",
              "M9  Wait for a sandbox worker (s)", "M10 Students who left", "M11 Abandonment (%)", "     Auth pool utilization (%)",
              "     Login retries", "     Resubmissions after failed tests"]
    for i, l in enumerate(labels):
        y = 582 + OFF + i * 21
        pres += B.text_shape(f"ml{i}", 16, y, f'"{l}"', 10, dark)
        pres += B.text_shape(f"mn{i}", 300, y, f"mNow[{i}]", 10, dark, bold=True)
        pres += B.text_shape(f"mr{i}", 392, y, f"mRef[{i}]", 10, mut)
    pres += B.text_shape("fxh", 16, 884 + OFF, '"CAPACITY CHECK (paper utilization law)"', 9, mut, bold=True)
    for j in range(3):
        pres += B.text_shape(f"fx{j}", 16, 902 + OFF + j * 17, f"fx[{j}]", 9, dark)
    pres += B.text_shape("fx3", 16, 958 + OFF, "fx[3]", 9, B.argb(21, 128, 61), bold=True)
    cx0, cx1, cw = 492, 998, 500
    c1 = (21, 128, 61); c2 = (37, 99, 235); c3 = (220, 38, 38); c4 = (234, 88, 12); c5 = (126, 34, 206)
    pres += B.text_shape("ct1", cx0, 540 + OFF, '"POOL UTILIZATION (% busy)"', 9, mut, bold=True)
    pres += B.time_plot("plUtil", cx0, 556 + OFF, cw, 210, [("Auth", "uW[0]", B.argb(*B.MUTED)), ("LLM pool", "uW[1]", B.argb(*c2)), ("Sandbox", "uW[2]", B.argb(*c3))])
    pres += B.text_shape("ct2", cx1, 540 + OFF, '"STUDENTS WAITING IN QUEUE"', 9, mut, bold=True)
    pres += B.time_plot("plQueue", cx1, 556 + OFF, cw, 210, [("LLM queue", "nWaitLLM", B.argb(*c2)), ("Sandbox queue", "nWaitSbx", B.argb(*c3))])
    pres += B.text_shape("ct3", cx0, 774 + OFF, '"MEAN TURN RESPONSE AND WAITS (s)"', 9, mut, bold=True)
    pres += B.time_plot("plResp", cx0, 790 + OFF, cw, 200, [("Turn response", "mv[0]", B.argb(*c1)), ("LLM wait", "mv[7]", B.argb(*c4)), ("Sandbox wait", "mv[8]", B.argb(*c5))])
    pres += B.text_shape("ct4", cx1, 774 + OFF, '"STUDENTS BY ACTIVITY RIGHT NOW"', 9, mut, bold=True)
    pres += B.bar_chart("barAct", cx1, 790 + OFF, cw, 200, [
        ("Login", "actCnt[1]", B.argb(148, 163, 184)), ("Thinking", "actCnt[2]", B.argb(100, 116, 139)),
        ("LLM queue", "actCnt[3]", B.argb(251, 146, 60)), ("LLM call", "actCnt[4]", B.argb(*c2)),
        ("Sbx queue", "actCnt[5]", B.argb(250, 204, 21)), ("Sbx run", "actCnt[6]", B.argb(*c3)),
        ("Revising", "actCnt[7]", B.argb(*c5)), ("Scoring", "actCnt[8]", B.argb(*c1)), ("Left", "actCnt[9]", B.argb(127, 29, 29))])
    assert pres.count("<Code><![CDATA[30]]></Code>") >= 4
    return pres.replace("<Code><![CDATA[30]]></Code>", "<Code><![CDATA[60]]></Code>")


def main():
    global A
    files, A = make_assets_v4()
    s = open(SRC, encoding="utf-8").read()
    clone, cls_id = clone_main(s)

    allv = U4.VARS + [v for v in U.TILE_VARS if v[0] not in ("blkTxt", "blkCol", "poolTxt")]
    vx = "".join(B.var(n, t, v, 15 + 190 * (i // 16), 700 + 22 * (i % 16)) for i, (n, t, v) in enumerate(allv))
    vx += "".join(B.var(n, t, v, 15, 1000, static=True) for n, t, v in U.STATIC_VARS)
    px = "".join(B.param(n, t, d, 15 + 200 * i, 1100, mx) for i, (n, t, d, mx) in enumerate(NEW_PARAMS))

    tok = B.tokens()
    tok["%PLACE%"] = B.place_java()
    funcs = dict(U4.FN)
    funcs["applyView"] = ("boolean", view_java_v4())
    funcs["openControls"] = U4.FN["openControls"]
    fx = ""
    final = {}
    for i, (n, (rt, body)) in enumerate(funcs.items()):
        body = body.replace("%MAXA%", str(U4.MAXA))
        for a, b in tok.items():
            body = body.replace(a, str(b))
        final[n] = [rt, body]
        fx += B.func(n, rt, body, 215 + 190 * (i // 16), 700 + 22 * (i % 16))
    ev = B.event_once("eTick", "tick();", 0.05)

    clone = clone.replace("\t\t\t</Variables>", vx + px + "\t\t\t</Variables>", 1)
    clone = clone.replace("\t\t\t</Events>", ev + "\t\t\t</Events>", 1)
    clone = clone.replace("\t\t\t</Functions>", fx + "\t\t\t</Functions>", 1)
    pm = re.compile(r"(<LevelVisibility>DIM_NON_CURRENT</LevelVisibility>\s*)<Presentation>.*?</Presentation>(\s*</Level>)", re.S)
    mm = pm.search(clone)
    assert mm
    clone = clone[:mm.start()] + mm.group(1) + "<Presentation>\n" + presentation() + "\t\t\t</Presentation>" + mm.group(2) + clone[mm.end():]

    em = re.search(r"\t\t<SimulationExperiment ActiveObjectClassId=\"1794036250515\">.*?</SimulationExperiment>\n", s, re.S)
    exp = em.group(0)
    names = MAIN_PARAMS + [n for n, *_ in NEW_PARAMS]
    plist = "".join(f"\t\t\t\t<Parameter>\n\t\t\t\t\t<ParameterName><![CDATA[{n}]]></ParameterName>\n\t\t\t\t</Parameter>\n" for n in names)
    exp = re.sub(r"<Parameters>.*?</Parameters>", lambda _: "<Parameters>\n" + plist + "\t\t\t</Parameters>", exp, flags=re.S)
    exp = exp.replace('ActiveObjectClassId="1794036250515"', f'ActiveObjectClassId="{cls_id}"')
    exp = exp.replace("1794036250521", str(nid())).replace("1794036250523", str(nid()))
    exp = exp.replace("Exp1_Baseline", "Exp4_UserJourney")
    exp = exp.replace("FixItWithScrum : Simulation", "Fix it with Scrum: students in the transactional core")
    exp = exp.replace("<![CDATA[FixItWithScrum]]>", "<![CDATA[ ]]>")
    exp = exp.replace("<X>50</X><Y>30</Y>", "<X>1480</X><Y>1250</Y>").replace("<Size>24</Size>", "<Size>4</Size>")
    exp = exp.replace("<FinalTime><![CDATA[86400.0]]></FinalTime>", "<FinalTime><![CDATA[1000000.0]]></FinalTime>")
    exp = exp.replace("<FinalDate><![CDATA[1794096000000]]></FinalDate>", "<FinalDate><![CDATA[1795009600000]]></FinalDate>")

    res = "\t<ModelResources>\n" + "".join(f"""\t\t<Resource>
\t\t\t<Id>{nid()}</Id>
\t\t\t<Path>{cd(f)}</Path>
\t\t\t<ReferencedFromUserCode>false</ReferencedFromUserCode>
\t\t\t<Location>FILE_SYSTEM</Location>
\t\t</Resource>
""" for f in files) + "\t</ModelResources>\n"

    s = s.replace("\t</ActiveObjectClasses>\n", clone + "\t</ActiveObjectClasses>\n", 1)
    s = s.replace("\t</Experiments>\n", exp + "\t</Experiments>\n" + res, 1)
    s = s.replace("<Name><![CDATA[FixItWithScrum-new]]></Name>", "<Name><![CDATA[FixItWithScrum-UserJourney-v4]]></Name>", 1)
    open(OUT, "w", encoding="utf-8", newline="\n").write(s)
    json.dump({"tiers": B.TIERS, "functions": final, "vars": [(n, t, v) for n, t, v in allv + U.STATIC_VARS],
               "params": [(n, t, d, mx) for n, t, d, mx in NEW_PARAMS]}, open(os.path.join(HERE, "ui", "v4_code.json"), "w"))
    print("wrote", OUT, len(s), "bytes;", len(files), "image files")


if __name__ == "__main__":
    main()
