"""Builds FixItWithScrum-UserJourney.alp from backup/original-before-ui.alp.

Adds one new agent type (UserJourney) and one experiment (Exp4_UserJourney). Main, Student and
Exp1-3 are copied byte for byte. Run: python build_user_journey.py
"""
import glob, json, os, re, shutil
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "backup", "original-before-ui.alp")
OUT = os.path.join(HERE, "FixItWithScrum-UserJourney.alp")
RAW = os.path.join(HERE, "ui", "raw")
PKG = "fixitwithscrum"
PX, PY = 20, 80            # where the 900x593 page sits inside the browser window
CANVAS_W, CANVAS_H = 1500, 700

# ---- screens: name -> screenshot number in the gameplay PDF -------------------------------------
SCREENS = [("landing", 1), ("login", 15), ("loginerr", 17), ("herb", 19), ("team", 24),
           ("project", 26), ("newrun", 53), ("quiz", 57), ("chat", 59), ("chatreply", 60),
           ("github", 67), ("code", 79), ("passed", 80), ("helpreq", 85), ("endday", 84),
           ("grade", 97)]
SI = {n: i for i, (n, _) in enumerate(SCREENS)}
CLOSED = len(SCREENS)       # index of the "tab closed" screen
S_COUNT = CLOSED + 1

# ---- click script: (x, y, kind, next screen) in page pixels -------------------------------------
# kind 0 plain click | 1 login | 2 LLM turn | 3 submit tests | 4 think | 5 log out
ROWS = [
    (775, 23, 0, "login"),        # 0  LOG IN on landing page
    (450, 142, 0, "login"),       # 1  email field
    (450, 197, 0, "login"),       # 2  password field
    (222, 402, 1, "herb"),        # 3  LOG IN (auth, may fail and retry)
    (653, 450, 0, "team"),        # 4  Herb: CONTINUE
    (655, 451, 0, "project"),     # 5  team: CONTINUE
    (270, 310, 0, "project"),     # 6  pick the Easy project
    (643, 451, 0, "newrun"),      # 7  START THE GAME
    (239, 362, 0, "quiz"),        # 8  START THE RUN
    (450, 313, 0, "chat"),        # 9  answer the Daily Scrum question
    (443, 332, 0, "chat"),        # 10 "Say honestly where it stands"
    (575, 558, 4, "chat"),        # 11 click the chat box (student thinks)
    (847, 558, 2, "chatreply"),   # 12 SEND (LLM call)
    (300, 52, 0, "github"),       # 13 GitHab tab
    (245, 295, 0, "code"),        # 14 Fix it myself
    (415, 373, 0, "passed"),      # 15 click the faulty line
    (410, 390, 3, "endday"),      # 16 TEST MY FIX (sandbox autograding)
    (415, 308, 0, "grade"),       # 17 FINISH THE SPRINT
    (850, 22, 5, "landing"),      # 18 LOG OUT (final score)
    (410, 357, 0, "passed"),      # 19 revise after failed tests
]
CLOSE_X, CLOSE_Y = 875, -62       # the browser's close button, in page pixels

# ---- assets ---------------------------------------------------------------------------------------
def font(size, bold=False):
    for p in (r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
              r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def make_assets():
    files = []
    raw = {int(os.path.basename(f).split("_")[1][:3]): f for f in glob.glob(os.path.join(RAW, "p*.png"))}
    for i, (_, num) in enumerate(SCREENS):
        name = f"fx_s{i:02d}.png"
        shutil.copyfile(raw[num], os.path.join(HERE, name))
        files.append(name)
    closed = Image.new("RGB", (900, 593), (226, 232, 240))
    d = ImageDraw.Draw(closed)
    d.text((450, 270), "The student closed the tab", font=font(34, True), fill=(51, 65, 85), anchor="mm")
    d.text((450, 320), "session ended", font=font(22), fill=(100, 116, 139), anchor="mm")
    closed.save(os.path.join(HERE, "fx_s%02d.png" % CLOSED)); files.append("fx_s%02d.png" % CLOSED)

    bg = Image.new("RGB", (CANVAS_W, CANVAS_H), (15, 23, 42))
    d = ImageDraw.Draw(bg)
    d.rounded_rectangle((0, 0, 940, 696), 18, fill=(241, 245, 249), outline=(148, 163, 184), width=2)
    d.rounded_rectangle((0, 0, 940, 44), 18, fill=(203, 213, 225))
    d.rectangle((0, 30, 940, 44), fill=(203, 213, 225))
    d.rounded_rectangle((14, 8, 250, 44), 10, fill=(241, 245, 249))
    d.text((30, 18), "Fix it with Scrum", font=font(15, True), fill=(51, 65, 85))
    d.rounded_rectangle((130, 48, 800, 74), 12, fill=(255, 255, 255), outline=(203, 213, 225))
    d.text((146, 52), "fixitwithscrum.app/play", font=font(15), fill=(71, 85, 105))
    d.rounded_rectangle((860, 4, 930, 40), 8, fill=(220, 38, 38))
    d.line((884, 14, 906, 30), fill="white", width=4); d.line((906, 14, 884, 30), fill="white", width=4)
    d.rounded_rectangle((960, 12, 1488, 688), 18, fill=(17, 28, 51), outline=(51, 65, 85), width=2)
    bg.save(os.path.join(HERE, "fx_bg.png")); files.append("fx_bg.png")

    cur = Image.new("RGBA", (30, 44), (0, 0, 0, 0))
    d = ImageDraw.Draw(cur)
    pts = [(2, 2), (2, 34), (10, 27), (16, 40), (21, 38), (15, 25), (26, 25)]
    d.polygon([(x + 2, y + 2) for x, y in pts], fill=(0, 0, 0, 70))
    d.polygon(pts, fill=(255, 255, 255, 255), outline=(0, 0, 0, 255))
    cur.save(os.path.join(HERE, "fx_cursor.png")); files.append("fx_cursor.png")

    frames = []
    for k in range(7):
        im = Image.new("RGBA", (90, 90), (0, 0, 0, 0))
        if k:
            r = 6 + k * 6.5
            a = int(230 - k * 30)
            dd = ImageDraw.Draw(im)
            dd.ellipse((45 - r, 45 - r, 45 + r, 45 + r), outline=(249, 115, 22, a), width=4,
                       fill=(249, 115, 22, max(0, a // 4)))
        name = f"fx_rip{k}.png"
        im.save(os.path.join(HERE, name)); frames.append(name)
    files += frames

    labels = ["Waiting for the AI team: LLM slot / call in progress",
              "Sandbox worker autograding the team's code...",
              "Authentication worker checking the password..."]
    waits = []
    for k, t in enumerate(labels):
        im = Image.new("RGBA", (520, 54), (0, 0, 0, 0))
        dd = ImageDraw.Draw(im)
        dd.rounded_rectangle((0, 0, 519, 53), 27, fill=(15, 23, 42, 235), outline=(56, 189, 248, 255), width=3)
        dd.text((260, 27), t, font=font(18, True), fill=(255, 255, 255, 255), anchor="mm")
        name = f"fx_wait{k}.png"
        im.save(os.path.join(HERE, name)); waits.append(name)
    files += waits
    return files, frames, waits


# ---- Java -----------------------------------------------------------------------------------------
def rows_java():
    out = []
    for i, (x, y, k, nxt) in enumerate(ROWS):
        out.append(f"    case {i}: rx = {x}; ry = {y}; rkind = {k}; rnext = {SI[nxt]}; break;")
    return "\n".join(out)


FN = {}

FN["recomputeLoad"] = r"""double L = Math.max(5, Math.min(80, user_arrival_rate));
int i = (int)Math.floor(L / 5.0) - 1; if (i > 14) i = 14; if (i < 0) i = 0;
double f = (L - 5.0 * (i + 1)) / 5.0; int j = Math.min(15, i + 1);
double[] tTurn = {13.0,13.0,13.1,13.3,13.8,15.3,18.6,33.1,68.9,101.4,109.2,113.8,116.0,117.7,119.2,119.7};
double[] uLLM  = {10.6,23.1,32.0,42.4,54.3,67.0,76.9,86.5,93.6,95.3,95.8,96.2,96.3,96.9,97.0,97.2};
double[] uSbx  = {8.1,17.3,23.9,32.0,40.8,49.2,57.4,63.5,64.6,61.0,56.2,51.1,48.5,42.4,36.8,36.6};
double[] pAb   = {0,0,0,0,0.10,0.21,0.36,1.65,7.74,21.83,34.24,47.30,54.93,62.46,69.48,71.57};
turnResp = tTurn[i] + (tTurn[j] - tTurn[i]) * f;
loadFactor = turnResp / 13.0;
uLlmNow = uLLM[i] + (uLLM[j] - uLLM[i]) * f;
uSbxNow = uSbx[i] + (uSbx[j] - uSbx[i]) * f;
uAuthNow = Math.min(100, user_arrival_rate * 1.06 * 0.13 / 3600.0 / 2.0 * 100.0);
paperAbandon = pAb[i] + (pAb[j] - pAb[i]) * f;
String full = "##########", empty = "..........";
int a = (int)Math.round(uAuthNow / 10), b = (int)Math.round(uLlmNow / 10), c = (int)Math.round(uSbxNow / 10);
hAuth = "authPool (2)     " + full.substring(0, a) + empty.substring(a) + String.format("  %.0f%%", uAuthNow);
hLLM  = "llmPool (5)      " + full.substring(0, b) + empty.substring(b) + String.format("  %.0f%%", uLlmNow);
hSbx  = "sandboxPool (1)  " + full.substring(0, c) + empty.substring(c) + String.format("  %.0f%%", uSbxNow);
return true;"""

FN["rowData"] = r"""switch (step) {
%ROWS%
  default: rx = %CX%; ry = %CY%; rkind = 9; rnext = 0; break;
}
return true;"""

FN["beginRow"] = r"""rowData();
if (step == 3 && loginFailed) { rx = 322; ry = 424; }
x0 = cx; y0 = cy; tx = rx; ty = ry;
double dist = Math.sqrt((tx - x0) * (tx - x0) + (ty - y0) * (ty - y0));
moveDur = 0.7 + dist / 700.0;
state = 0; tState = time();
overlay = -1;
hAction = "Moving the mouse to (" + (int)tx + ", " + (int)ty + ")";
return true;"""

FN["initSession"] = r"""persona = randomTrue(0.5) ? 1 : 2;
turnsNeeded = 30 + (persona == 1 ? 4 : 0);
passProb = persona == 1 ? 0.70 : 0.80;
turnsDone = 0; turnsShown = 0; attempts = 0; sessSec = 0; loginFailed = false; leaving = false;
abandoned = false; finished = false; step = 0; screen = 0; nSessions++;
cx = 450; cy = 520; rippleFrame = 0; overlay = -1;
recomputeLoad();
hPhase = "1  AUTHENTICATION";
hBlock = "studentSource -> seizeAuth -> loginAuth";
hDetail = "A new " + (persona == 1 ? "'lazy' (34 turns, pass 0.70)" : "'perfectionist' (30 turns, pass 0.80)") + " student arrives";
hAction = "New student session #" + nSessions;
hResult = "";
beginRow();
return true;"""

FN["abandonNow"] = r"""abandoned = true; leaving = true; nAbandon++;
hResult = "ABANDONED: waited too long, the student closes the tab";
hPhase = "X  ABANDONMENT";
step = 99; rx = %CLOSE_X%; ry = %CLOSE_Y%; rkind = 9;
x0 = cx; y0 = cy; tx = rx; ty = ry; moveDur = 1.2; state = 0; tState = time(); overlay = -1;
return true;"""

FN["onClick"] = r"""double comp = Math.max(0.5, timeCompression);
double hold = 0.6;
state = 2; waitKind = 0;
if (step == 99) {
  screen = %CLOSED%; hAction = "Click: close the browser tab (leaves the game)";
  state = 3; tState = time() + 7.0; return true;
}
switch (rkind) {
  case 0: {
    screen = rnext; hAction = "Click at (" + (int)tx + ", " + (int)ty + ")";
    step = (step == 19) ? 16 : step + 1; tState = time() + hold; break; }
  case 1: {
    double authSec = triangular(0.05, 0.10, 0.25);
    sessSec += authSec; overlay = 2;
    hPhase = "1  AUTHENTICATION"; hBlock = "seizeAuth -> loginAuth -> releaseAuth -> checkLogin";
    hAction = "Click LOG IN: Argon2id check";
    if (randomTrue(0.06)) {
      double retry = triangular(10, 20, 40); sessSec += retry; nLoginRetry++; loginFailed = true;
      screen = %SI_LOGINERR%;
      hDetail = String.format("loginAuth %.2f s, login FAILED (6%% chance), loginRetry wait %.0f s", authSec, retry);
      tState = time() + Math.max(1.5, retry / comp);
    } else {
      loginFailed = false; screen = rnext; step++;
      hDetail = String.format("loginAuth %.2f s (triangular 0.05/0.10/0.25), login OK", authSec);
      tState = time() + 1.2;
    }
    break; }
  case 2: {
    double base = triangular(4, 10, 25) * (budgetedContext ? 0.8 : 1.0);
    double llmSec = base * loadFactor;
    hPhase = "2  AGENT TURN"; hBlock = "studentThink -> buildContext -> seizeLLM -> llmCall -> releaseLLM";
    hAction = "Click SEND: the AI team must answer";
    if (llmSec > patienceSeconds) {
      hDetail = String.format("LLM wait %.0f s is over patience %.0f s (load %.0f/h)", llmSec, patienceSeconds, user_arrival_rate);
      nAbandonLLM++; overlay = 0; waitKind = 7; tState = time() + Math.min(8.0, patienceSeconds / comp); break;
    }
    turnsShown++; turnsDone++; sessSec += llmSec; overlay = 0; waitKind = 2;
    hDetail = String.format("turn %d/%d: LLM call %.1f s%s, utilisation %.0f%%", turnsDone, turnsNeeded, llmSec, budgetedContext ? " (E1 budgeted context)" : "", uLlmNow);
    tState = time() + Math.min(25.0, llmSec / comp);
    break; }
  case 3: {
    attempts++;
    double q = user_arrival_rate > 50 ? triangular(0, 1, 2) * (user_arrival_rate - 50) * 8.0 : 0;
    double run = triangular(20, 40, 90);
    hPhase = "3  SUBMISSION AND AUTOGRADING"; hBlock = "seizeSandbox -> runTests -> releaseSandbox -> checkTests";
    hAction = "Click TEST MY FIX: sandbox worker runs hidden tests";
    if (q > sandboxPatience) {
      hDetail = String.format("sandbox wait %.0f s is over patience %.0f s", q, sandboxPatience);
      nAbandonSbx++; overlay = 1; waitKind = 8; tState = time() + Math.min(8.0, sandboxPatience / comp); break;
    }
    sessSec += q + run; overlay = 1; waitKind = 3;
    testsPass = randomTrue(passProb) || attempts >= 3;
    hDetail = String.format("attempt %d: queue %.0f s + runTests %.0f s -> %s", attempts, q, run, testsPass ? "PASS" : "FAIL, revise and resubmit");
    tState = time() + Math.min(25.0, (q + run) / comp);
    break; }
  case 4: {
    double think = triangular(20, 45, 90); sessSec += think;
    hPhase = "2  AGENT TURN"; hBlock = "studentThink (no resource)";
    hDetail = String.format("student reads the team's message and types: %.0f s (triangular 20/45/90)", think);
    hAction = "Click the chat box and type a reply";
    waitKind = 4; tState = time() + Math.max(1.0, think / comp);
    break; }
  case 5: {
    double e2 = triangular(0.002, 0.003, 0.006); sessSec += e2;
    finished = true; nCompleted++; leaving = true;
    sessMinLast = sessSec / 60.0;
    hPhase = "4  FINAL SCORE AND EXIT"; hBlock = "computeScore (Engine E2) -> studentExit";
    hDetail = String.format("computeScore %.3f s; session time %.1f min; throughput counted", e2, sessMinLast);
    hResult = "COMPLETED: final grade shown, student logs out and leaves";
    hAction = "Click LOG OUT"; screen = rnext; waitKind = 5; tState = time() + 1.5;
    break; }
}
return true;"""

FN["afterWait"] = r"""if (waitKind == 7 || waitKind == 8) { overlay = -1; abandonNow(); return true; }
overlay = -1;
switch (waitKind) {
  case 2: {
    screen = rnext;
    if (turnsShown < demoTurns) { step = 11; }
    else {
      double skip = turnsNeeded - turnsDone;
      sessSec += skip * (51.7 + 13.0 * loadFactor); turnsDone = turnsNeeded;
      hDetail = "turns " + (demoTurns + 1) + "-" + turnsNeeded + " skipped for the demo, counted in session time";
      step = 13;
    }
    break; }
  case 3: {
    if (testsPass) { screen = %SI_ENDDAY%; step = 17; }
    else { screen = %SI_HELPREQ%; nResubmit++; step = 19; }
    break; }
  case 4: step++; break;
  case 5: step = 99; leaving = true; rx = %CLOSE_X%; ry = %CLOSE_Y%; rkind = 9;
          x0 = cx; y0 = cy; tx = rx; ty = ry; moveDur = 1.2; state = 0; tState = time(); return true;
  default: break;
}
if (step == 99) { state = 3; return true; }
beginRow();
return true;"""

FN["tick"] = r"""double t = time();
if (!started) { started = true; initSession(); }
switch (state) {
  case 0: {
    double k = Math.min(1.0, (t - tState) / moveDur);
    double e = k * k * (3 - 2 * k);
    cx = x0 + (tx - x0) * e; cy = y0 + (ty - y0) * e - 18.0 * Math.sin(Math.PI * k);
    if (k >= 1.0) { cx = tx; cy = ty; state = 1; tState = t; hAction = "CLICK"; }
    break; }
  case 1: {
    double a = t - tState;
    rippleFrame = 1 + (int)Math.min(5, a / 0.07);
    if (a >= 0.5) { rippleFrame = 0; onClick(); }
    break; }
  case 2: {
    if (t >= tState) afterWait();
    break; }
  case 3: {
    if (t >= tState) initSession();
    break; }
}
if (state != 1) rippleFrame = 0;
cursor.setX(%PX% + cx); cursor.setY(%PY% + cy);
ripple.setX(%PX% + tx - 45); ripple.setY(%PY% + ty - 45);
double ox = overlay == 0 ? 360 : overlay == 1 ? 340 : 190;
double oy = overlay == 0 ? 470 : overlay == 1 ? 480 : 330;
if (overlay >= 0) { wait.setX(%PX% + ox); wait.setY(%PY% + oy); } else { wait.setX(-3000); wait.setY(-3000); }
return true;"""

# ---- XML helpers ------------------------------------------------------------------------------------
_next_id = [1795000000000]


def nid():
    _next_id[0] += 1
    return _next_id[0]


def cd(s):
    assert "]]>" not in s
    return f"<![CDATA[{s}]]>"


def var(name, typ, init, x, y):
    return f"""				<Variable Class="PlainVariable">
					<Id>{nid()}</Id>
					<Name>{cd(name)}</Name>
					<X>{x}</X><Y>{y}</Y>
					<Label><X>10</X><Y>0</Y></Label>
					<PublicFlag>false</PublicFlag>
					<PresentationFlag>true</PresentationFlag>
					<ShowLabel>true</ShowLabel>
					<Properties SaveInSnapshot="true" Constant="false" AccessType="public" StaticVariable="false">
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
					<PresentationFlag>true</PresentationFlag>
					<ShowLabel>true</ShowLabel>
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


def func(name, body, x, y):
    return f"""				<Function AccessType="default" StaticFunction="false">
					<ReturnModificator>RETURNS_VALUE</ReturnModificator>
					<ReturnType>{cd("boolean")}</ReturnType>
					<Id>{nid()}</Id>
					<Name>{cd(name)}</Name>
					<X>{x}</X><Y>{y}</Y>
					<Label><X>10</X><Y>0</Y></Label>
					<PublicFlag>false</PublicFlag>
					<PresentationFlag>true</PresentationFlag>
					<ShowLabel>true</ShowLabel>
					<Body>{cd(body)}</Body>
				</Function>
"""


def text_shape(name, x, y, code, size=11, color=-1, color_code=None, bold=False):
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
						<Name>SansSerif</Name>
						<Size>{size}</Size>
						<Style>{1 if bold else 0}</Style>
					</Font>
					<Alignment>LEFT</Alignment>
				</Text>
"""


def image_shape(name, x, y, w, h, files, index_code=None):
    refs = "".join(f"""
						<ImageResourceReference>
							<PackageName>{cd(PKG)}</PackageName>
							<ClassName>{cd(f)}</ClassName>
						</ImageResourceReference>""" for f in files)
    ic = f"\n\t\t\t\t\t<ImageIndexCode>{cd(index_code)}</ImageIndexCode>" if index_code else ""
    return f"""				<Image>
					<Id>{nid()}</Id>
					<Name>{cd(name)}</Name>
					<X>{x}</X><Y>{y}</Y>
					<Label><X>0</X><Y>-10</Y></Label>
					<PublicFlag>true</PublicFlag>
					<PresentationFlag>true</PresentationFlag>
					<ShowLabel>false</ShowLabel>
					<DrawMode>SHAPE_DRAW_2D3D</DrawMode>
					<EmbeddedIcon>false</EmbeddedIcon>
					<Z>0</Z>
					<Width>{w}</Width>
					<Height>{h}</Height>
					<Rotation>0.0</Rotation>
					<ImageFiles>{refs}
					</ImageFiles>{ic}
					<OriginalSize>false</OriginalSize>
				</Image>
"""


def event_cyclic(name, action, period):
    return f"""				<Event>
					<Id>{nid()}</Id>
					<Name>{cd(name)}</Name>
					<X>845</X><Y>55</Y>
					<Label><X>10</X><Y>0</Y></Label>
					<PublicFlag>false</PublicFlag>
					<PresentationFlag>true</PresentationFlag>
					<ShowLabel>true</ShowLabel>
					<Properties TriggerType="timeout" Mode="cyclic">
						<Timeout Class="CodeUnitValue">
							<Code>{cd(str(period))}</Code>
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
							<Code>{cd(str(period))}</Code>
							<Unit Class="TimeUnits">{cd("SECOND")}</Unit>
						</RecurrenceCode>
						<Condition>{cd("false")}</Condition>
					</Properties>
					<Action>{cd(action)}</Action>
				</Event>
"""


def argb(r, g, b):
    v = (255 << 24) | (r << 16) | (g << 8) | b
    return v - (1 << 32)


def main():
    files, ripple_files, wait_files = make_assets()
    s = open(SRC, encoding="utf-8").read()

    # ---- new class header cloned from Student ----
    m = re.search(r"\t\t<!--   =========   Active Object Class   ========  -->\n\t\t<ActiveObjectClass>\n\t\t\t<Id>1794036812443</Id>.*?<CurrentLevel>1794036812447</CurrentLevel>\n", s, re.S)
    head = m.group(0)
    cls_id, lvl_id = nid(), nid()
    for old, new in (("1794036812443", cls_id), ("1794036812446", nid()), ("1794036812442", nid()),
                     ("1794036812444", nid()), ("1794036812447", lvl_id)):
        head = head.replace(old, str(new))
    head = head.replace("<![CDATA[Student]]>", "<![CDATA[UserJourney]]>", 1)

    variables = [("screen", "int", "0"), ("rippleFrame", "int", "0"), ("overlay", "int", "-1"),
                 ("cx", "double", "450"), ("cy", "double", "520"), ("x0", "double", "0"), ("y0", "double", "0"),
                 ("tx", "double", "0"), ("ty", "double", "0"), ("rx", "double", "0"), ("ry", "double", "0"),
                 ("rkind", "int", "0"), ("rnext", "int", "0"), ("anim", "int", "2"), ("stepIdx", "int", "0"),
                 ("waitKind", "int", "0"), ("tState", "double", "0"), ("moveDur", "double", "1"),
                 ("started", "boolean", "false"), ("persona", "int", "1"), ("turnsNeeded", "int", "34"),
                 ("turnsDone", "int", "0"), ("turnsShown", "int", "0"), ("attempts", "int", "0"),
                 ("passProb", "double", "0.7"), ("testsPass", "boolean", "false"), ("loginFailed", "boolean", "false"),
                 ("leaving", "boolean", "false"), ("abandoned", "boolean", "false"), ("finished", "boolean", "false"),
                 ("sessSec", "double", "0"), ("sessMinLast", "double", "0"), ("loadFactor", "double", "1"),
                 ("turnResp", "double", "13"), ("uLlmNow", "double", "0"), ("uSbxNow", "double", "0"),
                 ("uAuthNow", "double", "0"), ("paperAbandon", "double", "0"),
                 ("nSessions", "int", "0"), ("nCompleted", "int", "0"), ("nAbandon", "int", "0"),
                 ("nAbandonLLM", "int", "0"), ("nAbandonSbx", "int", "0"), ("nLoginRetry", "int", "0"),
                 ("nResubmit", "int", "0"),
                 ("hPhase", "String", '""'), ("hBlock", "String", '""'), ("hDetail", "String", '""'),
                 ("hAction", "String", '""'), ("hResult", "String", '""'), ("hAuth", "String", '""'),
                 ("hLLM", "String", '""'), ("hSbx", "String", '""')]
    vx = ""
    for i, (n, t, v) in enumerate(variables):
        vx += var(n, t, v, 15 + 200 * (i // 12), 15 + 25 * (i % 12))
    params = (param("user_arrival_rate", "double", "10", 15, 330, 80)
              + param("budgetedContext", "boolean", "false", 15, 355, 1)
              + param("patienceSeconds", "double", "120", 15, 380, 600)
              + param("sandboxPatience", "double", "300", 15, 405, 600)
              + param("timeCompression", "double", "4", 15, 430, 60)
              + param("demoTurns", "int", "3", 15, 455, 34))

    java = {k: v for k, v in FN.items()}
    java["rowData"] = java["rowData"].replace("%ROWS%", rows_java()).replace("%CX%", "450").replace("%CY%", "520")
    for k in java:
        java[k] = re.sub(r"\bstep\b", "stepIdx", re.sub(r"\bstate\b", "anim", re.sub(r"\bwait\.", "waitImg.", java[k])))
        java[k] = (java[k].replace("%CLOSE_X%", str(CLOSE_X)).replace("%CLOSE_Y%", str(CLOSE_Y))
                   .replace("%CLOSED%", str(CLOSED)).replace("%PX%", str(PX)).replace("%PY%", str(PY))
                   .replace("%SI_LOGINERR%", str(SI["loginerr"])).replace("%SI_ENDDAY%", str(SI["endday"]))
                   .replace("%SI_HELPREQ%", str(SI["helpreq"])))
    fx = ""
    for i, k in enumerate(["recomputeLoad", "rowData", "beginRow", "initSession", "abandonNow", "onClick",
                           "afterWait", "tick"]):
        fx += func(k, java[k], 700, 15 + 30 * i)

    events = event_cyclic("eTick", "tick();", 0.05)

    # ---- presentation ----
    W = argb(255, 255, 255); CY = argb(125, 211, 252); GR = argb(134, 239, 172)
    OR = argb(253, 186, 116); GY = argb(148, 163, 184)
    pres = ""
    pres += image_shape("bg", 0, 0, CANVAS_W, CANVAS_H, ["fx_bg.png"])
    pres += image_shape("pg", PX, PY, 900, 593, [f"fx_s{i:02d}.png" for i in range(S_COUNT)], "screen")
    pres += image_shape("waitImg", -3000, -3000, 520, 54, wait_files, "Math.max(0, overlay)")
    pres += image_shape("ripple", PX + 405, PY + 475, 90, 90, ripple_files, "rippleFrame")
    pres += image_shape("cursor", PX + 450, PY + 520, 30, 44, ["fx_cursor.png"])
    x0 = 985
    pres += text_shape("tTitle", x0, 28, '"SIMULATED STUDENT SESSION   (#" + nSessions + ")"', 14, CY, bold=True)
    pres += text_shape("tPhase", x0, 62, 'hPhase', 13, OR, bold=True)
    pres += text_shape("tBlock", x0, 88, '"AnyLogic blocks: " + hBlock', 10, GY)
    pres += text_shape("tDetail", x0, 112, 'hDetail', 10, W)
    pres += text_shape("tAction", x0, 148, '"Mouse: " + hAction', 11, GR, bold=True)
    pres += text_shape("tResult", x0, 176, 'hResult', 12, W, color_code='abandoned ? red : green', bold=True)
    pres += text_shape("tPersona", x0, 224, '"Persona: " + (persona == 1 ? "lazy (34 turns, tests pass 0.70)" : "perfectionist (30 turns, tests pass 0.80)")', 11, W)
    pres += text_shape("tTurns", x0, 248, '"Turns: " + turnsDone + " / " + turnsNeeded + "     test attempts: " + attempts', 11, W)
    pres += text_shape("tSess", x0, 272, '"Session clock: " + String.format("%.1f", sessSec / 60.0) + " min"', 11, W)
    pres += text_shape("tPoolH", x0, 318, '"Shared resources at " + String.format("%.0f", user_arrival_rate) + " students/h" + (budgetedContext ? "  [E1 on]" : "")', 12, CY, bold=True)
    pres += text_shape("tAuth", x0, 346, 'hAuth', 11, W)
    pres += text_shape("tLLM", x0, 370, 'hLLM', 11, W, color_code='uLlmNow > 90 ? red : white')
    pres += text_shape("tSbx", x0, 394, 'hSbx', 11, W)
    pres += text_shape("tTurnResp", x0, 428, '"Mean turn response (paper Table 2): " + String.format("%.1f", turnResp) + " s"', 11, W)
    pres += text_shape("tPaperAb", x0, 452, '"Paper abandonment rate at this load: " + String.format("%.2f", paperAbandon) + " %"', 11, W, color_code='paperAbandon > 5 ? red : white')
    pres += text_shape("tCount", x0, 502, '"This run: " + nSessions + " students, " + nCompleted + " finished, " + nAbandon + " left (LLM " + nAbandonLLM + ", sandbox " + nAbandonSbx + ")"', 11, W)
    pres += text_shape("tRetry", x0, 526, '"Login retries: " + nLoginRetry + "     resubmissions: " + nResubmit', 11, W)
    pres += text_shape("tNote1", x0, 590, '"Set user_arrival_rate to 60 to watch students abandon."', 10, GY)
    pres += text_shape("tNote2", x0, 610, '"budgetedContext = true applies Option B (E1)."', 10, GY)
    pres += text_shape("tNote3", x0, 630, '"Screens are real captures of the game."', 10, GY)
    pres += text_shape("tNote4", x0, 650, '"Waits are shortened by timeCompression = " + timeCompression', 10, GY)

    cls = (head + "\t\t\t<Variables>\n" + vx + params + "\t\t\t</Variables>\n\t\t\t<Events>\n" + events + "\t\t\t</Events>\n"
           "\t\t\t<Functions>\n" + fx + "\t\t\t</Functions>\n\n\t\t\t<Presentation>\n"
           "\t\t\t\t<Level>\n\t\t\t\t\t<Id>%d</Id>\n\t\t\t\t\t<Name><![CDATA[level]]></Name>\n"
           "\t\t\t\t\t<X>0</X><Y>0</Y>\n\t\t\t\t\t<Label><X>10</X><Y>0</Y></Label>\n"
           "\t\t\t\t\t<PublicFlag>true</PublicFlag>\n\t\t\t\t\t<PresentationFlag>true</PresentationFlag>\n"
           "\t\t\t\t\t<ShowLabel>false</ShowLabel>\n\t\t\t\t\t<DrawMode>SHAPE_DRAW_2D3D</DrawMode>\n"
           "\t\t\t\t\t<Z>0</Z>\n\t\t\t\t\t<LevelVisibility>DIM_NON_CURRENT</LevelVisibility>\n\n"
           "\t\t\t<Presentation>\n" % lvl_id + pres + "\t\t\t</Presentation>\n\n\t\t\t\t</Level>\n\t\t\t</Presentation>\n\n\t\t</ActiveObjectClass>\n")

    # ---- experiment cloned from Exp1 ----
    em = re.search(r"\t\t<SimulationExperiment ActiveObjectClassId=\"1794036250515\">.*?</SimulationExperiment>\n", s, re.S)
    exp = em.group(0)
    plist = "".join(f"\t\t\t\t<Parameter>\n\t\t\t\t\t<ParameterName><![CDATA[{n}]]></ParameterName>\n\t\t\t\t</Parameter>\n"
                    for n in ("user_arrival_rate", "budgetedContext", "patienceSeconds", "sandboxPatience", "timeCompression", "demoTurns"))
    exp = re.sub(r"<Parameters>.*?</Parameters>", lambda _: "<Parameters>\n" + plist + "\t\t\t</Parameters>", exp, flags=re.S)
    assert "authWorkers" not in exp
    exp = exp.replace('ActiveObjectClassId="1794036250515"', f'ActiveObjectClassId="{cls_id}"')
    exp = exp.replace("1794036250521", str(nid())).replace("1794036250523", str(nid()))
    exp = exp.replace("Exp1_Baseline", "Exp4_UserJourney")
    exp = exp.replace("FixItWithScrum : Simulation", "Fix it with Scrum : User journey")
    exp = exp.replace("<![CDATA[FixItWithScrum]]>", "<![CDATA[Fix it with Scrum: a student plays, clicks and leaves]]>")
    exp = exp.replace("<X>50</X><Y>30</Y>", "<X>985</X><Y>4</Y>")
    exp = exp.replace("<Size>24</Size>", "<Size>9</Size>")
    exp = exp.replace("<FinalTime><![CDATA[86400.0]]></FinalTime>", "<FinalTime><![CDATA[3600.0]]></FinalTime>")
    exp = exp.replace("<FinalDate><![CDATA[1794096000000]]></FinalDate>", "<FinalDate><![CDATA[1794013200000]]></FinalDate>")

    # ---- resources ----
    res = "\t<ModelResources>\n" + "".join(f"""\t\t<Resource>
\t\t\t<Id>{nid()}</Id>
\t\t\t<Path>{cd(f)}</Path>
\t\t\t<ReferencedFromUserCode>false</ReferencedFromUserCode>
\t\t\t<Location>FILE_SYSTEM</Location>
\t\t</Resource>
""" for f in files) + "\t</ModelResources>\n"

    s = s.replace("\t</ActiveObjectClasses>\n", cls + "\t</ActiveObjectClasses>\n", 1)
    s = s.replace("\t</Experiments>\n", exp + "\t</Experiments>\n" + res, 1)
    s = s.replace("<Name><![CDATA[FixItWithScrum-new]]></Name>", "<Name><![CDATA[FixItWithScrum-UserJourney]]></Name>", 1)
    open(OUT, "w", encoding="utf-8", newline="\n").write(s)
    json.dump(files, open(os.path.join(HERE, "ui", "assets.json"), "w"))
    print("wrote", OUT, len(s), "bytes;", len(files), "image files")


if __name__ == "__main__":
    main()
