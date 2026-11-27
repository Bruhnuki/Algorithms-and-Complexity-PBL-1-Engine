"""Builds FixItWithScrum-UserJourney-v3.alp from backup/original-before-ui.alp.

Adds agent type UserJourney (paper-faithful discrete-event engine from engine_java.py, spotlight tiles built from real
screenshots, charts, Swing control window) and experiment Exp4_UserJourney. Main, Student and Exp1-3 are unchanged.
Run: python build_v3.py
"""
import glob, json, os, re, shutil
from PIL import Image, ImageDraw, ImageFont
import engine_java as E
import ui_java as U

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "backup", "original-before-ui.alp")
OUT = os.path.join(HERE, "FixItWithScrum-UserJourney-v3.alp")
RAW = os.path.join(HERE, "ui", "raw")
PKG = "fixitwithscrum"
OFF = 196
CW, CH = 1500, 1198
TW, TH, HDR = 290, 191, 20
K = TW / 900.0
COLX = [5 + c * 298 for c in range(5)]
ROWY = [62, 298]
SCR_NUM = {"landing": 1, "login": 15, "loginerr": 17, "herb": 19, "team": 24, "project": 26, "newrun": 53, "quiz": 57,
           "chat": 59, "chatreply": 60, "github": 67, "code": 79, "passed": 80, "helpreq": 85, "endday": 84, "grade": 97}

SW, SH, SHDR = 120, 79, 12
SPX, SPY, SX0, SY0 = 124, 95, 6, 62        # compact grid: 12 columns x 5 rows
KS = SW / 900.0
INK = (30, 41, 59); MUTED = (100, 116, 139); LINE = (214, 220, 228); BGC = (243, 245, 247)
FONT = "Segoe UI"


def argb(r, g, b):
    return ((255 << 24) | (r << 16) | (g << 8) | b) - (1 << 32)


def pil_font(size, bold=False):
    for p in ((r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf"),
              (r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf")):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


TIERS = [
    dict(n=1, cap=10, cols=5, w=290, h=191, hdr=20, px=298, py=236, x0=5, y0=62 + OFF, cur=(16, 24), rip=40, hs=8),
    dict(n=2, cap=24, cols=8, w=180, h=118, hdr=14, px=186, py=138, x0=6, y0=62 + OFF, cur=(12, 18), rip=30, hs=8),
    dict(n=3, cap=60, cols=12, w=120, h=79, hdr=12, px=124, py=95, x0=6, y0=62 + OFF, cur=(9, 14), rip=22, hs=7),
    dict(n=4, cap=100, cols=17, w=84, h=55, hdr=10, px=87, py=72, x0=6, y0=62 + OFF, cur=(7, 11), rip=16, hs=6),
]


def base_screen(name, raw):
    if name.startswith("chattype") or name == "chatwait":
        im = Image.open(raw[SCR_NUM["chat"]]).convert("RGB")
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((330, 440, 800, 500), 30, fill=(15, 23, 42), outline=(56, 189, 248), width=3)
        if name == "chatwait":
            d.text((565, 470), "Waiting for a free LLM slot...", font=pil_font(26, True), fill=(255, 255, 255), anchor="mm")
        else:
            k = int(name[-1])
            d.text((510, 470), "The AI team is typing", font=pil_font(26, True), fill=(255, 255, 255), anchor="mm")
            for j in range(3):
                col = (56, 189, 248) if j <= k else (90, 100, 120)
                d.ellipse((690 + j * 30, 460, 706 + j * 30, 476), fill=col)
        return im
    if name in SCR_NUM:
        return Image.open(raw[SCR_NUM[name]]).convert("RGB")
    lines = ("Tab closed", "session ended") if name == "closed" else ("No student here", "waiting for the next arrival")
    im = Image.new("RGB", (900, 593), (236, 239, 243))
    d = ImageDraw.Draw(im)
    d.text((450, 270), lines[0], font=pil_font(54, True), fill=(71, 85, 105), anchor="mm")
    d.text((450, 335), lines[1], font=pil_font(30), fill=(120, 132, 150), anchor="mm")
    return im


def make_assets():
    files = []
    A = {"pages": {}, "rips": {}, "cur": {}}
    raw = {int(os.path.basename(f).split("_")[1][:3]): f for f in glob.glob(os.path.join(RAW, "p*.png"))}
    bases = [base_screen(n, raw) for n in U.SCREENS]
    cur0 = Image.new("RGBA", (16, 24), (0, 0, 0, 0))
    ImageDraw.Draw(cur0).polygon([(1, 1), (1, 19), (5, 15), (8, 22), (11, 21), (8, 14), (14, 14)], fill=(255, 255, 255, 255), outline=(0, 0, 0, 255))
    for t in TIERS:
        n = t["n"]
        pages = []
        for i, im in enumerate(bases):
            fn = f"fx{n}_s{i:02d}.png"
            im.resize((t["w"], t["h"]), Image.LANCZOS).save(os.path.join(HERE, fn), optimize=True)
            pages.append(fn)
        A["pages"][n] = pages
        files += pages
        bg = Image.new("RGB", (CW, CH), BGC)
        d = ImageDraw.Draw(bg)
        foot = 27 if n == 1 else 1
        for i in range(t["cap"]):
            c, r = i % t["cols"], i // t["cols"]
            x, y = t["x0"] + c * t["px"], t["y0"] + r * t["py"]
            d.rectangle((x - 1, y - 1, x + t["w"], y + t["hdr"] + t["h"] + foot), fill=(255, 255, 255), outline=LINE)
            d.rectangle((x, y, x + t["w"] - 1, y + t["hdr"] - 1), fill=(233, 237, 242))
            q = max(3, t["hdr"] // 4)
            d.line((x + t["w"] - 3 * q - 2, y + q, x + t["w"] - 2 * q, y + 3 * q), fill=(120, 132, 150), width=1 if n > 2 else 2)
            d.line((x + t["w"] - 2 * q, y + q, x + t["w"] - 3 * q - 2, y + 3 * q), fill=(120, 132, 150), width=1 if n > 2 else 2)
        d.rounded_rectangle((8, 548 + OFF, 480, 990 + OFF), 6, fill=(255, 255, 255), outline=LINE)
        d.line((16, 574 + OFF, 472, 574 + OFF), fill=LINE)
        fnb = f"fxb_bg{n}.png"
        bg.save(os.path.join(HERE, fnb)); files.append(fnb)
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
    dd.text((65, 14), "Controls window", font=pil_font(13, True), fill=(255, 255, 255, 255), anchor="mm")
    b.save(os.path.join(HERE, "fxb_controls.png")); files.append("fxb_controls.png")
    return files, A


# ---- XML helpers -------------------------------------------------------------------------------------
_next = [1797000000000]


def nid():
    _next[0] += 1
    return _next[0]


def cd(s):
    assert "]]>" not in s, s[:80]
    return f"<![CDATA[{s}]]>"


def var(name, typ, init, x, y, static=False):
    return f"""				<Variable Class="PlainVariable">
					<Id>{nid()}</Id>
					<Name>{cd(name)}</Name>
					<X>{x}</X><Y>{y}</Y>
					<Label><X>10</X><Y>0</Y></Label>
					<PublicFlag>false</PublicFlag>
					<PresentationFlag>false</PresentationFlag>
					<ShowLabel>false</ShowLabel>
					<Properties SaveInSnapshot="true" Constant="false" AccessType="public" StaticVariable="{'true' if static else 'false'}">
						<Type>{cd(typ)}</Type>
						<InitialValue Class="CodeValue">
							<Code>{cd(init)}</Code>
						</InitialValue>
					</Properties>
				</Variable>
"""


def param(name, typ, default, x, y, mx):
    return f"""				<Variable Class="Parameter">
					<Id>{nid()}</Id>
					<Name>{cd(name)}</Name>
					<X>{x}</X><Y>{y}</Y>
					<Label><X>10</X><Y>0</Y></Label>
					<PublicFlag>false</PublicFlag>
					<PresentationFlag>false</PresentationFlag>
					<ShowLabel>false</ShowLabel>
					<Properties SaveInSnapshot="true" ModificatorType="STATIC">
						<Type>{cd(typ)}</Type>
						<UnitType>{cd("NONE")}</UnitType>
						<SdArray>false</SdArray>
						<DefaultValue Class="CodeValue">
							<Code>{cd(default)}</Code>
						</DefaultValue>
						<ParameterEditor>
							<Id>{nid()}</Id>
							<EditorContolType>{"CHECK_BOX" if typ == "boolean" else "TEXT_BOX"}</EditorContolType>
							<MinSliderValue>{cd("0")}</MinSliderValue>
							<MaxSliderValue>{cd(str(mx))}</MaxSliderValue>
							<DelimeterType>NO_DELIMETER</DelimeterType>
						</ParameterEditor>
					</Properties>
				</Variable>
"""


def func(name, rtype, body, x, y):
    return f"""				<Function AccessType="default" StaticFunction="false">
					<ReturnModificator>RETURNS_VALUE</ReturnModificator>
					<ReturnType>{cd(rtype)}</ReturnType>
					<Id>{nid()}</Id>
					<Name>{cd(name)}</Name>
					<X>{x}</X><Y>{y}</Y>
					<Label><X>10</X><Y>0</Y></Label>
					<PublicFlag>false</PublicFlag>
					<PresentationFlag>false</PresentationFlag>
					<ShowLabel>false</ShowLabel>
					<Body>{cd(body)}</Body>
				</Function>
"""


def text_shape(name, x, y, code, size=11, color=None, color_code=None, bold=False):
    color = argb(*INK) if color is None else color
    cc = f"\n\t\t\t\t\t<ColorCode>{cd(color_code)}</ColorCode>" if color_code else ""
    return f"""				<Text>
					<Id>{nid()}</Id>
					<Name>{cd(name)}</Name>
					<X>{x}</X><Y>{y}</Y>
					<Label><X>0</X><Y>-10</Y></Label>
					<PublicFlag>true</PublicFlag>
					<PresentationFlag>true</PresentationFlag>
					<ShowLabel>false</ShowLabel>
					<DrawMode>SHAPE_DRAW_2D</DrawMode>
					<EmbeddedIcon>false</EmbeddedIcon>
					<Z>0</Z>
					<Rotation>0.0</Rotation>
					<Color>{color}</Color>{cc}
					<Text>{cd(name)}</Text>
					<TextCode>{cd(code)}</TextCode>
					<Font>
						<Name>{FONT}</Name>
						<Size>{size}</Size>
						<Style>{1 if bold else 0}</Style>
					</Font>
					<Alignment>LEFT</Alignment>
				</Text>
"""


def image_shape(name, x, y, w, h, files, index_code=None, on_click=None):
    refs = "".join(f"""
						<ImageResourceReference>
							<PackageName>{cd(PKG)}</PackageName>
							<ClassName>{cd(f)}</ClassName>
						</ImageResourceReference>""" for f in files)
    ic = f"\n\t\t\t\t\t<ImageIndexCode>{cd(index_code)}</ImageIndexCode>" if index_code else ""
    oc = f"\n\t\t\t\t\t<OnClickCode>{cd(on_click)}</OnClickCode>" if on_click else ""
    return f"""				<Image>
					<Id>{nid()}</Id>
					<Name>{cd(name)}</Name>
					<X>{x}</X><Y>{y}</Y>
					<Label><X>0</X><Y>-10</Y></Label>
					<PublicFlag>true</PublicFlag>
					<PresentationFlag>true</PresentationFlag>
					<ShowLabel>false</ShowLabel>
					<DrawMode>SHAPE_DRAW_2D</DrawMode>
					<EmbeddedIcon>false</EmbeddedIcon>
					<Z>0</Z>
					<Width>{w}</Width>
					<Height>{h}</Height>
					<Rotation>0.0</Rotation>
					<ImageFiles>{refs}
					</ImageFiles>{ic}{oc}
					<OriginalSize>false</OriginalSize>
				</Image>
"""


def event_once(name, action, timeout):
    return f"""				<Event>
					<Id>{nid()}</Id>
					<Name>{cd(name)}</Name>
					<X>845</X><Y>55</Y>
					<Label><X>10</X><Y>0</Y></Label>
					<PublicFlag>false</PublicFlag>
					<PresentationFlag>false</PresentationFlag>
					<ShowLabel>false</ShowLabel>
					<Properties TriggerType="timeout" Mode="occuresOnce">
						<Timeout Class="CodeUnitValue">
							<Code>{cd(str(timeout))}</Code>
							<Unit Class="TimeUnits">{cd("SECOND")}</Unit>
						</Timeout>
						<Rate Class="CodeUnitValue">
							<Code>{cd("1")}</Code>
							<Unit Class="RateUnits">{cd("PER_SECOND")}</Unit>
						</Rate>
						<Id>{nid()}</Id>
						<OccurrenceAtTime>true</OccurrenceAtTime>
						<OccurrenceDate>1794124800000</OccurrenceDate>
						<OccurrenceTime Class="CodeUnitValue">
							<Code>{cd("0")}</Code>
							<Unit Class="TimeUnits">{cd("SECOND")}</Unit>
						</OccurrenceTime>
						<RecurrenceCode Class="CodeUnitValue">
							<Code>{cd("1")}</Code>
							<Unit Class="TimeUnits">{cd("SECOND")}</Unit>
						</RecurrenceCode>
						<Condition>{cd("false")}</Condition>
					</Properties>
					<Action>{cd(action)}</Action>
				</Event>
"""


def time_plot(name, x, y, w, h, items):
    di = ""
    for i, (title, expr, color) in enumerate(items):
        di += f"""					<DatasetExpression>
						<Title>{cd(title)}</Title>
					<Id>{nid()}</Id>
					<Expression>{cd("dataset" + (str(i) if i else ""))}</Expression>
					<Color>{color}</Color>
					<Expression2>{cd(expr)}</Expression2>
					<Expression2Flag>true</Expression2Flag>
						<PointStyle>NONE</PointStyle>
						<LineWidth>1.5</LineWidth>
					</DatasetExpression>
"""
    return f"""    			<TimePlot>
					<Id>{nid()}</Id>
					<Name>{cd(name)}</Name>
					<X>{x}</X><Y>{y}</Y>
					<Label><X>0</X><Y>-10</Y></Label>
					<PublicFlag>true</PublicFlag>
					<PresentationFlag>true</PresentationFlag>
					<ShowLabel>false</ShowLabel>
					<DrawMode>SHAPE_DRAW_2D3D</DrawMode>
					<AutoUpdate>true</AutoUpdate>
					<RecurrenceProperties>
						<Id>{nid()}</Id>
						<OccurrenceAtTime>true</OccurrenceAtTime>
						<OccurrenceDate>1794124800000</OccurrenceDate>
						<OccurrenceTime Class="CodeUnitValue">
							<Code>{cd("0")}</Code>
							<Unit Class="TimeUnits">{cd("SECOND")}</Unit>
						</OccurrenceTime>
						<RecurrenceCode Class="CodeUnitValue">
							<Code>{cd("30")}</Code>
							<Unit Class="TimeUnits">{cd("SECOND")}</Unit>
						</RecurrenceCode>
					</RecurrenceProperties>
					<EmbeddedIcon>false</EmbeddedIcon>
					<Width>{w}</Width>
					<Height>{h}</Height>
					<BackgroundColor/>
					<BorderColor/>
					<ChartArea>
						<XOffset>46</XOffset>
						<YOffset>10</YOffset>
						<Width>{w - 62}</Width>
						<Height>{h - 66}</Height>
						<BackgroundColor>-1</BackgroundColor>
						<BorderColor>-4144960</BorderColor>
						<GridColor>-2302756</GridColor>
					</ChartArea>
					<Legend>
						<Place>SOUTH</Place>
						<TextColor>-12566464</TextColor>
						<Size>34</Size>
					</Legend>
					<Labels>
						<HorLabelsPosition>DEFAULT</HorLabelsPosition>
						<VerLabelsPosition>DEFAULT</VerLabelsPosition>
						<TextColor>-12566464</TextColor>
					</Labels>
					<ShowLegend>true</ShowLegend>
					<TimeWindowsMovementType>MOVEMENT_WITH_TIME</TimeWindowsMovementType>
					<TimeWindowUnits>MODEL_TIME_UNIT</TimeWindowUnits>
					<VerScaleFromExpression>{cd("0")}</VerScaleFromExpression>
					<VerScaleToExpression>{cd("1")}</VerScaleToExpression>
					<VerScaleType>AUTO</VerScaleType>
					<DrawLine>true</DrawLine>
					<Interpolation>LINEAR</Interpolation>
{di}					<SamplesToKeep>200</SamplesToKeep>
					<TimeWindowExpression>{cd("7200")}</TimeWindowExpression>
					<FillAreaUnderLine>false</FillAreaUnderLine>
					<LabelFormat>MODEL_TIME_UNITS</LabelFormat>
    			</TimePlot>
"""


def bar_chart(name, x, y, w, h, items):
    di = "".join(f"""					<DataItem>
					<Id>{nid()}</Id>
					<Expression>{cd(e)}</Expression>
					<Color>{c}</Color>
						<Title>{cd(t)}</Title>
					</DataItem>
""" for t, e, c in items)
    return f"""    			<BarChart>
					<Id>{nid()}</Id>
					<Name>{cd(name)}</Name>
					<X>{x}</X><Y>{y}</Y>
					<Label><X>0</X><Y>-10</Y></Label>
					<PublicFlag>true</PublicFlag>
					<PresentationFlag>true</PresentationFlag>
					<ShowLabel>false</ShowLabel>
					<DrawMode>SHAPE_DRAW_2D3D</DrawMode>
					<AutoUpdate>true</AutoUpdate>
					<RecurrenceProperties>
						<Id>{nid()}</Id>
						<OccurrenceAtTime>true</OccurrenceAtTime>
						<OccurrenceDate>1794124800000</OccurrenceDate>
						<OccurrenceTime Class="CodeUnitValue">
							<Code>{cd("0")}</Code>
							<Unit Class="TimeUnits">{cd("SECOND")}</Unit>
						</OccurrenceTime>
						<RecurrenceCode Class="CodeUnitValue">
							<Code>{cd("30")}</Code>
							<Unit Class="TimeUnits">{cd("SECOND")}</Unit>
						</RecurrenceCode>
					</RecurrenceProperties>
					<EmbeddedIcon>false</EmbeddedIcon>
					<Width>{w}</Width>
					<Height>{h}</Height>
					<BackgroundColor/>
					<BorderColor/>
					<ChartArea>
						<XOffset>40</XOffset>
						<YOffset>10</YOffset>
						<Width>{w - 56}</Width>
						<Height>{h - 78}</Height>
						<BackgroundColor>-1</BackgroundColor>
						<BorderColor>-4144960</BorderColor>
						<GridColor>-2302756</GridColor>
					</ChartArea>
					<Legend>
						<Place>SOUTH</Place>
						<TextColor>-12566464</TextColor>
						<Size>52</Size>
					</Legend>
					<Labels>
						<HorLabelsPosition>DEFAULT</HorLabelsPosition>
						<VerLabelsPosition>DEFAULT</VerLabelsPosition>
						<TextColor>-12566464</TextColor>
					</Labels>
					<ShowLegend>true</ShowLegend>
{di}					<ScaleFromExpression>{cd("0")}</ScaleFromExpression>
					<ScaleToExpression>{cd("1")}</ScaleToExpression>
					<ScaleType>AUTO</ScaleType>
					<Bars>
						<Direction>UP</Direction>
						<RelativeWidth>0.8</RelativeWidth>
					</Bars>
    			</BarChart>
"""


# ---- process flowchart: AnyLogic Process Modeling Library look, positions taken from the Main model -------------
FLOW_X, FLOW_Y, FLOW_W, FLOW_H = 8, 56, 1130, 196          # panel on the canvas
SX, SY = 0.74, 0.65                                           # Main coordinates -> canvas scale
BS = 24                                                       # block size in pixels
BLUE, BLUE_D = (59, 108, 196), (28, 62, 140)
# (array index, name, kind, Main X, Main Y)
FLOW = [(0, "studentSource", "source", 65, 370), (1, "seizeAuth", "seize", 145, 360), (2, "loginAuth", "delay", 235, 360),
        (3, "releaseAuth", "release", 320, 360), (4, "checkLogin", "select", 400, 370), (5, "loginRetry", "delay", 320, 440),
        (6, "studentThink", "delay", 500, 360), (7, "buildContext", "delay", 590, 360), (8, "seizeLLM", "seize", 685, 360),
        (9, "llmCall", "delay", 775, 360), (10, "releaseLLM", "release", 865, 360), (11, "moreTurns", "select", 935, 370),
        (12, "sinkAbandonedLLM", "sink", 780, 290), (13, "seizeSandbox", "seize", 985, 415), (20, "sinkAbandonedSbx", "sink", 1065, 345),
        (14, "runTests", "delay", 1085, 415), (15, "releaseSandbox", "release", 1175, 415), (16, "checkTests", "select", 1265, 425),
        (17, "reviseSolution", "delay", 1315, 480), (18, "computeScore", "delay", 1355, 415), (19, "studentExit", "sink", 1455, 425)]


def flow_pos(X, Y):
    """block centre in canvas pixels"""
    return FLOW_X + 30 + (X - 30) * SX, FLOW_Y + 40 + (Y - 290) * SY


def make_flow():
    S2 = 2                                                    # supersampling
    im = Image.new("RGBA", (FLOW_W * S2, FLOW_H * S2), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, FLOW_W * S2 - 1, FLOW_H * S2 - 1), 8, fill=(255, 255, 255, 255), outline=(206, 213, 223, 255), width=2)
    for gx in range(10, FLOW_W, 10):                          # AnyLogic editor grid
        d.line((gx * S2, 4, gx * S2, FLOW_H * S2 - 4), fill=(236, 240, 246, 255), width=1)
    for gy in range(10, FLOW_H, 10):
        d.line((4, gy * S2, FLOW_W * S2 - 4, gy * S2), fill=(236, 240, 246, 255), width=1)
    pos = {}
    for idx, name, kind, X, Y in FLOW:
        cx, cy = flow_pos(X, Y)
        pos[name] = ((cx - FLOW_X) * S2, (cy - FLOW_Y) * S2)
    h = BS * S2 // 2
    ink = (20, 20, 20, 255)

    def L(n): return pos[n][0] - h - 4 * S2, pos[n][1]
    def R(n): return pos[n][0] + h + 4 * S2, pos[n][1]
    def T(n): return pos[n][0], pos[n][1] - h - 3 * S2
    def B(n): return pos[n][0], pos[n][1] + h + 3 * S2

    def line(pts, arrow=True):
        d.line(pts, fill=ink, width=S2 + 1, joint="curve")
        if arrow:
            (x1, y1), (x2, y2) = pts[-2], pts[-1]
            if abs(y1 - y2) < 1:
                g = 1 if x2 > x1 else -1
                d.polygon([(x2, y2), (x2 - 8 * S2 * g, y2 - 3.5 * S2), (x2 - 8 * S2 * g, y2 + 3.5 * S2)], fill=ink)
            else:
                g = 1 if y2 > y1 else -1
                d.polygon([(x2, y2), (x2 - 3.5 * S2, y2 - 8 * S2 * g), (x2 + 3.5 * S2, y2 - 8 * S2 * g)], fill=ink)

    chain1 = ["studentSource", "seizeAuth", "loginAuth", "releaseAuth", "checkLogin", "studentThink", "buildContext", "seizeLLM", "llmCall", "releaseLLM", "moreTurns"]
    for a_, b_ in zip(chain1, chain1[1:]):
        line([R(a_), L(b_)])
    chain2 = ["seizeSandbox", "runTests", "releaseSandbox", "checkTests", "computeScore", "studentExit"]
    for a_, b_ in zip(chain2, chain2[1:]):
        line([R(a_), L(b_)])
    # login failed -> loginRetry -> back to seizeAuth
    line([B("checkLogin"), (B("checkLogin")[0], pos["loginRetry"][1]), R("loginRetry")])
    line([L("loginRetry"), (pos["seizeAuth"][0], pos["loginRetry"][1]), B("seizeAuth")])
    # timeouts to the abandon sinks
    line([T("seizeLLM"), (pos["seizeLLM"][0], pos["sinkAbandonedLLM"][1]), L("sinkAbandonedLLM")])
    line([T("seizeSandbox"), (pos["seizeSandbox"][0], pos["sinkAbandonedSbx"][1]), L("sinkAbandonedSbx")])
    # more turns: loop back above the row to studentThink; done: down to seizeSandbox
    ytop = min(pos["studentThink"][1], pos["moreTurns"][1]) - 44 * S2
    line([T("moreTurns"), (pos["moreTurns"][0], ytop), (pos["studentThink"][0], ytop), T("studentThink")])
    line([R("moreTurns"), (pos["seizeSandbox"][0] - h - 12 * S2, pos["moreTurns"][1]), (pos["seizeSandbox"][0] - h - 12 * S2, pos["seizeSandbox"][1]), L("seizeSandbox")])
    # tests failed -> revise -> back to seizeSandbox
    line([B("checkTests"), (B("checkTests")[0], pos["reviseSolution"][1]), R("reviseSolution")])
    ylow = pos["reviseSolution"][1] + h + 14 * S2
    line([L("reviseSolution"), (pos["seizeSandbox"][0], pos["reviseSolution"][1]), B("seizeSandbox")])

    def glyph(kind, cx, cy):
        w = (255, 255, 255, 255)
        r = 6 * S2
        if kind == "delay":
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=w, width=S2)
            d.line((cx, cy, cx, cy - 4 * S2), fill=w, width=S2); d.line((cx, cy, cx + 3 * S2, cy + 1 * S2), fill=w, width=S2)
        elif kind == "seize":
            d.ellipse((cx - 2 * S2 - 5 * S2, cy - 6 * S2, cx + 2 * S2 - 5 * S2, cy - 2 * S2), fill=w)
            d.rectangle((cx - 7 * S2, cy - 1 * S2, cx - 2 * S2, cy + 5 * S2), fill=w)
            d.polygon([(cx + 1 * S2, cy - 4 * S2), (cx + 7 * S2, cy), (cx + 1 * S2, cy + 4 * S2)], fill=w)
        elif kind == "release":
            d.ellipse((cx + 3 * S2, cy - 6 * S2, cx + 7 * S2, cy - 2 * S2), fill=w)
            d.rectangle((cx + 2 * S2, cy - 1 * S2, cx + 7 * S2, cy + 5 * S2), fill=w)
            d.polygon([(cx - 1 * S2, cy - 4 * S2), (cx - 7 * S2, cy), (cx - 1 * S2, cy + 4 * S2)], fill=w)
        elif kind == "select":
            d.polygon([(cx, cy - 7 * S2), (cx + 7 * S2, cy), (cx, cy + 7 * S2), (cx - 7 * S2, cy)], outline=w, width=S2)
        elif kind == "source":
            d.polygon([(cx - 4 * S2, cy - 5 * S2), (cx + 5 * S2, cy), (cx - 4 * S2, cy + 5 * S2)], fill=w)
        elif kind == "sink":
            d.rectangle((cx - 4 * S2, cy - 4 * S2, cx + 4 * S2, cy + 4 * S2), fill=w)

    for idx, name, kind, X, Y in FLOW:
        cx, cy = pos[name]
        if kind in ("source", "sink"):
            d.ellipse((cx - h, cy - h, cx + h, cy + h), fill=BLUE, outline=BLUE_D, width=S2)
        else:
            d.rounded_rectangle((cx - h, cy - h, cx + h, cy + h), 4 * S2, fill=BLUE, outline=BLUE_D, width=S2)
        glyph(kind, cx, cy)
        # ports
        for px_, py_ in ((cx - h, cy), (cx + h, cy)):
            d.ellipse((px_ - 3.5 * S2, py_ - 3.5 * S2, px_ + 3.5 * S2, py_ + 3.5 * S2), fill=(150, 198, 245, 255), outline=BLUE_D, width=S2 - 1)
        for ox in (-2, 0, 2):
            for oy in (-2, 0, 2):
                d.text((cx + ox, cy - h - 4 * S2 + oy), name, font=pil_font(9 * S2), fill=(255, 255, 255, 255), anchor="ms")
        d.text((cx, cy - h - 4 * S2), name, font=pil_font(9 * S2), fill=(25, 25, 25, 255), anchor="ms")
    d.text((12 * S2, FLOW_H * S2 - 10 * S2), "PROCESS FLOW  (same blocks as the AnyLogic Main model)", font=pil_font(9 * S2, True), fill=(110, 122, 140, 255), anchor="ls")
    out = im.resize((FLOW_W, FLOW_H), Image.LANCZOS)
    fn = "fxb_flow.png"
    out.save(os.path.join(HERE, fn))
    return fn


def tokens():
    S = U.S
    t = {"%MAXA%": E.MAXA, "%ORDER%": ", ".join(map(str, U.ORDER)),
         "%BX%": ", ".join(str(U.BTN[n][0]) for n in U.SCREENS), "%BY%": ", ".join(str(U.BTN[n][1]) for n in U.SCREENS),
         "%CLOSE_X%": U.CLOSE_X, "%CLOSE_Y%": U.CLOSE_Y, "%CBX%": U.CHAT_BOX[0], "%CBY%": U.CHAT_BOX[1]}
    for n, i in S.items():
        t["%" + n.upper() + "%"] = i
    return t


def tile_xy(t, i):
    c, r = i % t["cols"], i // t["cols"]
    return t["x0"] + c * t["px"], t["y0"] + r * t["py"]


def place_java():
    out = []
    for t in TIERS:
        n, kk = t["n"], t["w"] / 900.0
        rr = t["rip"] / 2.0
        for i in range(t["cap"]):
            x, y = tile_xy(t, i)
            y += t["hdr"]
            out.append(
                f"if (tier == {n}) {{ if (tSlot[{i}] < 0 || {i} >= tileCount) {{ c{n}_{i}.setPos(-3000, -3000); r{n}_{i}.setPos(-3000, -3000); }}"
                f" else {{ c{n}_{i}.setPos({x} + tCx[{i}] * {kk:.6f}, {y} + tCy[{i}] * {kk:.6f});"
                f" if (tRip[{i}] > 0) r{n}_{i}.setPos({x} + tTx[{i}] * {kk:.6f} - {rr}, {y} + tTy[{i}] * {kk:.6f} - {rr}); else r{n}_{i}.setPos(-3000, -3000); }} }}")
    return chr(10).join(out)


def view_java():
    out = []
    for t in TIERS:
        out.append(f"bg{t['n']}.setVisible(tier == {t['n']});")
    for t in TIERS:
        n = t["n"]
        for i in range(t["cap"]):
            v = f"(tier == {n} && {i} < tileCount)"
            line = f"p{n}_{i}.setVisible({v}); h{n}_{i}.setVisible({v}); c{n}_{i}.setVisible({v}); r{n}_{i}.setVisible({v});"
            if n == 1:
                line += f" s1_{i}.setVisible({v});"
            out.append(line)
    out.append("for (int k = 0; k < 100; k++) { tSlot[k] = -1; tId[k] = 0; tHold[k] = 0; tShown[k] = %IDLE%; tMode[k] = 0; tRip[k] = 0; }")
    out.append("return true;")
    return chr(10).join(out)


def main():
    files, A = make_assets()
    files.append(make_flow())
    s = open(SRC, encoding="utf-8").read()

    m = re.search(r"\t\t<!--   =========   Active Object Class   ========  -->\n\t\t<ActiveObjectClass>\n\t\t\t<Id>1794036812443</Id>.*?<CurrentLevel>1794036812447</CurrentLevel>\n", s, re.S)
    head = m.group(0)
    cls_id, lvl_id = nid(), nid()
    for old, new in (("1794036812443", cls_id), ("1794036812446", nid()), ("1794036812442", nid()),
                     ("1794036812444", nid()), ("1794036812447", lvl_id)):
        head = head.replace(old, str(new))
    head = head.replace("<![CDATA[Student]]>", "<![CDATA[UserJourney]]>", 1)

    vx = ""
    allv = E.VARS + U.TILE_VARS
    for i, (n, t, v) in enumerate(allv):
        vx += var(n, t, v, 15 + 190 * (i // 16), 15 + 22 * (i % 16))
    for n, t, v in U.STATIC_VARS:
        vx += var(n, t, v, 15, 700, static=True)
    PARAMS = [("user_arrival_rate", "double", "60", 120), ("population", "int", "60", 100), ("llmSlots", "int", "5", 16),
              ("authWorkers", "int", "2", 6), ("numSandboxWorkers", "int", "1", 6), ("budgetedContext", "boolean", "false", 1),
              ("patienceSeconds", "double", "120", 600), ("sandboxPatience", "double", "300", 900),
              ("loginSuccessProb", "double", "0.94", 1), ("baseTurns", "int", "30", 60), ("lazyExtraTurns", "int", "4", 10),
              ("passProbLazy", "double", "0.70", 1), ("passProbPerfectionist", "double", "0.80", 1),
              ("warmupSeconds", "double", "1800", 7200), ("runLength", "double", "86400", 172800)]
    params = "".join(param(n, t, d, 15 + 200 * (i // 8), 400 + 25 * (i % 8), mx) for i, (n, t, d, mx) in enumerate(PARAMS))

    tok = tokens()
    tok["%PLACE%"] = place_java()
    funcs = dict(E.FN)
    funcs.update(U.FN)
    funcs["applyView"] = ("boolean", view_java())
    fx = ""
    final = {}
    order = ["capOf", "schedule", "integrate", "statsReset", "restartRun", "newArrival", "seize", "grant", "dispatchPool", "release",
             "dispatchAll", "startThink", "freeStudent", "abandonStudent", "finishRun", "handleEvent", "runEvents", "computeMetrics",
             "applyView", "computeTier", "initTables", "wantScreen", "pickStudent", "statusText", "startHop", "ord2", "tileStep", "tilesUpdate", "hudStrings",
             "pushHistory", "runBatch", "openControls", "tick"]
    assert set(order) == set(funcs), set(funcs) ^ set(order)
    for i, n in enumerate(order):
        rt, body = funcs[n]
        body = E.render(body)
        # ui tokens first (PLACE contains none), engine tokens use %MAXA% only
        for a, b in tok.items():
            body = body.replace(a, str(b))
        final[n] = [rt, body]
        fx += func(n, rt, body, 15 + 190 * (i // 16), 480 + 22 * (i % 16))

    events = event_once("eTick", "tick();", 0.05)

    dark, mut = argb(*INK), argb(*MUTED)
    amber, red, green = "new java.awt.Color(180, 83, 9)", "new java.awt.Color(190, 40, 40)", "new java.awt.Color(21, 128, 61)"
    pres = ""
    for t in TIERS:
        pres += image_shape(f"bg{t['n']}", 0, 0, CW, CH, [f"fxb_bg{t['n']}.png"])
    pres += text_shape("title", 16, 8, '"Fix it with Scrum: transactional core simulation"', 16, dark, bold=True)
    pres += text_shape("hdrTopT", 16, 30, "hdrTop", 11, dark)
    pres += text_shape("hdrSubT", 16, 45, "hdrSub", 9, mut)
    pres += image_shape("btnCtl", 1366, 12, 130, 28, ["fxb_controls.png"], None, "openControls();")
    pres += image_shape("flowImg", FLOW_X, FLOW_Y, FLOW_W, FLOW_H, ["fxb_flow.png"])
    pres += text_shape("flowLbl", 1156, 62, '"RESOURCE POOLS"', 9, mut, bold=True)
    for j in range(3):
        pres += text_shape(f"pool{j}", 1156, 82 + j * 18, f"poolTxt[{j}]", 10, dark)
    pres += text_shape("flowLeg", 1156, 150, '"Number in each block = students there now."', 9, mut)
    pres += text_shape("flowLeg2", 1156, 165, '"Amber: waiting in a queue.  Red: left the game."', 9, mut)
    pres += text_shape("flowLeg3", 1156, 180, '"Sinks and exit show running totals."', 9, mut)
    for idx, name, kind, X, Y in FLOW:
        cx, cy = flow_pos(X, Y)
        pres += text_shape(f"cnt{idx}", cx - 16, cy + BS // 2 + 3, f"blkTxt[{idx}]", 9, dark, bold=True,
                           color_code=f"blkCol[{idx}] == 3 ? {red} : (blkCol[{idx}] == 2 ? {amber} : (blkCol[{idx}] == 1 ? new java.awt.Color(37, 99, 235) : (blkCol[{idx}] == 4 ? {green} : new java.awt.Color(51, 65, 85))))")
    colr = lambda i: f"tCol[{i}] == 3 ? {red} : (tCol[{i}] == 1 ? {amber} : (tCol[{i}] == 2 ? {green} : new java.awt.Color(51, 65, 85)))"
    for t in TIERS:
        n = t["n"]
        for i in range(t["cap"]):
            x, y = tile_xy(t, i)
            pres += image_shape(f"p{n}_{i}", x, y + t["hdr"], t["w"], t["h"], A["pages"][n], f"tShown[{i}]")
            if n == 1:
                pres += text_shape(f"h1_{i}", x + 6, y + 3, f"tHdr[{i}]", t["hs"], dark, bold=True)
                pres += text_shape(f"s1_{i}", x + 6, y + t["hdr"] + t["h"] + 6, f"tStat[{i}]", 9, dark, color_code=colr(i))
            else:
                pres += text_shape(f"h{n}_{i}", x + 3, y + 1, f"tHdrS[{i}]", t["hs"], dark, bold=True, color_code=colr(i))
            pres += image_shape(f"r{n}_{i}", -3000, -3000, t["rip"], t["rip"], A["rips"][n], f"tRip[{i}]")
            pres += image_shape(f"c{n}_{i}", -3000, -3000, t["cur"][0], t["cur"][1], [A["cur"][n]])
    pres += text_shape("secRes", 16, 553 + OFF, '"RESULTS (paper metrics)"', 9, mut, bold=True)
    pres += text_shape("colNow", 300, 553 + OFF, '"This run"', 9, mut, bold=True)
    pres += text_shape("colPap", 392, 553 + OFF, '"Paper"', 9, mut, bold=True)
    labels = ["M1  Turn response (s)", "M2  Session time (min)", "M3  Throughput (students/h)", "M4  LLM pool utilization (%)",
              "M5  Sandbox utilization (%)", "M6  Average LLM queue", "M7  Maximum LLM queue", "M8  Wait for an LLM slot (s)",
              "M9  Wait for a sandbox worker (s)", "M10 Students who left", "M11 Abandonment (%)", "     Auth pool utilization (%)",
              "     Login retries", "     Resubmissions after failed tests"]
    for i, l in enumerate(labels):
        y = 582 + OFF + i * 21
        pres += text_shape(f"ml{i}", 16, y, f'"{l}"', 10, dark)
        pres += text_shape(f"mn{i}", 300, y, f"mNow[{i}]", 10, dark, bold=True)
        pres += text_shape(f"mr{i}", 392, y, f"mRef[{i}]", 10, mut)
    pres += text_shape("fxh", 16, 884 + OFF, '"CAPACITY CHECK (paper utilization law)"', 9, mut, bold=True)
    for j in range(3):
        pres += text_shape(f"fx{j}", 16, 902 + OFF + j * 17, f"fx[{j}]", 9, dark)
    pres += text_shape("fx3", 16, 958 + OFF, "fx[3]", 9, argb(21, 128, 61), bold=True)

    cx0, cx1, cw = 492, 998, 500
    c1 = (21, 128, 61); c2 = (37, 99, 235); c3 = (220, 38, 38); c4 = (234, 88, 12); c5 = (126, 34, 206)
    pres += text_shape("ct1", cx0, 540 + OFF, '"POOL UTILIZATION (% busy, 10 s windows)"', 9, mut, bold=True)
    pres += time_plot("plUtil", cx0, 556 + OFF, cw, 210, [("Auth", "uW[0]", argb(*MUTED)), ("LLM pool", "uW[1]", argb(*c2)), ("Sandbox", "uW[2]", argb(*c3))])
    pres += text_shape("ct2", cx1, 540 + OFF, '"STUDENTS WAITING IN QUEUE"', 9, mut, bold=True)
    pres += time_plot("plQueue", cx1, 556 + OFF, cw, 210, [("LLM queue", "qs.get(1).size()", argb(*c2)), ("Sandbox queue", "qs.get(2).size()", argb(*c3))])
    pres += text_shape("ct3", cx0, 774 + OFF, '"MEAN TURN RESPONSE AND WAITS (s, since run start)"', 9, mut, bold=True)
    pres += time_plot("plResp", cx0, 790 + OFF, cw, 200, [("Turn response", "mv[0]", argb(*c1)), ("LLM wait", "mv[7]", argb(*c4)), ("Sandbox wait", "mv[8]", argb(*c5))])
    pres += text_shape("ct4", cx1, 774 + OFF, '"STUDENTS BY ACTIVITY RIGHT NOW"', 9, mut, bold=True)
    pres += bar_chart("barAct", cx1, 790 + OFF, cw, 200, [
        ("Login", "actCnt[1]", argb(148, 163, 184)), ("Thinking", "actCnt[2]", argb(100, 116, 139)),
        ("LLM queue", "actCnt[3]", argb(251, 146, 60)), ("LLM call", "actCnt[4]", argb(*c2)),
        ("Sbx queue", "actCnt[5]", argb(250, 204, 21)), ("Sbx run", "actCnt[6]", argb(*c3)),
        ("Revising", "actCnt[7]", argb(*c5)), ("Scoring", "actCnt[8]", argb(*c1)), ("Left", "actCnt[9]", argb(127, 29, 29))])

    cls = (head + "\t\t\t<Variables>\n" + vx + params + "\t\t\t</Variables>\n\t\t\t<Events>\n" + events + "\t\t\t</Events>\n"
           "\t\t\t<Functions>\n" + fx + "\t\t\t</Functions>\n\n\t\t\t<Presentation>\n"
           "\t\t\t\t<Level>\n\t\t\t\t\t<Id>%d</Id>\n\t\t\t\t\t<Name><![CDATA[level]]></Name>\n"
           "\t\t\t\t\t<X>0</X><Y>0</Y>\n\t\t\t\t\t<Label><X>10</X><Y>0</Y></Label>\n"
           "\t\t\t\t\t<PublicFlag>true</PublicFlag>\n\t\t\t\t\t<PresentationFlag>true</PresentationFlag>\n"
           "\t\t\t\t\t<ShowLabel>false</ShowLabel>\n\t\t\t\t\t<DrawMode>SHAPE_DRAW_2D3D</DrawMode>\n"
           "\t\t\t\t\t<Z>0</Z>\n\t\t\t\t\t<LevelVisibility>DIM_NON_CURRENT</LevelVisibility>\n\n"
           "\t\t\t<Presentation>\n" % lvl_id + pres + "\t\t\t</Presentation>\n\n\t\t\t\t</Level>\n\t\t\t</Presentation>\n\n\t\t</ActiveObjectClass>\n")

    em = re.search(r"\t\t<SimulationExperiment ActiveObjectClassId=\"1794036250515\">.*?</SimulationExperiment>\n", s, re.S)
    exp = em.group(0)
    plist = "".join(f"\t\t\t\t<Parameter>\n\t\t\t\t\t<ParameterName><![CDATA[{n}]]></ParameterName>\n\t\t\t\t</Parameter>\n" for n, *_ in PARAMS)
    exp = re.sub(r"<Parameters>.*?</Parameters>", lambda _: "<Parameters>\n" + plist + "\t\t\t</Parameters>", exp, flags=re.S)
    exp = exp.replace('ActiveObjectClassId="1794036250515"', f'ActiveObjectClassId="{cls_id}"')
    exp = exp.replace("1794036250521", str(nid())).replace("1794036250523", str(nid()))
    exp = exp.replace("Exp1_Baseline", "Exp4_UserJourney")
    exp = exp.replace("FixItWithScrum : Simulation", "Fix it with Scrum: students in the transactional core")
    exp = exp.replace("<![CDATA[FixItWithScrum]]>", "<![CDATA[ ]]>")
    exp = exp.replace("<X>50</X><Y>30</Y>", "<X>1480</X><Y>990</Y>").replace("<Size>24</Size>", "<Size>4</Size>")
    exp = exp.replace("<FinalTime><![CDATA[86400.0]]></FinalTime>", "<FinalTime><![CDATA[1000000.0]]></FinalTime>")
    exp = exp.replace("<FinalDate><![CDATA[1794096000000]]></FinalDate>", "<FinalDate><![CDATA[1795009600000]]></FinalDate>")

    res = "\t<ModelResources>\n" + "".join(f"""\t\t<Resource>
\t\t\t<Id>{nid()}</Id>
\t\t\t<Path>{cd(f)}</Path>
\t\t\t<ReferencedFromUserCode>false</ReferencedFromUserCode>
\t\t\t<Location>FILE_SYSTEM</Location>
\t\t</Resource>
""" for f in files) + "\t</ModelResources>\n"

    s = s.replace("\t</ActiveObjectClasses>\n", cls + "\t</ActiveObjectClasses>\n", 1)
    s = s.replace("\t</Experiments>\n", exp + "\t</Experiments>\n" + res, 1)
    s = s.replace("<Name><![CDATA[FixItWithScrum-new]]></Name>", "<Name><![CDATA[FixItWithScrum-UserJourney-v3]]></Name>", 1)
    open(OUT, "w", encoding="utf-8", newline="\n").write(s)
    json.dump({"tiers": TIERS, "functions": final, "vars": [(n, t, v) for n, t, v in allv + U.STATIC_VARS],
               "params": PARAMS, "tokens": {k: str(v) for k, v in tok.items()}}, open(os.path.join(HERE, "ui", "v3_code.json"), "w"))
    print("wrote", OUT, len(s), "bytes;", len(files), "image files")


if __name__ == "__main__":
    main()
