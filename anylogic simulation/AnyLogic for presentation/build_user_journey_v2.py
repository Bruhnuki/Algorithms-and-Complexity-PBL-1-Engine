"""Builds FixItWithScrum-UserJourney-v2.alp from backup/original-before-ui.alp.

New agent UserJourney: 10 concurrent students on a real shared-pool mini DES (auth / LLM / sandbox),
10 live browser tiles built from real screenshots, clickable +/- parameter buttons, 4 live charts.
Main, Student and Exp1-3 are copied unchanged. Run: python build_user_journey_v2.py
"""
import glob, json, os, re, shutil
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "backup", "original-before-ui.alp")
OUT = os.path.join(HERE, "FixItWithScrum-UserJourney-v2.alp")
RAW = os.path.join(HERE, "ui", "raw")
PKG = "fixitwithscrum"
N = 10
CW, CH = 1500, 1000
K = 290.0 / 900.0                     # page -> tile scale
TW, TH = 290, 191                     # tile page size
HDR = 20                              # tile header height (= 62 px of page * K)
COLX = [5 + c * 298 for c in range(5)]
ROWY = [4, 236]                       # tile header top per row
PANEL_Y = 490

SCREENS = [("landing", 1), ("login", 15), ("loginerr", 17), ("herb", 19), ("team", 24), ("project", 26),
           ("newrun", 53), ("quiz", 57), ("chat", 59), ("chatreply", 60), ("github", 67), ("code", 79),
           ("passed", 80), ("helpreq", 85), ("endday", 84), ("grade", 97)]
SI = {n: i for i, (n, _) in enumerate(SCREENS)}
CLOSED = len(SCREENS)
IDLE = CLOSED + 1
S_COUNT = IDLE + 1

ROWS = [(775, 23, 0, "login"), (450, 142, 0, "login"), (450, 197, 0, "login"), (222, 402, 1, "herb"),
        (653, 450, 0, "team"), (655, 451, 0, "project"), (270, 310, 0, "project"), (643, 451, 0, "newrun"),
        (239, 362, 0, "quiz"), (450, 313, 0, "chat"), (443, 332, 0, "chat"), (575, 558, 4, "chat"),
        (847, 558, 2, "chatreply"), (300, 52, 0, "github"), (245, 295, 0, "code"), (415, 373, 0, "passed"),
        (410, 390, 3, "endday"), (415, 308, 0, "grade"), (850, 22, 5, "landing"), (410, 357, 0, "passed")]
CLOSE_X, CLOSE_Y = 875, -62

# parameter buttons: (label, variable, step, min, max, fmt)
PARAMS = [("Arrival rate (students/h)", "user_arrival_rate", 5, 5, 120, "%.0f"),
          ("LLM slots (llmPool)", "llmSlots", 1, 1, 12, "%d"),
          ("Sandbox workers", "numSandboxWorkers", 1, 1, 4, "%d"),
          ("Auth workers", "authWorkers", 1, 1, 4, "%d"),
          ("E1 budgeted context (Option B)", "budgetedContext", 0, 0, 1, "%s"),
          ("LLM patience (s)", "patienceSeconds", 15, 15, 300, "%.0f"),
          ("Sandbox patience (s)", "sandboxPatience", 30, 30, 600, "%.0f"),
          ("Login success probability", "loginSuccessProb", 0.02, 0.5, 1.0, "%.2f"),
          ("Tests pass prob, lazy", "passProbLazy", 0.05, 0.3, 1.0, "%.2f"),
          ("Tests pass prob, perfectionist", "passProbPerfectionist", 0.05, 0.3, 1.0, "%.2f"),
          ("Base turns per session", "baseTurns", 2, 6, 40, "%d"),
          ("Chat turns clicked on screen", "demoTurns", 1, 1, 10, "%d"),
          ("Playback speed (x real time)", "timeCompression", 1, 1, 40, "%.0f")]
ROW0_Y = PANEL_Y + 34
ROW_H = 25


def font(size, bold=False):
    for p in (r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
              r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def make_assets():
    files, tiles = [], []
    raw = {int(os.path.basename(f).split("_")[1][:3]): f for f in glob.glob(os.path.join(RAW, "p*.png"))}
    for i, (_, num) in enumerate(SCREENS):
        name = f"fxt_s{i:02d}.png"
        Image.open(raw[num]).convert("RGB").resize((TW, TH), Image.LANCZOS).save(os.path.join(HERE, name), optimize=True)
        tiles.append(name)
    for name, lines, col in (("fxt_s%02d.png" % CLOSED, ("Tab closed", "student left"), (226, 232, 240)),
                             ("fxt_s%02d.png" % IDLE, ("Not arrived yet", "waiting for arrival"), (30, 41, 59))):
        im = Image.new("RGB", (TW, TH), col)
        d = ImageDraw.Draw(im)
        fg = (51, 65, 85) if col[0] > 100 else (148, 163, 184)
        d.text((TW // 2, TH // 2 - 12), lines[0], font=font(20, True), fill=fg, anchor="mm")
        d.text((TW // 2, TH // 2 + 14), lines[1], font=font(13), fill=fg, anchor="mm")
        im.save(os.path.join(HERE, name)); tiles.append(name)
    files += tiles

    bg = Image.new("RGB", (CW, CH), (15, 23, 42))
    d = ImageDraw.Draw(bg)
    for r in range(2):
        for c in range(5):
            x, y = COLX[c], ROWY[r]
            d.rounded_rectangle((x - 2, y - 2, x + TW + 2, y + HDR + TH + 24), 8, fill=(30, 41, 59))
            d.rectangle((x, y, x + TW, y + HDR), fill=(203, 213, 225))
            d.rounded_rectangle((x + TW - 30, y + 2, x + TW - 2, y + HDR - 2), 4, fill=(220, 38, 38))
            d.line((x + TW - 21, y + 6, x + TW - 11, y + HDR - 6), fill="white", width=2)
            d.line((x + TW - 11, y + 6, x + TW - 21, y + HDR - 6), fill="white", width=2)
    d.rounded_rectangle((4, PANEL_Y, 566, CH - 4), 12, fill=(17, 28, 51), outline=(51, 65, 85), width=2)
    d.text((14, PANEL_Y + 6), "PARAMETERS (click - or +)", font=font(14, True), fill=(125, 211, 252))
    d.rounded_rectangle((572, PANEL_Y, CW - 4, CH - 4), 12, fill=(17, 28, 51), outline=(51, 65, 85), width=2)
    bg.save(os.path.join(HERE, "fxb_bg.png")); files.append("fxb_bg.png")

    cur = Image.new("RGBA", (16, 24), (0, 0, 0, 0))
    d = ImageDraw.Draw(cur)
    pts = [(1, 1), (1, 19), (5, 15), (8, 22), (11, 21), (8, 14), (14, 14)]
    d.polygon(pts, fill=(255, 255, 255, 255), outline=(0, 0, 0, 255))
    cur.save(os.path.join(HERE, "fxt_cursor.png")); files.append("fxt_cursor.png")
    rips = []
    for k in range(5):
        im = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
        if k:
            r = 3 + k * 3.5
            ImageDraw.Draw(im).ellipse((20 - r, 20 - r, 20 + r, 20 + r), outline=(249, 115, 22, 255), width=3)
        n = f"fxt_rip{k}.png"
        im.save(os.path.join(HERE, n)); rips.append(n)
    files += rips

    def btn(name, text, w, h, fill):
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dd = ImageDraw.Draw(im)
        dd.rounded_rectangle((0, 0, w - 1, h - 1), 6, fill=fill, outline=(255, 255, 255, 255), width=1)
        dd.text((w // 2, h // 2 - 1), text, font=font(16, True), fill=(255, 255, 255, 255), anchor="mm")
        im.save(os.path.join(HERE, name)); files.append(name)
    btn("fxb_minus.png", "-", 30, 24, (71, 85, 105, 255))
    btn("fxb_plus.png", "+", 30, 24, (71, 85, 105, 255))
    btn("fxb_off.png", "OFF", 66, 24, (127, 29, 29, 255))
    btn("fxb_on.png", "ON", 66, 24, (21, 128, 61, 255))
    btn("fxb_restart.png", "Restart the 10 students", 230, 28, (3, 105, 161, 255))
    return files, tiles, rips


def rows_java():
    return "\n".join(f"    case {i}: rx = {x}; ry = {y}; rk = {k}; rn = {SI[n]}; break;" for i, (x, y, k, n) in enumerate(ROWS))


FN = {}

FN["rowData"] = """switch (sRow[ci]) {
@ROWS@
  default: rx = 450; ry = 520; rk = 9; rn = 0; break;
}
return true;"""

FN["beginRow"] = """rowData();
if (sRow[ci] == 3 && sFail[ci]) { rx = 322; ry = 424; }
sKind[ci] = rk; sNext[ci] = rn;
sX0[ci] = sCx[ci]; sY0[ci] = sCy[ci]; sTx[ci] = rx; sTy[ci] = ry;
double d = Math.sqrt((rx - sCx[ci]) * (rx - sCx[ci]) + (ry - sCy[ci]) * (ry - sCy[ci]));
sMv[ci] = 0.4 + d / 1100.0; sT0[ci] = time(); sMode[ci] = 1;
return true;"""

FN["startStudent"] = """sPersona[ci] = randomTrue(0.5) ? 1 : 2;
sNeed[ci] = baseTurns + (sPersona[ci] == 1 ? lazyExtraTurns : 0);
sPass[ci] = sPersona[ci] == 1 ? passProbLazy : passProbPerfectionist;
sDone[ci] = 0; sClk[ci] = 0; sAtt[ci] = 0; sBg[ci] = false; sFail[ci] = false; sAb[ci] = false;
sStart[ci] = time(); sScr[ci] = @LANDING@; sCx[ci] = 450; sCy[ci] = 520; sRip[ci] = 0; sRow[ci] = 0;
sAct[ci] = 7; sStat[ci] = "arrived, opens the game"; nArrived++;
beginRow();
return true;"""

FN["restartCohort"] = """for (int k = 0; k < 10; k++) {
  sMode[k] = 0; sScr[k] = @IDLE@; sAct[k] = 0; sStat[k] = "not arrived yet"; sRip[k] = 0; sCx[k] = -9000; sCy[k] = -9000;
  sDone[k] = 0; sNeed[k] = 0; sAtt[k] = 0; sPersona[k] = 0;
}
busy[0] = 0; busy[1] = 0; busy[2] = 0;
nextIdx = 0; nextArr = time() + 1.0; cohortEnd = -1; cohort++;
return true;"""

FN["request"] = """sPool[ci] = rqPool; sDur[ci] = rqSec; sTq[ci] = time(); sMode[ci] = 4;
sAct[ci] = rqPool == 0 ? 1 : (rqPool == 1 ? 3 : 5);
sStat[ci] = rqPool == 0 ? "logging in: auth worker" : (rqPool == 1 ? "asking the AI team: waiting for LLM slot" : "submitting code: waiting for sandbox");
return true;"""

FN["startService"] = """double comp = Math.max(0.5, timeCompression);
int p = sPool[ci];
busy[p]++; sMode[ci] = 5; sT[ci] = time() + sDur[ci] / comp;
double w = (time() - sTq[ci]) * comp;
if (p == 1) { avgLlmWait = avgLlmWait == 0 ? w : 0.9 * avgLlmWait + 0.1 * w; sAct[ci] = 4; sStat[ci] = String.format("LLM call %.0f s (queued %.0f s)", sDur[ci], w); }
else if (p == 2) { avgSbxWait = avgSbxWait == 0 ? w : 0.9 * avgSbxWait + 0.1 * w; sAct[ci] = 6; sStat[ci] = String.format("sandbox runs tests %.0f s (queued %.0f s)", sDur[ci], w); }
else { sAct[ci] = 1; sStat[ci] = "auth worker checks password"; }
return true;"""

FN["dispatch"] = """int save = ci;
for (int p = 0; p < 3; p++) {
  int cap = p == 0 ? authWorkers : (p == 1 ? llmSlots : numSandboxWorkers);
  while (busy[p] < cap) {
    int best = -1; double bt = 1e18;
    for (int k = 0; k < 10; k++) if (sMode[k] == 4 && sPool[k] == p && sTq[k] < bt) { bt = sTq[k]; best = k; }
    if (best < 0) break;
    ci = best; startService();
  }
}
ci = save;
return true;"""

FN["goClose"] = """sRow[ci] = 99; sX0[ci] = sCx[ci]; sY0[ci] = sCy[ci]; sTx[ci] = @CLOSE_X@; sTy[ci] = @CLOSE_Y@;
sMv[ci] = 0.9; sT0[ci] = time(); sMode[ci] = 1;
return true;"""

FN["abandonNow"] = """sAb[ci] = true; nAband++; sAct[ci] = 9; sStat[ci] = "LEFT: waited too long, closes the tab";
goClose();
return true;"""

FN["bgThink"] = """double comp = Math.max(0.5, timeCompression);
double th = triangular(20, 45, 90);
sMode[ci] = 3; sTk[ci] = 2; sT[ci] = time() + Math.max(0.3, th / comp); sAct[ci] = 2;
sStat[ci] = String.format("chatting in the background, turn %d/%d", sDone[ci] + 1, sNeed[ci]);
return true;"""

FN["afterService"] = """double comp = Math.max(0.5, timeCompression);
double t = time();
int p = sPool[ci];
sMode[ci] = 3; sTk[ci] = 0; sT[ci] = t + 0.7;
if (p == 0) {
  if (randomTrue(loginSuccessProb)) { sFail[ci] = false; sScr[ci] = sNext[ci]; sRow[ci] = 4; sStat[ci] = "logged in"; sAct[ci] = 7; }
  else {
    nLoginRetry++; sFail[ci] = true; sScr[ci] = @LOGINERR@;
    double rt = triangular(10, 20, 40);
    sT[ci] = t + Math.max(1.5, rt / comp); sStat[ci] = String.format("login failed, retries in %.0f s", rt); sAct[ci] = 7;
  }
} else if (p == 1) {
  double resp = (t - sReq[ci]) * comp; nTurns++; avgTurn = avgTurn == 0 ? resp : 0.9 * avgTurn + 0.1 * resp; sDone[ci]++;
  if (!sBg[ci]) {
    sScr[ci] = @CHATREPLY@; sClk[ci]++;
    if (sDone[ci] >= sNeed[ci]) { sRow[ci] = 13; }
    else if (sClk[ci] < Math.max(1, demoTurns)) { sRow[ci] = 11; }
    else { sBg[ci] = true; bgThink(); return true; }
    sStat[ci] = String.format("team replied (%.0f s), turn %d/%d", resp, sDone[ci], sNeed[ci]); sAct[ci] = 7;
  } else {
    if (sDone[ci] >= sNeed[ci]) { sBg[ci] = false; sRow[ci] = 13; sStat[ci] = "all turns done, opens GitHab"; sAct[ci] = 7; }
    else { bgThink(); return true; }
  }
} else {
  boolean ok = randomTrue(sPass[ci]) || sAtt[ci] >= 3;
  if (ok) { sScr[ci] = @ENDDAY@; sRow[ci] = 17; sStat[ci] = "tests PASS"; }
  else { sScr[ci] = @HELPREQ@; sRow[ci] = 19; nResubmit++; sStat[ci] = "tests FAIL, revising"; }
  sAct[ci] = 7;
}
return true;"""

FN["afterTimer"] = """switch (sTk[ci]) {
  case 0: beginRow(); break;
  case 2: sReq[ci] = time(); rqPool = 1; rqSec = triangular(4, 10, 25) * (budgetedContext ? 0.8 : 1.0); request(); break;
  case 3: goClose(); break;
  case 4: sRow[ci]++; beginRow(); break;
  default: beginRow(); break;
}
return true;"""

FN["onClick"] = """double comp = Math.max(0.5, timeCompression);
if (sRow[ci] == 99) {
  sScr[ci] = @CLOSED@; sMode[ci] = 6; sAct[ci] = sAb[ci] ? 9 : 8;
  sStat[ci] = sAb[ci] ? "left the game (abandoned)" : "finished and left the game";
  return true;
}
switch (sKind[ci]) {
  case 0: sScr[ci] = sNext[ci]; sRow[ci] = (sRow[ci] == 19) ? 16 : sRow[ci] + 1; sMode[ci] = 3; sTk[ci] = 0; sT[ci] = time() + 0.4; sAct[ci] = 7; sStat[ci] = "clicking through the game"; break;
  case 1: rqPool = 0; rqSec = triangular(0.05, 0.10, 0.25); request(); break;
  case 2: sReq[ci] = time(); rqPool = 1; rqSec = triangular(4, 10, 25) * (budgetedContext ? 0.8 : 1.0); request(); break;
  case 3: sAtt[ci]++; rqPool = 2; rqSec = triangular(20, 40, 90); request(); break;
  case 4: {
    double th = triangular(20, 45, 90);
    sMode[ci] = 3; sTk[ci] = 4; sT[ci] = time() + Math.max(0.8, th / comp); sAct[ci] = 2;
    sStat[ci] = String.format("reads the team's message, types (%.0f s)", th); break; }
  case 5: {
    nCompleted++; double sm = (time() - sStart[ci]) * comp / 60.0; avgSess = avgSess == 0 ? sm : 0.8 * avgSess + 0.2 * sm;
    sScr[ci] = sNext[ci]; sMode[ci] = 3; sTk[ci] = 3; sT[ci] = time() + 1.2; sAct[ci] = 8;
    sStat[ci] = String.format("finished in %.0f min, logs out", sm); break; }
  default: sMode[ci] = 3; sTk[ci] = 0; sT[ci] = time() + 0.5; break;
}
return true;"""

FN["stepStudent"] = """double t = time();
double comp = Math.max(0.5, timeCompression);
switch (sMode[ci]) {
  case 1: {
    double kk = Math.min(1.0, (t - sT0[ci]) / sMv[ci]);
    double e = kk * kk * (3 - 2 * kk);
    sCx[ci] = sX0[ci] + (sTx[ci] - sX0[ci]) * e; sCy[ci] = sY0[ci] + (sTy[ci] - sY0[ci]) * e - 14.0 * Math.sin(Math.PI * kk);
    if (kk >= 1.0) { sCx[ci] = sTx[ci]; sCy[ci] = sTy[ci]; sMode[ci] = 2; sT0[ci] = t; }
    break; }
  case 2: {
    double a = t - sT0[ci];
    sRip[ci] = 1 + (int)Math.min(3, a / 0.08);
    if (a >= 0.36) { sRip[ci] = 0; onClick(); }
    break; }
  case 3: if (t >= sT[ci]) afterTimer(); break;
  case 4: {
    double w = (t - sTq[ci]) * comp;
    double lim = sPool[ci] == 1 ? patienceSeconds : (sPool[ci] == 2 ? sandboxPatience : 1e9);
    if (w > lim) { if (sPool[ci] == 1) nAbLLM++; else if (sPool[ci] == 2) nAbSbx++; abandonNow(); }
    else if (hudTick == 0) sStat[ci] = String.format("%s %.0f s (patience %.0f)", sPool[ci] == 1 ? "waiting for LLM slot" : (sPool[ci] == 2 ? "waiting for sandbox" : "waiting for auth"), w, lim);
    break; }
  case 5: if (t >= sT[ci]) { busy[sPool[ci]]--; afterService(); } break;
  default: break;
}
return true;"""

FN["hudStrings"] = """double comp = Math.max(0.5, timeCompression);
double avgTurns = baseTurns + 0.5 * lazyExtraTurns;
double es = 13.0 * (budgetedContext ? 0.79 : 1.0);
double satLLM = llmSlots * 3600.0 / (avgTurns * es);
double satSbx = numSandboxWorkers * 3600.0 / (1.3 * 50.0);
double rhoL = 100.0 * user_arrival_rate * avgTurns * es / (3600.0 * llmSlots);
double rhoS = 100.0 * user_arrival_rate * 1.3 * 50.0 / (3600.0 * numSandboxWorkers);
pLbl[0] = String.format("%s: %.0f", "Arrival rate (students/h)", user_arrival_rate);
pLbl[1] = "LLM slots (llmPool): " + llmSlots;
pLbl[2] = "Sandbox workers: " + numSandboxWorkers;
pLbl[3] = "Auth workers: " + authWorkers;
pLbl[4] = "E1 budgeted context (Option B)";
pLbl[5] = String.format("LLM patience (s): %.0f", patienceSeconds);
pLbl[6] = String.format("Sandbox patience (s): %.0f", sandboxPatience);
pLbl[7] = String.format("Login success probability: %.2f", loginSuccessProb);
pLbl[8] = String.format("Tests pass prob, lazy: %.2f", passProbLazy);
pLbl[9] = String.format("Tests pass prob, perfectionist: %.2f", passProbPerfectionist);
pLbl[10] = "Base turns per session: " + baseTurns;
pLbl[11] = "Chat turns clicked on screen: " + demoTurns;
pLbl[12] = String.format("Playback speed: %.0fx real time", comp);
fx[0] = String.format("LLM limit: ~%.0f students/h  (%d slots, %.1f s calls, %.0f turns)", satLLM, llmSlots, es, avgTurns);
fx[1] = String.format("Sandbox limit: ~%.0f students/h  (%d worker%s)", satSbx, numSandboxWorkers, numSandboxWorkers == 1 ? "" : "s");
fx[2] = String.format("Predicted load at %.0f/h: LLM %.0f%%, sandbox %.0f%%", user_arrival_rate, rhoL, rhoS);
fx[3] = user_arrival_rate > Math.min(satLLM, satSbx) ? "Above the limit: expect students to abandon (paper: >5% from 45/h)" : "Below the limit: abandonment should stay near 0";
double tot = nCompleted + nAband;
double abPct = tot > 0 ? 100.0 * nAband / tot : 0;
double thr = realSec > 1 ? nCompleted * 3600.0 / realSec : 0;
fx[4] = String.format("Measured: LLM %.0f%%, sandbox %.0f%%, abandon %.1f%%", uLLM, uSbx, abPct);
fx[5] = String.format("Throughput %.1f/h, turn %.1f s, session %.1f min", thr, avgTurn, avgSess);
hdrTop = String.format("Cohort #%d    arrived %d/10    finished %d    left %d (LLM %d, sandbox %d)    login retries %d    resubmits %d    clock %.0f s real-equivalent",
  cohort, nextIdx, nCompleted, nAband, nAbLLM, nAbSbx, nLoginRetry, nResubmit, realSec);
for (int k = 0; k < 10; k++) {
  sHdr[k] = sMode[k] == 0 ? ("Student " + (k + 1) + "   waiting to arrive")
    : String.format("Student %d  %s   turn %d/%d   tries %d", k + 1, sPersona[k] == 1 ? "lazy" : "perfectionist", sDone[k], sNeed[k], sAtt[k]);
}
abandonPct = abPct;
return true;"""

FN["tick"] = """double t = time();
double comp = Math.max(0.5, timeCompression);
if (!started) { started = true; cohort = 0; restartCohort(); hudStrings(); }
realSec += 0.1 * comp;
if (nextIdx < 10 && t >= nextArr) {
  ci = nextIdx; startStudent(); nextIdx++;
  nextArr = t + exponential(Math.max(0.0001, user_arrival_rate / 3600.0 * comp));
}
for (ci = 0; ci < 10; ci++) stepStudent();
dispatch();
uAuth += (100.0 * busy[0] / Math.max(1, authWorkers) - uAuth) * 0.05;
uLLM += (100.0 * busy[1] / Math.max(1, llmSlots) - uLLM) * 0.05;
uSbx += (100.0 * busy[2] / Math.max(1, numSandboxWorkers) - uSbx) * 0.05;
int ql = 0, qs = 0, closed = 0;
for (int k = 0; k < 10; k++) { actCnt[k] = 0; }
for (int k = 0; k < 10; k++) {
  if (sMode[k] == 4 && sPool[k] == 1) ql++;
  if (sMode[k] == 4 && sPool[k] == 2) qs++;
  if (sMode[k] == 6) closed++;
  actCnt[sAct[k]]++;
}
qLLM = ql; qSbx = qs;
if (nextIdx >= 10 && closed == 10) {
  if (cohortEnd < 0) cohortEnd = t + 6.0; else if (t >= cohortEnd) restartCohort();
}
hudTick = (hudTick + 1) % 5;
if (hudTick == 0) hudStrings();
render();
return true;"""


def render_java():
    out = []
    for i in range(N):
        c, r = i % 5, i // 5
        px, py = COLX[c], ROWY[r] + HDR
        out.append(f"if (sMode[{i}] == 0 || sMode[{i}] == 6) {{ cur{i}.setPos(-3000, -3000); rip{i}.setPos(-3000, -3000); }}\n"
                   f"else {{ cur{i}.setPos({px} + sCx[{i}] * {K:.6f}, {py} + sCy[{i}] * {K:.6f});\n"
                   f"  if (sRip[{i}] > 0) rip{i}.setPos({px} + sTx[{i}] * {K:.6f} - 20, {py} + sTy[{i}] * {K:.6f} - 20); else rip{i}.setPos(-3000, -3000); }}")
    return "\n".join(out) + "\nreturn true;"


_next_id = [1796000000000]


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
					<PresentationFlag>false</PresentationFlag>
					<ShowLabel>false</ShowLabel>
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


def func(name, body, x, y):
    return f"""				<Function AccessType="default" StaticFunction="false">
					<ReturnModificator>RETURNS_VALUE</ReturnModificator>
					<ReturnType>{cd("boolean")}</ReturnType>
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
					<DrawMode>SHAPE_DRAW_2D3D</DrawMode>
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


def event_cyclic(name, action, period):
    return f"""				<Event>
					<Id>{nid()}</Id>
					<Name>{cd(name)}</Name>
					<X>845</X><Y>55</Y>
					<Label><X>10</X><Y>0</Y></Label>
					<PublicFlag>false</PublicFlag>
					<PresentationFlag>false</PresentationFlag>
					<ShowLabel>false</ShowLabel>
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


def time_plot(name, x, y, w, h, items, vmax=None):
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
    scale = f"<VerScaleToExpression>{cd(str(vmax or 1))}</VerScaleToExpression>\n\t\t\t\t\t<VerScaleType>AUTO</VerScaleType>"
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
							<Code>{cd("2")}</Code>
							<Unit Class="TimeUnits">{cd("SECOND")}</Unit>
						</RecurrenceCode>
					</RecurrenceProperties>
					<EmbeddedIcon>false</EmbeddedIcon>
					<Width>{w}</Width>
					<Height>{h}</Height>
					<BackgroundColor/>
					<BorderColor/>
					<ChartArea>
						<XOffset>48</XOffset>
						<YOffset>26</YOffset>
						<Width>{w - 66}</Width>
						<Height>{h - 92}</Height>
						<BackgroundColor>-1</BackgroundColor>
						<BorderColor>-16777216</BorderColor>
						<GridColor>-4144960</GridColor>
					</ChartArea>
					<Legend>
						<Place>SOUTH</Place>
						<TextColor>-16777216</TextColor>
						<Size>40</Size>
					</Legend>
					<Labels>
						<HorLabelsPosition>DEFAULT</HorLabelsPosition>
						<VerLabelsPosition>DEFAULT</VerLabelsPosition>
						<TextColor>-12566464</TextColor>
					</Labels>
					<ShowLegend>true</ShowLegend>
					<TimeWindowsMovementType>MOVEMENT_WITH_TIME</TimeWindowsMovementType>
					<TimeWindowUnits>MODEL_TIME_UNIT</TimeWindowUnits>
					{scale}
					<DrawLine>true</DrawLine>
					<Interpolation>LINEAR</Interpolation>
{di}					<SamplesToKeep>120</SamplesToKeep>
					<TimeWindowExpression>{cd("240")}</TimeWindowExpression>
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
							<Code>{cd("1")}</Code>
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
						<YOffset>26</YOffset>
						<Width>{w - 56}</Width>
						<Height>{h - 100}</Height>
						<BackgroundColor>-1</BackgroundColor>
						<BorderColor>-16777216</BorderColor>
						<GridColor>-12566464</GridColor>
					</ChartArea>
					<Legend>
						<Place>SOUTH</Place>
						<TextColor>-16777216</TextColor>
						<Size>48</Size>
					</Legend>
					<Labels>
						<HorLabelsPosition>DEFAULT</HorLabelsPosition>
						<VerLabelsPosition>DEFAULT</VerLabelsPosition>
						<TextColor>-12566464</TextColor>
					</Labels>
					<ShowLegend>true</ShowLegend>
{di}					<ScaleFromExpression>{cd("0")}</ScaleFromExpression>
					<ScaleToExpression>{cd("10")}</ScaleToExpression>
					<ScaleType>AUTO</ScaleType>
					<Bars>
						<Direction>UP</Direction>
						<RelativeWidth>0.8</RelativeWidth>
					</Bars>
    			</BarChart>
"""


def argb(r, g, b):
    return ((255 << 24) | (r << 16) | (g << 8) | b) - (1 << 32)


def arr(typ, n=N):
    if typ == "String":
        return "new String[]{" + ",".join(['""'] * n) + "}"
    return f"new {typ}[{n}]"


def main():
    files, tiles, rips = make_assets()
    s = open(SRC, encoding="utf-8").read()

    m = re.search(r"\t\t<!--   =========   Active Object Class   ========  -->\n\t\t<ActiveObjectClass>\n\t\t\t<Id>1794036812443</Id>.*?<CurrentLevel>1794036812447</CurrentLevel>\n", s, re.S)
    head = m.group(0)
    cls_id, lvl_id = nid(), nid()
    for old, new in (("1794036812443", cls_id), ("1794036812446", nid()), ("1794036812442", nid()),
                     ("1794036812444", nid()), ("1794036812447", lvl_id)):
        head = head.replace(old, str(new))
    head = head.replace("<![CDATA[Student]]>", "<![CDATA[UserJourney]]>", 1)

    scalars = [("started", "boolean", "false"), ("ci", "int", "0"), ("rx", "double", "0"), ("ry", "double", "0"),
               ("rk", "int", "0"), ("rn", "int", "0"), ("rqPool", "int", "0"), ("rqSec", "double", "0"),
               ("cohort", "int", "0"), ("nextIdx", "int", "0"), ("nextArr", "double", "1"), ("cohortEnd", "double", "-1"),
               ("realSec", "double", "0"), ("hudTick", "int", "0"),
               ("uAuth", "double", "0"), ("uLLM", "double", "0"), ("uSbx", "double", "0"), ("qLLM", "int", "0"), ("qSbx", "int", "0"),
               ("avgTurn", "double", "0"), ("avgLlmWait", "double", "0"), ("avgSbxWait", "double", "0"), ("avgSess", "double", "0"),
               ("abandonPct", "double", "0"),
               ("nArrived", "int", "0"), ("nCompleted", "int", "0"), ("nAband", "int", "0"), ("nAbLLM", "int", "0"),
               ("nAbSbx", "int", "0"), ("nLoginRetry", "int", "0"), ("nResubmit", "int", "0"), ("nTurns", "int", "0"),
               ("hdrTop", "String", '""')]
    arrays = [("sMode", "int[]", arr("int")), ("sRow", "int[]", arr("int")), ("sScr", "int[]", arr("int")),
              ("sRip", "int[]", arr("int")), ("sPool", "int[]", arr("int")), ("sAct", "int[]", arr("int")),
              ("sPersona", "int[]", arr("int")), ("sDone", "int[]", arr("int")), ("sNeed", "int[]", arr("int")),
              ("sClk", "int[]", arr("int")), ("sAtt", "int[]", arr("int")), ("sNext", "int[]", arr("int")),
              ("sKind", "int[]", arr("int")), ("sTk", "int[]", arr("int")), ("busy", "int[]", arr("int", 3)),
              ("actCnt", "int[]", arr("int", 10)),
              ("sCx", "double[]", arr("double")), ("sCy", "double[]", arr("double")), ("sX0", "double[]", arr("double")),
              ("sY0", "double[]", arr("double")), ("sTx", "double[]", arr("double")), ("sTy", "double[]", arr("double")),
              ("sT", "double[]", arr("double")), ("sT0", "double[]", arr("double")), ("sTq", "double[]", arr("double")),
              ("sDur", "double[]", arr("double")), ("sMv", "double[]", arr("double")), ("sPass", "double[]", arr("double")),
              ("sStart", "double[]", arr("double")), ("sReq", "double[]", arr("double")),
              ("sBg", "boolean[]", arr("boolean")), ("sFail", "boolean[]", arr("boolean")), ("sAb", "boolean[]", arr("boolean")),
              ("sStat", "String[]", arr("String")), ("sHdr", "String[]", arr("String")),
              ("pLbl", "String[]", arr("String", 13)), ("fx", "String[]", arr("String", 6))]
    vx = ""
    for i, (n, t, v) in enumerate(scalars + arrays):
        vx += var(n, t, v, 15 + 180 * (i // 14), 15 + 25 * (i % 14))
    params = (param("user_arrival_rate", "double", "40", 15, 400, 120) + param("budgetedContext", "boolean", "false", 15, 425, 1)
              + param("patienceSeconds", "double", "120", 15, 450, 600) + param("sandboxPatience", "double", "300", 15, 475, 600)
              + param("timeCompression", "double", "8", 15, 500, 60) + param("demoTurns", "int", "3", 15, 525, 34)
              + param("llmSlots", "int", "5", 195, 400, 12) + param("authWorkers", "int", "2", 195, 425, 4)
              + param("numSandboxWorkers", "int", "1", 195, 450, 4) + param("loginSuccessProb", "double", "0.94", 195, 475, 1)
              + param("passProbLazy", "double", "0.70", 195, 500, 1) + param("passProbPerfectionist", "double", "0.80", 195, 525, 1)
              + param("baseTurns", "int", "30", 375, 400, 60) + param("lazyExtraTurns", "int", "4", 375, 425, 10))

    tok = {"@ROWS@": rows_java(), "@LANDING@": SI["landing"], "@IDLE@": IDLE, "@CLOSED@": CLOSED,
           "@CLOSE_X@": CLOSE_X, "@CLOSE_Y@": CLOSE_Y, "@LOGINERR@": SI["loginerr"], "@CHATREPLY@": SI["chatreply"],
           "@ENDDAY@": SI["endday"], "@HELPREQ@": SI["helpreq"]}
    FN["render"] = render_java()
    order = ["rowData", "beginRow", "startStudent", "restartCohort", "request", "startService", "dispatch", "goClose",
             "abandonNow", "bgThink", "afterService", "afterTimer", "onClick", "stepStudent", "hudStrings", "render", "tick"]
    fx = ""
    for i, k in enumerate(order):
        body = FN[k]
        for a, b in tok.items():
            body = body.replace(a, str(b))
        fx += func(k, body, 560, 15 + 25 * i)

    events = event_cyclic("eTick", "tick();", 0.1)

    W = argb(255, 255, 255); CY = argb(125, 211, 252); GR = argb(134, 239, 172); GY = argb(148, 163, 184); BK = -16777216
    pres = image_shape("bg", 0, 0, CW, CH, ["fxb_bg.png"])
    for i in range(N):
        c, r = i % 5, i // 5
        px, py = COLX[c], ROWY[r] + HDR
        pres += image_shape(f"pg{i}", px, py, TW, TH, tiles, f"sScr[{i}]")
        pres += text_shape(f"th{i}", px + 4, ROWY[r] + 3, f"sHdr[{i}]", 10, BK, bold=True)
        pres += text_shape(f"ts{i}", px + 4, py + TH + 4, f"sStat[{i}]", 10, W,
                           color_code=f"sAct[{i}] == 9 ? red : (sAct[{i}] == 3 || sAct[{i}] == 5 ? orange : (sAct[{i}] == 8 ? green : white))")
        pres += image_shape(f"rip{i}", -3000, -3000, 40, 40, rips, f"sRip[{i}]")
        pres += image_shape(f"cur{i}", -3000, -3000, 16, 24, ["fxt_cursor.png"])
    pres += text_shape("tTop", 8, 472, "hdrTop", 11, CY, bold=True)

    for r, (lbl, var_, step, lo, hi, fmt) in enumerate(PARAMS):
        y = ROW0_Y + r * ROW_H
        pres += text_shape(f"pl{r}", 14, y + 3, f"pLbl[{r}]", 12, W)
        if var_ == "budgetedContext":
            pres += image_shape("btnE1", 478, y, 66, 24, ["fxb_off.png", "fxb_on.png"], "budgetedContext ? 1 : 0",
                                "budgetedContext = !budgetedContext; hudStrings();")
            continue
        typ_int = fmt == "%d"
        dn = f"{var_} = Math.max({lo}, {var_} - {step}); hudStrings();" if not typ_int else f"{var_} = (int)Math.max({lo}, {var_} - {step}); hudStrings();"
        up = f"{var_} = Math.min({hi}, {var_} + {step}); hudStrings();" if not typ_int else f"{var_} = (int)Math.min({hi}, {var_} + {step}); hudStrings();"
        pres += image_shape(f"bm{r}", 440, y, 30, 24, ["fxb_minus.png"], None, dn)
        pres += image_shape(f"bp{r}", 478, y, 30, 24, ["fxb_plus.png"], None, up)
    ey = ROW0_Y + len(PARAMS) * ROW_H + 6
    pres += text_shape("fxh", 14, ey, '"EFFECT OF THE CURRENT SETTINGS (paper utilization law)"', 12, CY, bold=True)
    for j in range(6):
        pres += text_shape(f"fx{j}", 14, ey + 20 + j * 17, f"fx[{j}]", 11,
                           W if j != 3 else GR, color_code=("abandonPct > 5 || " + "user_arrival_rate > 43" + " ? orange : green") if j == 3 else None)
    pres += image_shape("btnRestart", 320, PANEL_Y + 4, 230, 28, ["fxb_restart.png"], None,
                        "for (int k = 0; k < 10; k++) { sMode[k] = 0; } restartCohort(); hudStrings();")

    cx0, cy0 = 580, PANEL_Y + 8
    cw, chh = 458, 244
    pres += time_plot("plUtil", cx0, cy0, cw, chh, [("Auth %", "uAuth", argb(100, 100, 100)), ("LLM pool %", "uLLM", argb(37, 99, 235)),
                                                    ("Sandbox %", "uSbx", argb(220, 38, 38))], 100)
    pres += time_plot("plQueue", cx0 + cw + 8, cy0, cw, chh, [("LLM queue", "qLLM", argb(37, 99, 235)), ("Sandbox queue", "qSbx", argb(220, 38, 38))], 10)
    pres += time_plot("plResp", cx0, cy0 + chh + 6, cw, chh, [("Turn response s", "avgTurn", argb(21, 128, 61)), ("LLM wait s", "avgLlmWait", argb(234, 88, 12)),
                                                            ("Sandbox wait s", "avgSbxWait", argb(147, 51, 234))])
    pres += bar_chart("barAct", cx0 + cw + 8, cy0 + chh + 6, cw, chh, [
        ("Login", "actCnt[1]", argb(100, 116, 139)), ("Reading", "actCnt[2]", argb(148, 163, 184)),
        ("LLM queue", "actCnt[3]", argb(251, 146, 60)), ("LLM call", "actCnt[4]", argb(37, 99, 235)),
        ("Sbx queue", "actCnt[5]", argb(250, 204, 21)), ("Sbx run", "actCnt[6]", argb(220, 38, 38)),
        ("Clicking", "actCnt[7]", argb(52, 211, 153)), ("Done", "actCnt[8]", argb(21, 128, 61)), ("Left", "actCnt[9]", argb(127, 29, 29))])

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
    names = ["user_arrival_rate", "budgetedContext", "patienceSeconds", "sandboxPatience", "timeCompression", "demoTurns", "llmSlots",
             "authWorkers", "numSandboxWorkers", "loginSuccessProb", "passProbLazy", "passProbPerfectionist", "baseTurns", "lazyExtraTurns"]
    plist = "".join(f"\t\t\t\t<Parameter>\n\t\t\t\t\t<ParameterName><![CDATA[{n}]]></ParameterName>\n\t\t\t\t</Parameter>\n" for n in names)
    exp = re.sub(r"<Parameters>.*?</Parameters>", lambda _: "<Parameters>\n" + plist + "\t\t\t</Parameters>", exp, flags=re.S)
    exp = exp.replace('ActiveObjectClassId="1794036250515"', f'ActiveObjectClassId="{cls_id}"')
    exp = exp.replace("1794036250521", str(nid())).replace("1794036250523", str(nid()))
    exp = exp.replace("Exp1_Baseline", "Exp4_UserJourney")
    exp = exp.replace("FixItWithScrum : Simulation", "Fix it with Scrum : 10 students")
    exp = exp.replace("<![CDATA[FixItWithScrum]]>", "<![CDATA[ ]]>")
    exp = exp.replace("<X>50</X><Y>30</Y>", "<X>1480</X><Y>990</Y>")
    exp = exp.replace("<Size>24</Size>", "<Size>4</Size>")
    exp = exp.replace("<FinalTime><![CDATA[86400.0]]></FinalTime>", "<FinalTime><![CDATA[7200.0]]></FinalTime>")
    exp = exp.replace("<FinalDate><![CDATA[1794096000000]]></FinalDate>", "<FinalDate><![CDATA[1794016800000]]></FinalDate>")

    allfiles = files
    res = "\t<ModelResources>\n" + "".join(f"""\t\t<Resource>
\t\t\t<Id>{nid()}</Id>
\t\t\t<Path>{cd(f)}</Path>
\t\t\t<ReferencedFromUserCode>false</ReferencedFromUserCode>
\t\t\t<Location>FILE_SYSTEM</Location>
\t\t</Resource>
""" for f in allfiles) + "\t</ModelResources>\n"

    s = s.replace("\t</ActiveObjectClasses>\n", cls + "\t</ActiveObjectClasses>\n", 1)
    s = s.replace("\t</Experiments>\n", exp + "\t</Experiments>\n" + res, 1)
    s = s.replace("<Name><![CDATA[FixItWithScrum-new]]></Name>", "<Name><![CDATA[FixItWithScrum-UserJourney-v2]]></Name>", 1)
    open(OUT, "w", encoding="utf-8", newline="\n").write(s)
    print("wrote", OUT, len(s), "bytes;", len(allfiles), "image files")


if __name__ == "__main__":
    main()
