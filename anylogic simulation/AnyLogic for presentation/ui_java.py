"""Java for the presentation layer of the v3 model: spotlight tiles, HUD strings, tick loop, Swing control window."""

SCREENS = ["landing", "login", "loginerr", "herb", "team", "project", "newrun", "quiz", "chat", "chatreply",
           "github", "code", "passed", "helpreq", "endday", "grade", "closed", "idle", "chattype0", "chattype1", "chattype2", "chatwait"]
S = {n: i for i, n in enumerate(SCREENS)}
ORDER = [S[n] for n in ("landing", "login", "herb", "team", "project", "newrun", "quiz", "chat",
                        "github", "code", "passed", "helpreq", "endday", "grade")]
# page-pixel position of the button that leaves each screen
BTN = {"landing": (775, 23), "login": (322, 402), "loginerr": (322, 424), "herb": (653, 450), "team": (655, 451),
       "project": (643, 451), "newrun": (239, 362), "quiz": (450, 313), "chat": (847, 558), "chatreply": (847, 558),
       "github": (245, 295), "code": (415, 373), "passed": (410, 390), "helpreq": (410, 374), "endday": (415, 308),
       "grade": (850, 22), "closed": (450, 300), "idle": (450, 300), "chattype0": (847, 558), "chattype1": (847, 558), "chattype2": (847, 558), "chatwait": (847, 558)}
CLOSE_X, CLOSE_Y = 875, -62
CHAT_BOX = (575, 558)
NT = 10   # spotlight tiles

TILE_VARS = [  # name, type, init
    ("tSlot", "int[]", "new int[100]"), ("tId", "int[]", "new int[100]"), ("tShown", "int[]", "new int[100]"),
    ("tNext", "int[]", "new int[100]"), ("tMode", "int[]", "new int[100]"), ("tRip", "int[]", "new int[100]"),
    ("tLastPh", "int[]", "new int[100]"),
    ("tCx", "double[]", "new double[100]"), ("tCy", "double[]", "new double[100]"), ("tFx", "double[]", "new double[100]"),
    ("tFy", "double[]", "new double[100]"), ("tTx", "double[]", "new double[100]"), ("tTy", "double[]", "new double[100]"),
    ("tT0", "double[]", "new double[100]"), ("tDur", "double[]", "new double[100]"), ("tHold", "double[]", "new double[100]"),
    ("tEnd", "double[]", "new double[100]"),
    ("tClickReq", "boolean[]", "new boolean[100]"), ("tClkX", "double[]", "new double[100]"), ("tClkY", "double[]", "new double[100]"),
    ("tHdr", "String[]", 'new String[]{"","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","",""}'), ("tStat", "String[]", 'new String[]{"","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","","",""}'),
    ("tCol", "int[]", "new int[100]"),
    ("ordPos", "int[]", "new int[22]"), ("btnX", "double[]", "new double[22]"), ("btnY", "double[]", "new double[22]"),
    ("actCnt", "int[]", "new int[10]"),
    ("mNow", "String[]", 'new String[]{"","","","","","","","","","","","","",""}'),
    ("mRef", "String[]", 'new String[]{"","","","","","","","","","","","","",""}'),
    ("fx", "String[]", 'new String[]{"","","",""}'),
    ("hdrTop", "String", '""'), ("hdrSub", "String", '""'), ("refNote", "String", '""'), ("hudMini", "String", '""'),
    ("speed", "double", "120"), ("fastMode", "boolean", "false"),
    ("cmdRestart", "boolean", "false"), ("cmdBatch", "int", "0"), ("cmdSpeed", "boolean", "true"),
    ("lastRender", "double", "0"), ("lastHud", "double", "0"),
    ("ctlSync", "java.util.ArrayList<Runnable>", "new java.util.ArrayList<Runnable>()"),
    ("histModel", "javax.swing.table.DefaultTableModel", "null"),
    ("ck", "int", "0"), ("nowMs", "double", "0"), ("hopX", "double", "0"), ("hopY", "double", "0"), ("hopDur", "double", "300"),
    ("hopNext", "int", "-1"), ("blkTxt", "String[]", 'new String[]{' + ",".join('""' for _ in range(21)) + '}'), ("blkCol", "int[]", "new int[21]"), ("poolTxt", "String[]", 'new String[]{"","",""}'), ("tier", "int", "1"), ("tileCount", "int", "10"), ("dedicated", "boolean", "false"), ("cmdView", "boolean", "true"), ("tHdrS", "String[]", 'new String[]{'+",".join('""' for _ in range(100))+'}'), ("autoRestart", "boolean", "true"), ("doneWall", "double", "0"), ("ordSh", "int", "0"), ("batchReps", "int", "10"),
]
STATIC_VARS = [("ctrlFrame", "javax.swing.JFrame", "null")]

FN = {}   # name -> (return type, body)

FN["initTables"] = ("boolean", """int[] ord = {%ORDER%};
for (int i = 0; i < 22; i++) ordPos[i] = -1;
for (int i = 0; i < ord.length; i++) ordPos[ord[i]] = i;
double[] bx = {%BX%};
double[] by = {%BY%};
for (int i = 0; i < 22; i++) { btnX[i] = bx[i]; btnY[i] = by[i]; }
ordPos[%CHATREPLY%] = ordPos[%CHAT%];
for (int i = %CHATTYPE0%; i < 22; i++) ordPos[i] = ordPos[%CHAT%];
for (int k = 0; k < 100; k++) { tSlot[k] = -1; tId[k] = 0; tShown[k] = %IDLE%; tNext[k] = -1; tMode[k] = 0; tRip[k] = 0; tCx[k] = 450; tCy[k] = 520; tHold[k] = 0; tEnd[k] = 0; tClickReq[k] = false; tLastPh[k] = 0; tHdr[k] = "waiting for a student"; tStat[k] = ""; tCol[k] = 0; }
return true;""")

FN["wantScreen"] = ("int", """int sl = tSlot[ck];
int ph = sPh[sl];
switch (ph) {
  case 1: case 2: return %LOGIN%;
  case 3: return %LOGINERR%;
  case 4:
    if (sDone[sl] == 0) {
      double f = (tt - sThinkT0[sl]) / Math.max(1.0, sThinkD[sl]);
      return f < 0.15 ? %HERB% : (f < 0.30 ? %TEAM% : (f < 0.45 ? %PROJECT% : (f < 0.60 ? %NEWRUN% : (f < 0.75 ? %QUIZ% : %CHAT%))));
    }
    return %CHATREPLY%;
  case 5: case 6: return %CHATWAIT%;
  case 7: return %CHATTYPE0% + ((int) (nowMs / 350.0)) % 3;
  case 8: case 9: return %PASSED%;
  case 10: return %HELPREQ%;
  case 11: case 12: return %GRADE%;
  default: return %CLOSED%;
}""")

FN["pickStudent"] = ("int", """int best = -1, bestId = Integer.MAX_VALUE;
for (int s = 0; s < %MAXA%; s++) {
  if (!sAlive[s] || sId[s] >= bestId) continue;
  boolean shown = false;
  for (int j = 0; j < 100; j++) if (tSlot[j] == s && tId[j] == sId[s]) { shown = true; break; }
  if (!shown) { best = s; bestId = sId[s]; }
}
return best;""")

FN["statusText"] = ("boolean", """int sl = tSlot[ck];
int ph = sPh[sl];
double w = Math.max(0, tt - sQT[sl]);
String d = sDone[sl] + "/" + sNeed[sl];
switch (ph) {
  case 1: tStat[ck] = String.format("waiting for an auth worker %.0f s", w); tCol[ck] = 1; break;
  case 2: tStat[ck] = "logging in (auth worker)"; tCol[ck] = 0; break;
  case 3: tStat[ck] = "login failed, will retry"; tCol[ck] = 1; break;
  case 4: tStat[ck] = "reading the team's message, typing (turn " + (sDone[sl] + 1) + "/" + sNeed[sl] + ")"; tCol[ck] = 0; break;
  case 5: tStat[ck] = "building the E1 context"; tCol[ck] = 0; break;
  case 6: tStat[ck] = String.format("waiting for an LLM slot %.0f s", w); tCol[ck] = 1; break;
  case 7: tStat[ck] = "AI team answering (LLM call), turn " + (sDone[sl] + 1) + "/" + sNeed[sl]; tCol[ck] = 0; break;
  case 8: tStat[ck] = String.format("waiting for a sandbox worker %.0f s", w); tCol[ck] = 1; break;
  case 9: tStat[ck] = "autograding: hidden tests running (try " + sAtt[sl] + ")"; tCol[ck] = 0; break;
  case 10: tStat[ck] = "tests failed: team revises the solution"; tCol[ck] = 1; break;
  case 11: tStat[ck] = "computing the final score (E2)"; tCol[ck] = 0; break;
  case 12: tStat[ck] = "finished: score shown, leaves"; tCol[ck] = 2; break;
  case 13: tStat[ck] = "LEFT: waited too long, closes the tab"; tCol[ck] = 3; break;
  default: tStat[ck] = ""; tCol[ck] = 0; break;
}
String[] sws = {"", "auth wait", "login", "retry", "typing", "context", "LLM wait", "LLM call", "sbx wait", "tests", "revise", "score", "done", "left"};
tHdrS[ck] = "#" + tId[ck] + " " + sws[Math.max(0, Math.min(13, ph))];
tHdr[ck] = "#" + tId[ck] + "  " + (sPersona[sl] == 1 ? "lazy" : "perfectionist") + "   turn " + d + "   tries " + sAtt[sl];
return true;""")

FN["startHop"] = ("boolean", """tFx[ck] = tCx[ck]; tFy[ck] = tCy[ck]; tTx[ck] = hopX; tTy[ck] = hopY;
tT0[ck] = nowMs; tDur[ck] = hopDur; tMode[ck] = 1; tNext[ck] = hopNext;
return true;""")

FN["tileStep"] = ("boolean", """int sl = tSlot[ck];
if (sl < 0) {
  if (dedicated) {
    int ds = idSlot[ck + 1];
    if (ds >= 0 && sId[ds] == ck + 1) {
      tSlot[ck] = ds; tId[ck] = ck + 1; tShown[ck] = %LANDING%; tNext[ck] = -1; tMode[ck] = 0; tRip[ck] = 0;
      tCx[ck] = 450; tCy[ck] = 520; tLastPh[ck] = 0; tEnd[ck] = 0; tClickReq[ck] = false;
    } else { tShown[ck] = %IDLE%; tHdr[ck] = "#" + (ck + 1) + "  waiting to arrive"; tHdrS[ck] = "#" + (ck + 1) + " not here yet"; tStat[ck] = ""; tCol[ck] = 0; }
  } else if (nowMs >= tHold[ck]) {
    int p = pickStudent();
    if (p >= 0) {
      tSlot[ck] = p; tId[ck] = sId[p]; tShown[ck] = %LANDING%; tNext[ck] = -1; tMode[ck] = 0; tRip[ck] = 0;
      tCx[ck] = 450; tCy[ck] = 520; tLastPh[ck] = 0; tEnd[ck] = 0; tClickReq[ck] = false;
    } else { tShown[ck] = %IDLE%; tHdr[ck] = "waiting for a student"; tHdrS[ck] = ""; tStat[ck] = ""; }
  }
  return true;
}
boolean gone = sId[sl] != tId[ck];
int want;
if (gone) { want = %CLOSED%; tStat[ck] = "left the game"; tCol[ck] = 2; }
else { want = wantScreen(); statusText(); }
if (!gone) {
  int ph = sPh[sl];
  if (ph != tLastPh[ck]) {
    boolean onChat = tShown[ck] == %CHAT% || tShown[ck] == %CHATREPLY% || tShown[ck] >= %CHATTYPE0%;
    if (!onChat) { }
    else if ((ph == 5 || ph == 6 || ph == 7) && tLastPh[ck] == 4) { tClickReq[ck] = true; tClkX[ck] = btnX[%CHAT%]; tClkY[ck] = btnY[%CHAT%]; }
    else if (ph == 4 && sDone[sl] > 0) { tClickReq[ck] = true; tClkX[ck] = %CBX%; tClkY[ck] = %CBY%; }
    tLastPh[ck] = ph;
  }
  if ((ph == 12 || ph == 13) && tEnd[ck] == 0) tEnd[ck] = nowMs;
  if (ph == 12 && ((tShown[ck] == %GRADE% && nowMs - tEnd[ck] > 1500) || tShown[ck] == %CLOSED%)) want = %CLOSED%;
}
if (tMode[ck] == 1) {
  double pr = Math.min(1.0, (nowMs - tT0[ck]) / tDur[ck]);
  double e = pr * pr * (3 - 2 * pr);
  tCx[ck] = tFx[ck] + (tTx[ck] - tFx[ck]) * e; tCy[ck] = tFy[ck] + (tTy[ck] - tFy[ck]) * e - 10.0 * Math.sin(Math.PI * pr);
  if (pr >= 1.0) { tCx[ck] = tTx[ck]; tCy[ck] = tTy[ck]; tMode[ck] = 2; tT0[ck] = nowMs; tRip[ck] = 1; }
} else if (tMode[ck] == 2) {
  double a = nowMs - tT0[ck];
  tRip[ck] = 1 + (int) Math.min(3, a / 60.0);
  if (a >= 240) { tRip[ck] = 0; tMode[ck] = 0; if (tNext[ck] >= 0) { tShown[ck] = tNext[ck]; tNext[ck] = -1; } }
} else {
  int sh = tShown[ck];
  if (tClickReq[ck]) {
    tClickReq[ck] = false; hopX = tClkX[ck]; hopY = tClkY[ck]; hopDur = 220; hopNext = -1; startHop();
  } else if (want != sh) {
    boolean famS = sh == %CHAT% || sh == %CHATREPLY% || sh >= %CHATTYPE0%;
    boolean famW = want == %CHAT% || want == %CHATREPLY% || want >= %CHATTYPE0%;
    if (famS && famW) { tShown[ck] = want; }
    else {
      int nx; double bxx = btnX[sh], byy = btnY[sh]; int behind = 1;
      if (want == %CLOSED%) { nx = %CLOSED%; bxx = %CLOSE_X%; byy = %CLOSE_Y%; }
      else if (want == %LOGINERR% || sh == %LOGINERR% || ordPos[sh] < 0 || ordPos[want] < ordPos[sh]) { nx = want; }
      else { ordSh = sh; nx = ord2(); behind = ordPos[want] - ordPos[sh]; }
      if (famS && nx == %GITHUB%) { bxx = 300; byy = 52; }
      if (behind >= 3) { tShown[ck] = want; }
      else { hopX = bxx; hopY = byy; hopDur = Math.max(80.0, 300.0 / behind); hopNext = nx; startHop(); }
    }
  }
}
if (!dedicated && want == %CLOSED% && tShown[ck] == %CLOSED% && tMode[ck] == 0) {
  if (tHold[ck] == 0 || tHold[ck] < nowMs - 100000) tHold[ck] = nowMs + 2200;
  if (nowMs >= tHold[ck]) { tSlot[ck] = -1; tHold[ck] = 0; tShown[ck] = %IDLE%; tHdr[ck] = "waiting for a student"; tHdrS[ck] = ""; tStat[ck] = ""; }
}
return true;""")

FN["ord2"] = ("int", """int[] ord = {%ORDER%};
return ord[ordPos[ordSh] + 1];""")

FN["computeTier"] = ("boolean", """int pp = population;
int t = (pp >= 1 && pp <= 10) ? 1 : ((pp >= 1 && pp <= 24) ? 2 : ((pp >= 1 && pp <= 60) ? 3 : 4));
boolean ded = pp >= 1 && pp <= 100;
int cnt = ded ? pp : 100;
boolean ch = (t != tier || cnt != tileCount || ded != dedicated);
tier = t; tileCount = cnt; dedicated = ded;
return ch;""")

FN["tilesUpdate"] = ("boolean", """nowMs = System.currentTimeMillis();
for (ck = 0; ck < tileCount; ck++) tileStep();
%PLACE%
return true;""")

FN["hudStrings"] = ("boolean", """computeMetrics();
double comp = 0;
for (int k = 0; k < 10; k++) actCnt[k] = 0;
for (int s = 0; s < %MAXA%; s++) if (sAlive[s]) {
  int ph = sPh[s];
  actCnt[ph <= 3 ? 1 : (ph <= 5 ? 2 : (ph == 6 ? 3 : (ph == 7 ? 4 : (ph == 8 ? 5 : (ph == 9 ? 6 : (ph == 10 ? 7 : 8))))))]++;
}
actCnt[9] = nAband;
String[] fm = {"%.1f", "%.1f", "%.1f", "%.1f", "%.1f", "%.1f", "%.0f", "%.2f", "%.1f", "%.0f", "%.2f", "%.1f", "%.0f", "%.0f"};
for (int i = 0; i < 14; i++) mNow[i] = String.format(fm[i], mv[i]);
// paper reference values (Tables 1-3), only where the paper reports them
double[] r = new double[14]; java.util.Arrays.fill(r, Double.NaN);
boolean base = authWorkers == 2 && llmSlots == 5 && numSandboxWorkers == 1 && !budgetedContext && patienceSeconds == 120 && sandboxPatience == 300
  && loginSuccessProb == 0.94 && baseTurns == 30 && lazyExtraTurns == 4 && passProbLazy == 0.70 && passProbPerfectionist == 0.80;
boolean opt = authWorkers == 2 && patienceSeconds == 120 && sandboxPatience == 300 && loginSuccessProb == 0.94 && baseTurns == 30 && lazyExtraTurns == 4
  && passProbLazy == 0.70 && passProbPerfectionist == 0.80;
refNote = "";
if (paperMode && base) {
  int lam = (int) Math.round(user_arrival_rate);
  double[] t2m1 = {13.0,13.0,13.1,13.3,13.8,15.3,18.6,33.1,68.9,101.4,109.2,113.8,116.0,117.7,119.2,119.7};
  double[] t2m3 = {4.8,10.5,14.7,19.5,24.7,30.2,35.0,38.9,40.3,37.5,34.5,30.9,28.5,25.8,22.8,22.2};
  double[] t2m4 = {10.6,23.1,32.0,42.4,54.3,67.0,76.9,86.5,93.6,95.3,95.8,96.2,96.3,96.9,97.0,97.2};
  double[] t2m5 = {8.1,17.3,23.9,32.0,40.8,49.2,57.4,63.5,64.6,61.0,56.2,51.1,48.5,42.4,36.8,36.6};
  double[] t2m10 = {0.0,0.0,0.0,0.0,0.6,1.5,3.0,15.4,79.7,246.9,423.6,654.2,818.7,1011.6,1221.8,1313.1};
  double[] t2m11 = {0.00,0.00,0.00,0.00,0.10,0.21,0.36,1.65,7.74,21.83,34.24,47.30,54.93,62.46,69.48,71.57};
  if (lam % 5 == 0 && lam >= 5 && lam <= 80) {
    int i = lam / 5 - 1;
    r[0] = t2m1[i]; r[2] = t2m3[i]; r[3] = t2m4[i]; r[4] = t2m5[i]; r[9] = t2m10[i]; r[10] = t2m11[i];
    refNote = "Paper reference: Table 2, " + lam + " students/h";
    if (lam == 10) { r[0] = 13.0; r[1] = 37.3; r[2] = 9.99; r[3] = 22.2; r[4] = 16.8; r[6] = 1.5; r[7] = 0.03; r[8] = 6.2; r[12] = 15.0; r[13] = 76.6; refNote = "Paper reference: Experiment 1, 10 students/h"; }
    if (lam == 30) { r[1] = 38.9; r[6] = 12.2; }
    if (lam == 45) { r[1] = 67.2; r[6] = 48.6; }
    if (lam == 60) { r[1] = 89.9; r[6] = 53.9; }
  } else refNote = "No paper value at " + lam + "/h (Table 2 lists multiples of 5)";
} else if (paperMode && opt && Math.round(user_arrival_rate) == 60 && llmSlots == 7 && numSandboxWorkers == 2 && !budgetedContext) {
  r[0] = 42.1; r[1] = 52.5; r[2] = 58.2; r[3] = 92.1; r[4] = 48.1; r[6] = 51.4; r[9] = 0; r[10] = 0.00; refNote = "Paper reference: Table 1, Option A (7 LLM + 2 sandbox)";
} else if (paperMode && opt && Math.round(user_arrival_rate) == 60 && llmSlots == 6 && numSandboxWorkers == 2 && budgetedContext) {
  r[0] = 28.8; r[1] = 45.6; r[2] = 59.7; r[3] = 87.6; r[4] = 49.0; r[6] = 46.4; r[9] = 2.2; r[10] = 0.15; refNote = "Paper reference: Table 1, Option B (E1, 6 LLM + 2 sandbox)";
} else if (!paperMode) refNote = "Paper values are 24 h means: set students in run to 0 to compare";
else refNote = "Paper values exist for baseline settings or Options A and B";
String[] fr = {"%.1f", "%.1f", "%.2f", "%.1f", "%.1f", "%.1f", "%.1f", "%.2f", "%.1f", "%.1f", "%.2f", "%.1f", "%.1f", "%.1f"};
for (int i = 0; i < 14; i++) mRef[i] = Double.isNaN(r[i]) ? "-" : String.format(fr[i], r[i]);
// live counts for the process flowchart (block names as in the AnyLogic Main model)
int[] ph = new int[14];
for (int s = 0; s < %MAXA%; s++) if (sAlive[s]) ph[sPh[s]]++;
int[] map = {-1, 1, 2, 5, 6, 7, 8, 9, 13, 14, 17, 18};   // phase 1..11 -> block index (phase 3 = loginRetry, 4 = studentThink ...)
for (int i = 0; i < 21; i++) { blkTxt[i] = "-"; blkCol[i] = 0; }
blkTxt[0] = "arrived " + nSpawned;
blkTxt[1] = String.valueOf(ph[1]); blkTxt[2] = String.valueOf(ph[2]); blkTxt[4] = "retries " + nLoginRetry;
blkTxt[5] = String.valueOf(ph[3]); blkTxt[6] = String.valueOf(ph[4]); blkTxt[7] = String.valueOf(ph[5]);
blkTxt[8] = String.valueOf(ph[6]); blkTxt[9] = String.valueOf(ph[7]); blkTxt[10] = "turns " + nTurns;
blkTxt[12] = String.valueOf(nAbLLM); blkTxt[13] = String.valueOf(ph[8]); blkTxt[14] = String.valueOf(ph[9]);
blkTxt[16] = "resubmits " + nResub; blkTxt[17] = String.valueOf(ph[10]); blkTxt[18] = String.valueOf(ph[11]);
blkTxt[19] = String.valueOf(nCompleted); blkTxt[20] = String.valueOf(nAbSbx);
int[] cur = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11};
blkCol[1] = ph[1] > 0 ? 2 : 0; blkCol[2] = ph[2] > 0 ? 1 : 0; blkCol[5] = ph[3] > 0 ? 2 : 0; blkCol[6] = ph[4] > 0 ? 1 : 0;
blkCol[7] = ph[5] > 0 ? 1 : 0; blkCol[8] = ph[6] > 0 ? 2 : 0; blkCol[9] = ph[7] > 0 ? 1 : 0; blkCol[13] = ph[8] > 0 ? 2 : 0;
blkCol[14] = ph[9] > 0 ? 1 : 0; blkCol[17] = ph[10] > 0 ? 2 : 0; blkCol[18] = ph[11] > 0 ? 1 : 0;
blkCol[12] = nAbLLM > 0 ? 3 : 0; blkCol[20] = nAbSbx > 0 ? 3 : 0; blkCol[19] = nCompleted > 0 ? 4 : 0;
poolTxt[0] = String.format("authPool      %d / %d busy", busy[0], authWorkers);
poolTxt[1] = String.format("llmPool        %d / %d busy,  %d waiting", busy[1], llmSlots, qs.get(1).size());
poolTxt[2] = String.format("sandboxPool  %d / %d busy,  %d waiting", busy[2], numSandboxWorkers, qs.get(2).size());
// utilization law used by the paper (Section 5.2)
double avgTurns = baseTurns + 0.5 * lazyExtraTurns;
double es = budgetedContext ? 10.3 : 13.0;
double satL = llmSlots * 3600.0 / (avgTurns * es);
double satS = numSandboxWorkers * 3600.0 / (1.3 * 50.0);
fx[0] = String.format("LLM pool saturates near %.0f students/h  (%d slots x 3600 / (%.0f turns x %.1f s))", satL, llmSlots, avgTurns, es);
fx[1] = String.format("Sandbox saturates near %.0f students/h  (%d worker%s, 1.3 gradings x 50 s each)", satS, numSandboxWorkers, numSandboxWorkers == 1 ? "" : "s");
fx[2] = String.format("Current load %.0f students/h is %.0f%% of the LLM limit and %.0f%% of the sandbox limit", user_arrival_rate, 100.0 * user_arrival_rate / satL, 100.0 * user_arrival_rate / satS);
fx[3] = refNote;
double rel = Math.max(0, tt);
int hh = (int) (rel / 3600), mm = (int) ((rel % 3600) / 60), ss = (int) (rel % 60);
String mode = paperMode ? String.format("paper run, 24 h, %.0f min warm-up", warmupSeconds / 60.0) : (population + " students");
hdrTop = String.format("Run %d   %s at %.0f/h   sim clock %02d:%02d:%02d   %s", runNo, mode, user_arrival_rate, hh, mm, ss, runDone ? "COMPLETE" : "running");
int shown = 0; for (int k = 0; k < 100; k++) if (tSlot[k] >= 0) shown++;
hdrSub = String.format("%d in session   %d finished   %d left   %d not placed    showing %d of %d active students   speed %s",
  nAlive, nCompleted, nAband, nBlocked, shown, nAlive, fastMode ? "max" : String.format("%.0fx", speed));
hudMini = String.format("Run %d (%s): finished %d, left %d (%.2f%%), turn %.1f s, LLM %.1f%%, sandbox %.1f%%", runNo, runDone ? "complete" : "running", nCompleted, nAband, mv[10], mv[0], mv[3], mv[4]);
return true;""")

FN["pushHistory"] = ("boolean", """computeMetrics();
final Object[] row = new Object[]{runNo, paperMode ? "24 h" : String.valueOf(population), String.format("%.0f", user_arrival_rate),
  authWorkers + "/" + llmSlots + "/" + numSandboxWorkers, budgetedContext ? "on" : "off", nCompleted, String.format("%.2f", mv[10]),
  String.format("%.1f", mv[0]), String.format("%.1f", mv[1]), String.format("%.1f", mv[2]), String.format("%.1f", mv[3]), String.format("%.1f", mv[4]), useFixedSeed ? String.valueOf(lastSeed) : "random"};
if (histModel != null) { final javax.swing.table.DefaultTableModel hm = histModel; javax.swing.SwingUtilities.invokeLater(new Runnable() { public void run() { hm.addRow(row); } }); }
return true;""")

FN["runBatch"] = ("boolean", """int savedPop = population;
double[] acc = new double[14];
population = 0;
for (int rr = 0; rr < batchReps; rr++) {
  repIdx = rr; restartRun(); evUpTo = runLength; runEvents(); computeMetrics();
  for (int k = 0; k < 14; k++) acc[k] += mv[k] / batchReps;
}
for (int k = 0; k < 14; k++) mv[k] = acc[k];
final Object[] row = new Object[]{"mean " + batchReps, "24 h", String.format("%.0f", user_arrival_rate),
  authWorkers + "/" + llmSlots + "/" + numSandboxWorkers, budgetedContext ? "on" : "off", String.format("%.0f", acc[2] * (runLength - warmupSeconds) / 3600.0),
  String.format("%.2f", acc[10]), String.format("%.1f", acc[0]), String.format("%.1f", acc[1]), String.format("%.1f", acc[2]), String.format("%.1f", acc[3]), String.format("%.1f", acc[4]), useFixedSeed ? "fixed " + seedValue : "random"};
if (histModel != null) { final javax.swing.table.DefaultTableModel hm = histModel; javax.swing.SwingUtilities.invokeLater(new Runnable() { public void run() { hm.addRow(row); } }); }
population = savedPop; repIdx = 0;
restartRun();
return true;""")

FN["tick"] = ("boolean", """double t = time();
if (!started) {
  started = true; initTables(); restartRun(); runT0 = t; openControls();
}
if (cmdSpeed) {
  cmdSpeed = false;
  if (speed >= 100000) { getEngine().setRealTimeMode(false); fastMode = true; }
  else { getEngine().setRealTimeMode(true); getEngine().setRealTimeScale(speed); fastMode = false; }
}
if (computeTier() || cmdView) { cmdView = false; applyView(); }
if (cmdRestart) { cmdRestart = false; restartRun(); runT0 = t; for (int k = 0; k < 100; k++) { tSlot[k] = -1; tHold[k] = 0; tId[k] = 0; tShown[k] = %IDLE%; tMode[k] = 0; tRip[k] = 0; } }
if (cmdBatch > 0) { batchReps = cmdBatch; cmdBatch = 0; runBatch(); runT0 = t; for (int k = 0; k < 100; k++) { tSlot[k] = -1; tHold[k] = 0; tId[k] = 0; tShown[k] = %IDLE%; } }
if (!runDone) { evUpTo = t - runT0; runEvents(); dispatchAll(); }
double wall = System.currentTimeMillis();
if (runDone) { if (doneWall == 0) doneWall = wall; else if (autoRestart && wall - doneWall > 6000) { cmdRestart = true; doneWall = 0; } } else doneWall = 0;
if (wall - lastRender >= (fastMode ? 120 : 30)) { tilesUpdate(); lastRender = wall; }
if (wall - lastHud >= 250) { hudStrings(); lastHud = wall; }
eTick.restart(fastMode ? 60.0 : Math.max(0.02, 0.03 * speed));
return true;""")

# ------------------------------------------------------------------------------------------------
FN["openControls"] = ("boolean", """javax.swing.SwingUtilities.invokeLater(new Runnable() { public void run() {
  try { javax.swing.UIManager.setLookAndFeel(javax.swing.UIManager.getSystemLookAndFeelClassName()); } catch (Exception ex) { }
  if (ctrlFrame != null) { ctrlFrame.dispose(); }
  final javax.swing.JFrame f = new javax.swing.JFrame("Simulation controls");
  ctrlFrame = f;
  f.setDefaultCloseOperation(javax.swing.JFrame.HIDE_ON_CLOSE);
  final javax.swing.JPanel p = new javax.swing.JPanel(new java.awt.GridBagLayout());
  p.setBorder(javax.swing.BorderFactory.createEmptyBorder(10, 12, 10, 12));
  ctlSync.clear();
  class Bld {
    int r = 0;
    void header(String text) {
      javax.swing.JLabel l = new javax.swing.JLabel(text.toUpperCase());
      l.setFont(l.getFont().deriveFont(java.awt.Font.BOLD, 10.5f)); l.setForeground(new java.awt.Color(90, 100, 115));
      java.awt.GridBagConstraints c = new java.awt.GridBagConstraints();
      c.gridx = 0; c.gridy = r++; c.gridwidth = 3; c.anchor = java.awt.GridBagConstraints.WEST; c.insets = new java.awt.Insets(r == 1 ? 0 : 14, 0, 3, 0);
      p.add(l, c);
      java.awt.GridBagConstraints c2 = new java.awt.GridBagConstraints();
      c2.gridx = 0; c2.gridy = r++; c2.gridwidth = 3; c2.fill = java.awt.GridBagConstraints.HORIZONTAL; c2.insets = new java.awt.Insets(0, 0, 4, 0);
      p.add(new javax.swing.JSeparator(), c2);
    }
    void num(String label, final double lo, final double hi, final double step, final boolean isInt, final String fmt, final java.util.function.DoubleConsumer set, final java.util.function.DoubleSupplier get) {
      javax.swing.JLabel l = new javax.swing.JLabel(label);
      final javax.swing.SpinnerNumberModel m = isInt ? new javax.swing.SpinnerNumberModel((int) get.getAsDouble(), (int) lo, (int) hi, (int) step)
                                                      : new javax.swing.SpinnerNumberModel(get.getAsDouble(), lo, hi, step);
      final javax.swing.JSpinner sp = new javax.swing.JSpinner(m);
      sp.setEditor(new javax.swing.JSpinner.NumberEditor(sp, fmt));
      sp.setPreferredSize(new java.awt.Dimension(70, sp.getPreferredSize().height));
      final int n = (int) Math.round((hi - lo) / step);
      final javax.swing.JSlider s = new javax.swing.JSlider(0, n, (int) Math.round((get.getAsDouble() - lo) / step));
      final boolean[] busyFlag = {false};
      s.addChangeListener(new javax.swing.event.ChangeListener() { public void stateChanged(javax.swing.event.ChangeEvent e) {
        if (busyFlag[0]) return; busyFlag[0] = true;
        double v = lo + s.getValue() * step; if (isInt) v = Math.round(v); else v = Math.round(v * 1000.0) / 1000.0;
        if (isInt) m.setValue(Integer.valueOf((int) v)); else m.setValue(Double.valueOf(v));
        set.accept(v); busyFlag[0] = false; } });
      sp.addChangeListener(new javax.swing.event.ChangeListener() { public void stateChanged(javax.swing.event.ChangeEvent e) {
        if (busyFlag[0]) return; busyFlag[0] = true;
        double v = ((Number) m.getValue()).doubleValue(); s.setValue((int) Math.round((v - lo) / step)); set.accept(v); busyFlag[0] = false; } });
      ctlSync.add(new Runnable() { public void run() {
        busyFlag[0] = true; double v = get.getAsDouble();
        if (isInt) m.setValue(Integer.valueOf((int) Math.round(v))); else m.setValue(Double.valueOf(v));
        s.setValue((int) Math.round((v - lo) / step)); busyFlag[0] = false; } });
      java.awt.GridBagConstraints c = new java.awt.GridBagConstraints();
      c.gridy = r; c.insets = new java.awt.Insets(2, 0, 2, 6); c.anchor = java.awt.GridBagConstraints.WEST;
      c.gridx = 0; c.weightx = 0; p.add(l, c);
      c.gridx = 1; c.weightx = 1; c.fill = java.awt.GridBagConstraints.HORIZONTAL; p.add(s, c);
      c.gridx = 2; c.weightx = 0; c.fill = java.awt.GridBagConstraints.NONE; c.insets = new java.awt.Insets(2, 0, 2, 0); p.add(sp, c);
      r++;
    }
    void check(String label, final java.util.function.BooleanSupplier get, final java.util.function.Consumer<Boolean> set) {
      final javax.swing.JCheckBox cb = new javax.swing.JCheckBox(label, get.getAsBoolean());
      cb.addActionListener(new java.awt.event.ActionListener() { public void actionPerformed(java.awt.event.ActionEvent e) { set.accept(cb.isSelected()); } });
      ctlSync.add(new Runnable() { public void run() { cb.setSelected(get.getAsBoolean()); } });
      java.awt.GridBagConstraints c = new java.awt.GridBagConstraints();
      c.gridx = 0; c.gridy = r++; c.gridwidth = 3; c.anchor = java.awt.GridBagConstraints.WEST;
      p.add(cb, c);
    }
    void buttons(javax.swing.JButton... bs) {
      javax.swing.JPanel row = new javax.swing.JPanel(new java.awt.FlowLayout(java.awt.FlowLayout.LEFT, 6, 0));
      for (javax.swing.JButton b : bs) row.add(b);
      java.awt.GridBagConstraints c = new java.awt.GridBagConstraints();
      c.gridx = 0; c.gridy = r++; c.gridwidth = 3; c.anchor = java.awt.GridBagConstraints.WEST; c.insets = new java.awt.Insets(4, 0, 2, 0);
      p.add(row, c);
    }
  }
  final Bld b = new Bld();
  b.header("Students and load");
  b.num("Students in the run (0 = paper's 24 h run)", 0, 100, 1, true, "0", new java.util.function.DoubleConsumer() { public void accept(double v) { population = (int) v; } }, new java.util.function.DoubleSupplier() { public double getAsDouble() { return population; } });
  b.num("Arrival rate (students per hour)", 5, 120, 5, false, "0", new java.util.function.DoubleConsumer() { public void accept(double v) { user_arrival_rate = v; } }, new java.util.function.DoubleSupplier() { public double getAsDouble() { return user_arrival_rate; } });
  b.header("Resources");
  b.num("Authentication workers (authPool)", 1, 6, 1, true, "0", new java.util.function.DoubleConsumer() { public void accept(double v) { authWorkers = (int) v; } }, new java.util.function.DoubleSupplier() { public double getAsDouble() { return authWorkers; } });
  b.num("LLM call slots (llmPool)", 1, 16, 1, true, "0", new java.util.function.DoubleConsumer() { public void accept(double v) { llmSlots = (int) v; } }, new java.util.function.DoubleSupplier() { public double getAsDouble() { return llmSlots; } });
  b.num("Sandbox workers (sandboxPool)", 1, 6, 1, true, "0", new java.util.function.DoubleConsumer() { public void accept(double v) { numSandboxWorkers = (int) v; } }, new java.util.function.DoubleSupplier() { public double getAsDouble() { return numSandboxWorkers; } });
  b.check("E1 budgeted context (Option B): shorter LLM calls", new java.util.function.BooleanSupplier() { public boolean getAsBoolean() { return budgetedContext; } }, new java.util.function.Consumer<Boolean>() { public void accept(Boolean v) { budgetedContext = v; } });
  b.header("Student behaviour");
  b.num("Patience for an LLM slot (s)", 15, 600, 15, false, "0", new java.util.function.DoubleConsumer() { public void accept(double v) { patienceSeconds = v; } }, new java.util.function.DoubleSupplier() { public double getAsDouble() { return patienceSeconds; } });
  b.num("Patience for a sandbox worker (s)", 30, 900, 30, false, "0", new java.util.function.DoubleConsumer() { public void accept(double v) { sandboxPatience = v; } }, new java.util.function.DoubleSupplier() { public double getAsDouble() { return sandboxPatience; } });
  b.num("Login success probability", 0.5, 1.0, 0.01, false, "0.00", new java.util.function.DoubleConsumer() { public void accept(double v) { loginSuccessProb = v; } }, new java.util.function.DoubleSupplier() { public double getAsDouble() { return loginSuccessProb; } });
  b.num("Base number of turns", 10, 60, 1, true, "0", new java.util.function.DoubleConsumer() { public void accept(double v) { baseTurns = (int) v; } }, new java.util.function.DoubleSupplier() { public double getAsDouble() { return baseTurns; } });
  b.num("Extra turns, lazy persona", 0, 10, 1, true, "0", new java.util.function.DoubleConsumer() { public void accept(double v) { lazyExtraTurns = (int) v; } }, new java.util.function.DoubleSupplier() { public double getAsDouble() { return lazyExtraTurns; } });
  b.num("Tests pass probability, lazy", 0.3, 1.0, 0.05, false, "0.00", new java.util.function.DoubleConsumer() { public void accept(double v) { passProbLazy = v; } }, new java.util.function.DoubleSupplier() { public double getAsDouble() { return passProbLazy; } });
  b.num("Tests pass probability, perfectionist", 0.3, 1.0, 0.05, false, "0.00", new java.util.function.DoubleConsumer() { public void accept(double v) { passProbPerfectionist = v; } }, new java.util.function.DoubleSupplier() { public double getAsDouble() { return passProbPerfectionist; } });
  b.header("Random numbers");
  b.check("Reproducible run: use a fixed seed (off = every run is different)", new java.util.function.BooleanSupplier() { public boolean getAsBoolean() { return useFixedSeed; } }, new java.util.function.Consumer<Boolean>() { public void accept(Boolean v) { useFixedSeed = v; } });
  b.num("Seed (used when reproducible)", 1, 99999, 1, true, "0", new java.util.function.DoubleConsumer() { public void accept(double v) { seedValue = (int) v; } }, new java.util.function.DoubleSupplier() { public double getAsDouble() { return seedValue; } });
  b.header("Playback");
  b.check("Restart automatically when a run completes", new java.util.function.BooleanSupplier() { public boolean getAsBoolean() { return autoRestart; } }, new java.util.function.Consumer<Boolean>() { public void accept(Boolean v) { autoRestart = v; } });
  final javax.swing.JComboBox<String> sp = new javax.swing.JComboBox<String>(new String[]{"1x", "10x", "60x", "120x", "300x", "1000x", "Max (as fast as possible)"});
  final double[] spv = {1, 10, 60, 120, 300, 1000, 1e9};
  for (int i = 0; i < spv.length; i++) if (spv[i] == speed) sp.setSelectedIndex(i);
  sp.addActionListener(new java.awt.event.ActionListener() { public void actionPerformed(java.awt.event.ActionEvent e) { speed = spv[sp.getSelectedIndex()]; cmdSpeed = true; } });
  java.awt.GridBagConstraints sc = new java.awt.GridBagConstraints();
  sc.gridx = 0; sc.gridy = b.r++; sc.gridwidth = 3; sc.anchor = java.awt.GridBagConstraints.WEST; sc.insets = new java.awt.Insets(2, 0, 2, 0);
  p.add(sp, sc);
  b.header("Scenarios from the paper");
  javax.swing.JButton b1 = new javax.swing.JButton("Pilot, Exp. 1");
  b1.setToolTipText("10 students at 10 per hour, baseline capacity");
  b1.addActionListener(new java.awt.event.ActionListener() { public void actionPerformed(java.awt.event.ActionEvent e) { population = 10; user_arrival_rate = 10; llmSlots = 5; numSandboxWorkers = 1; authWorkers = 2; budgetedContext = false; for (Runnable q : ctlSync) q.run(); cmdRestart = true; } });
  javax.swing.JButton b2 = new javax.swing.JButton("Launch day, Exp. 2");
  b2.setToolTipText("60 students at 60 per hour, baseline capacity (the paper's broken load)");
  b2.addActionListener(new java.awt.event.ActionListener() { public void actionPerformed(java.awt.event.ActionEvent e) { population = 60; user_arrival_rate = 60; llmSlots = 5; numSandboxWorkers = 1; authWorkers = 2; budgetedContext = false; for (Runnable q : ctlSync) q.run(); cmdRestart = true; } });
  javax.swing.JButton b3 = new javax.swing.JButton("Option A");
  b3.setToolTipText("7 LLM slots + 2 sandbox workers at 60 per hour");
  b3.addActionListener(new java.awt.event.ActionListener() { public void actionPerformed(java.awt.event.ActionEvent e) { population = 60; user_arrival_rate = 60; llmSlots = 7; numSandboxWorkers = 2; authWorkers = 2; budgetedContext = false; for (Runnable q : ctlSync) q.run(); cmdRestart = true; } });
  javax.swing.JButton b4 = new javax.swing.JButton("Option B");
  b4.setToolTipText("E1 budgeted context, 6 LLM slots + 2 sandbox workers at 60 per hour");
  b4.addActionListener(new java.awt.event.ActionListener() { public void actionPerformed(java.awt.event.ActionEvent e) { population = 60; user_arrival_rate = 60; llmSlots = 6; numSandboxWorkers = 2; authWorkers = 2; budgetedContext = true; for (Runnable q : ctlSync) q.run(); cmdRestart = true; } });
  b.buttons(b1, b2, b3, b4);
  javax.swing.JButton b5 = new javax.swing.JButton("Paper run: 24 h, continuous");
  b5.setToolTipText("Students in the run = 0: arrivals never stop, 30 min warm-up, 24 h long, as in the paper");
  b5.addActionListener(new java.awt.event.ActionListener() { public void actionPerformed(java.awt.event.ActionEvent e) { population = 0; speed = 1e9; cmdSpeed = true; sp.setSelectedIndex(6); for (Runnable q : ctlSync) q.run(); cmdRestart = true; } });
  javax.swing.JButton b6 = new javax.swing.JButton("10 replications (paper method)");
  b6.setToolTipText("Runs ten 24 h simulations with the current settings and adds their mean to the table");
  b6.addActionListener(new java.awt.event.ActionListener() { public void actionPerformed(java.awt.event.ActionEvent e) { cmdBatch = 10; } });
  b.buttons(b5, b6);
  javax.swing.JButton b7 = new javax.swing.JButton("Restart run");
  b7.addActionListener(new java.awt.event.ActionListener() { public void actionPerformed(java.awt.event.ActionEvent e) { cmdRestart = true; } });
  b.buttons(b7);
  histModel = new javax.swing.table.DefaultTableModel(new String[]{"Run", "Students", "/h", "Auth/LLM/Sbx", "E1", "Done", "Left %", "Turn s", "Session min", "Thr /h", "LLM %", "Sbx %", "Seed"}, 0) {
    public boolean isCellEditable(int r, int c) { return false; } };
  final javax.swing.JTable tb = new javax.swing.JTable(histModel);
  tb.setFillsViewportHeight(true);
  javax.swing.JScrollPane tsp = new javax.swing.JScrollPane(tb);
  tsp.setPreferredSize(new java.awt.Dimension(440, 150));
  final javax.swing.JLabel st = new javax.swing.JLabel(" ");
  st.setBorder(javax.swing.BorderFactory.createEmptyBorder(4, 12, 4, 12));
  javax.swing.JPanel bottom = new javax.swing.JPanel(new java.awt.BorderLayout());
  javax.swing.JLabel ht = new javax.swing.JLabel("RUN HISTORY (compare settings and population sizes)");
  ht.setFont(ht.getFont().deriveFont(java.awt.Font.BOLD, 10.5f)); ht.setForeground(new java.awt.Color(90, 100, 115));
  ht.setBorder(javax.swing.BorderFactory.createEmptyBorder(6, 12, 3, 12));
  bottom.add(ht, java.awt.BorderLayout.NORTH); bottom.add(tsp, java.awt.BorderLayout.CENTER); bottom.add(st, java.awt.BorderLayout.SOUTH);
  f.getContentPane().add(new javax.swing.JScrollPane(p), java.awt.BorderLayout.CENTER);
  f.getContentPane().add(bottom, java.awt.BorderLayout.SOUTH);
  java.awt.Rectangle scr = java.awt.GraphicsEnvironment.getLocalGraphicsEnvironment().getMaximumWindowBounds();
  f.setSize(480, Math.min(860, scr.height - 40));
  f.setLocation(Math.max(0, scr.width - 500), 20);
  f.setVisible(true);
  new javax.swing.Timer(500, new java.awt.event.ActionListener() { public void actionPerformed(java.awt.event.ActionEvent e) {
    st.setText(hudMini);
    String s = String.valueOf(getEngine().getState());
    if (s.contains("FINISH") || s.contains("ERROR")) { f.dispose(); ((javax.swing.Timer) e.getSource()).stop(); }
  } }).start();
} });
return true;""")
