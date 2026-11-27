"""Java source of the discrete-event engine that mirrors the research paper's process flow.

Used by build_v3.py (embedded into the AnyLogic agent UserJourney) and by validate_v3.py
(compiled and run headless to compare against the paper's tables).

Paper flow per student (Section 2.2 / 4.1):
  studentSource -> seizeAuth/loginAuth/releaseAuth -> checkLogin (0.94, else loginRetry and again)
  -> studentThink -> buildContext (E1 only) -> seizeLLM (timeout patienceSeconds) -> llmCall -> releaseLLM
  -> moreTurns -> seizeSandbox (timeout sandboxPatience) -> runTests -> releaseSandbox -> checkTests
  -> (reviseSolution and again, 3rd attempt accepted) -> computeScore -> studentExit
"""

MAXA = 800          # simultaneously active students the engine can hold (slots are recycled)

# phase codes
PH = dict(NONE=0, AUTH_Q=1, AUTH=2, RETRY=3, THINK=4, CTX=5, LLM_Q=6, LLM=7, SBX_Q=8, SBX=9, REVISE=10, SCORE=11, DONE=12, LEFT=13)

# (name, java type, initial value)
VARS = [
    ("started", "boolean", "false"),
    ("pq", "java.util.PriorityQueue<double[]>",
     "new java.util.PriorityQueue<double[]>(512, new java.util.Comparator<double[]>() { public int compare(double[] a, double[] b) { return Double.compare(a[0], b[0]); } })"),
    ("qs", "java.util.ArrayList<java.util.ArrayList<Integer>>",
     "new java.util.ArrayList<java.util.ArrayList<Integer>>(java.util.Arrays.asList(new java.util.ArrayList<Integer>(), new java.util.ArrayList<Integer>(), new java.util.ArrayList<Integer>()))"),
    ("freeList", "int[]", f"new int[{MAXA}]"), ("nFree", "int", "0"), ("freeHead", "int", "0"), ("freeTail", "int", "0"), ("idSlot", "int[]", "new int[101]"), ("useFixedSeed", "boolean", "false"), ("seedValue", "int", "12345"), ("repIdx", "int", "0"), ("lastSeed", "long", "0"),
    ("tt", "double", "0"), ("tLast", "double", "0"), ("runT0", "double", "0"), ("statT0", "double", "0"),
    ("evT", "double", "0"), ("evType", "int", "0"), ("evSlot", "int", "-1"), ("cs", "int", "0"), ("cp", "int", "0"),
    ("runDone", "boolean", "false"), ("paperMode", "boolean", "false"), ("runNo", "int", "0"),
    ("busy", "int[]", "new int[3]"), ("busyInt", "double[]", "new double[3]"), ("qInt", "double[]", "new double[3]"),
    ("pB", "double[]", "new double[3]"), ("cumBusy", "double[]", "new double[3]"), ("uSamp", "double[]", "new double[3]"), ("uSampN", "int", "0"), ("uW", "double[]", "new double[3]"),
    ("sampleN", "int", "0"),
    ("nSpawned", "int", "0"), ("nAlive", "int", "0"), ("nBlocked", "int", "0"),
    ("nArrived", "int", "0"), ("nCompleted", "int", "0"), ("nAband", "int", "0"), ("nAbLLM", "int", "0"), ("nAbSbx", "int", "0"),
    ("nLoginRetry", "int", "0"), ("nResub", "int", "0"), ("nTurns", "int", "0"),
    ("turnSum", "double", "0"), ("turnN", "int", "0"), ("sessSum", "double", "0"), ("sessN", "int", "0"),
    ("wLlmSum", "double", "0"), ("wLlmN", "int", "0"), ("wSbxSum", "double", "0"), ("wSbxN", "int", "0"),
    ("qSumL", "double", "0"), ("qSumS", "double", "0"), ("qN", "int", "0"), ("qMaxL", "int", "0"), ("qMaxS", "int", "0"),
]
ARR = [  # per-student slot arrays (MAXA entries)
    ("sAlive", "boolean"), ("sId", "int"), ("sEp", "int"), ("sPh", "int"), ("sPersona", "int"), ("sNeed", "int"),
    ("sDone", "int"), ("sAtt", "int"), ("sPass", "double"), ("sStart", "double"), ("sSent", "double"), ("sQT", "double"),
    ("sThinkT0", "double"), ("sThinkD", "double"),
]
for _n, _t in ARR:
    VARS.append((_n, _t + "[]", f"new {_t}[{MAXA}]"))

FN = {}   # name -> (return type, body)

FN["capOf"] = ("int", """return cp == 0 ? authWorkers : (cp == 1 ? llmSlots : numSandboxWorkers);""")

FN["schedule"] = ("boolean", """pq.add(new double[]{evT, evType, evSlot, evSlot >= 0 ? sEp[evSlot] : 0});
return true;""")

FN["integrate"] = ("boolean", """double dt = tt - tLast;
if (dt > 0) {
  for (int p = 0; p < 3; p++) {
    int c = Math.max(1, p == 0 ? authWorkers : (p == 1 ? llmSlots : numSandboxWorkers));
    busyInt[p] += Math.min(1.0, (double) busy[p] / c) * dt;
    cumBusy[p] += Math.min(1.0, (double) busy[p] / c) * dt;
    qInt[p] += qs.get(p).size() * dt;
  }
  tLast = tt;
}
return true;""")

FN["statsReset"] = ("boolean", """nArrived = 0; nCompleted = 0; nAband = 0; nAbLLM = 0; nAbSbx = 0; nLoginRetry = 0; nResub = 0; nTurns = 0;
turnSum = 0; turnN = 0; sessSum = 0; sessN = 0; wLlmSum = 0; wLlmN = 0; wSbxSum = 0; wSbxN = 0;
qSumL = 0; qSumS = 0; qN = 0; qMaxL = 0; qMaxS = 0;
for (int p = 0; p < 3; p++) { busyInt[p] = 0; qInt[p] = 0; pB[p] = 0; uSamp[p] = 0; }
uSampN = 0; tLast = tt; statT0 = tt;
return true;""")

FN["restartRun"] = ("boolean", """lastSeed = useFixedSeed ? (long) seedValue + repIdx : (System.nanoTime() ^ (long) (Math.random() * 9.0e18));
getDefaultRandomGenerator().setSeed(lastSeed);
pq.clear();
for (int p = 0; p < 3; p++) { qs.get(p).clear(); busy[p] = 0; uW[p] = 0; cumBusy[p] = 0; }
nFree = 0; freeHead = 0; freeTail = 0;
for (int k = 0; k <= 100; k++) idSlot[k] = -1;
for (int k = 0; k < %MAXA%; k++) { freeList[freeTail] = k; freeTail = (freeTail + 1) % %MAXA%; nFree++; sAlive[k] = false; sPh[k] = 0; sEp[k] = 0; sId[k] = 0; }
nSpawned = 0; nAlive = 0; nBlocked = 0; sampleN = 0; runDone = false; runNo++;
tt = 0; tLast = 0; statT0 = 0;
statsReset();
paperMode = population <= 0;
evT = -Math.log(1.0 - uniform()) * 3600.0 / user_arrival_rate; evType = 1; evSlot = -1; schedule();
evT = 10; evType = 12; evSlot = -1; schedule();
if (paperMode) {
  evT = warmupSeconds; evType = 13; evSlot = -1; schedule();
  evT = runLength; evType = 14; evSlot = -1; schedule();
}
return true;""")

FN["newArrival"] = ("boolean", """nSpawned++;
int slot = -1;
if (nFree > 0) { slot = freeList[freeHead]; freeHead = (freeHead + 1) % %MAXA%; nFree--; }
if (slot < 0) { nBlocked++; }
else {
  cs = slot; sAlive[cs] = true; sId[cs] = nSpawned; sEp[cs]++; nAlive++;
  if (nSpawned <= 100) idSlot[nSpawned] = slot;
  sPersona[cs] = randomTrue(0.5) ? 1 : 2;
  sNeed[cs] = baseTurns + (sPersona[cs] == 1 ? lazyExtraTurns : 0);
  sPass[cs] = sPersona[cs] == 1 ? passProbLazy : passProbPerfectionist;
  sDone[cs] = 0; sAtt[cs] = 0; sStart[cs] = tt; nArrived++;
  cp = 0; seize();
}
if (population <= 0 || nSpawned < population) {
  evT = tt - Math.log(1.0 - uniform()) * 3600.0 / user_arrival_rate; evType = 1; evSlot = -1; schedule();
}
return true;""")

FN["seize"] = ("boolean", """int p = cp;
sQT[cs] = tt;
if (busy[p] < capOf()) { grant(); }
else {
  qs.get(p).add(cs); sEp[cs]++;
  sPh[cs] = p == 0 ? 1 : (p == 1 ? 6 : 8);
  if (p == 1) { evT = tt + patienceSeconds; evType = 10; evSlot = cs; schedule(); }
  else if (p == 2) { evT = tt + sandboxPatience; evType = 11; evSlot = cs; schedule(); }
}
return true;""")

FN["grant"] = ("boolean", """int p = cp;
double w = tt - sQT[cs];
busy[p]++; sEp[cs]++;
if (p == 1) { wLlmSum += w; wLlmN++; }
if (p == 2) { wSbxSum += w; wSbxN++; }
if (p == 0) { sPh[cs] = 2; evT = tt + triangular(0.05, 0.10, 0.25); evType = 2; }
else if (p == 1) { sPh[cs] = 7; evT = tt + (budgetedContext ? triangular(3, 8, 20) : triangular(4, 10, 25)); evType = 6; }
else { sPh[cs] = 9; sAtt[cs]++; evT = tt + triangular(20, 40, 90); evType = 7; }
evSlot = cs; schedule();
return true;""")

FN["dispatchPool"] = ("boolean", """int p = cp, sc = cs;
while (busy[p] < capOf() && !qs.get(p).isEmpty()) {
  cs = qs.get(p).remove(0);
  grant();
}
cs = sc; cp = p;
return true;""")

FN["release"] = ("boolean", """busy[cp]--;
if (busy[cp] < 0) busy[cp] = 0;
dispatchPool();
return true;""")

FN["dispatchAll"] = ("boolean", """int sc = cs, sp = cp;
for (cp = 0; cp < 3; cp++) dispatchPool();
cs = sc; cp = sp;
return true;""")

FN["startThink"] = ("boolean", """sPh[cs] = 4; sEp[cs]++;
sThinkT0[cs] = tt; sThinkD[cs] = triangular(20, 45, 90);
evT = tt + sThinkD[cs]; evType = 4; evSlot = cs; schedule();
return true;""")

FN["freeStudent"] = ("boolean", """sAlive[cs] = false; sEp[cs]++; freeList[freeTail] = cs; freeTail = (freeTail + 1) % %MAXA%; nFree++; nAlive--;
if (population > 0 && nSpawned >= population && nAlive == 0) finishRun();
return true;""")

FN["abandonStudent"] = ("boolean", """nAband++; sPh[cs] = 13;
freeStudent();
return true;""")

FN["finishRun"] = ("boolean", """if (!runDone) { runDone = true; integrate(); pushHistory(); }
return true;""")

FN["handleEvent"] = ("boolean", """switch (evType) {
  case 1: newArrival(); break;
  case 2: cp = 0; release();
          if (randomTrue(loginSuccessProb)) { startThink(); }
          else { nLoginRetry++; sPh[cs] = 3; sEp[cs]++; evT = tt + triangular(10, 20, 40); evType = 3; evSlot = cs; schedule(); }
          break;
  case 3: cp = 0; seize(); break;
  case 4: sSent[cs] = tt;
          if (budgetedContext) { sPh[cs] = 5; sEp[cs]++; evT = tt + triangular(0.001, 0.05, 0.13); evType = 5; evSlot = cs; schedule(); }
          else { cp = 1; seize(); }
          break;
  case 5: cp = 1; seize(); break;
  case 6: cp = 1; release(); sDone[cs]++; nTurns++; turnSum += tt - sSent[cs]; turnN++;
          if (sDone[cs] < sNeed[cs]) startThink(); else { cp = 2; seize(); }
          break;
  case 7: cp = 2; release();
          if (randomTrue(sPass[cs]) || sAtt[cs] >= 3) { sPh[cs] = 11; sEp[cs]++; evT = tt + triangular(0.002, 0.003, 0.006); evType = 9; evSlot = cs; schedule(); }
          else { nResub++; sPh[cs] = 10; sEp[cs]++; evT = tt + triangular(2, 4, 8) * 60.0; evType = 8; evSlot = cs; schedule(); }
          break;
  case 8: cp = 2; seize(); break;
  case 9: nCompleted++; sessSum += (tt - sStart[cs]) / 60.0; sessN++; sPh[cs] = 12; freeStudent(); break;
  case 10: nAbLLM++; qs.get(1).remove(Integer.valueOf(cs)); abandonStudent(); break;
  case 11: nAbSbx++; qs.get(2).remove(Integer.valueOf(cs)); abandonStudent(); break;
  case 12:
    for (int p = 0; p < 3; p++) { uW[p] = 0.85 * uW[p] + 0.15 * (100.0 * (busyInt[p] - pB[p]) / 10.0); pB[p] = busyInt[p]; }
    sampleN++;
    if (sampleN % 6 == 0) {
      for (int p = 0; p < 3; p++) uSamp[p] += 100.0 * cumBusy[p] / Math.max(1.0, tt);
      uSampN++;
      int a = qs.get(1).size(), b = qs.get(2).size();
      qSumL += a; qSumS += b; qN++; if (a > qMaxL) qMaxL = a; if (b > qMaxS) qMaxS = b;
    }
    evT = tt + 10; evType = 12; evSlot = -1; schedule();
    break;
  case 13: statsReset(); break;
  case 14: finishRun(); break;
}
return true;""")

FN["runEvents"] = ("boolean", """double[] ev;
while (!runDone && (ev = pq.peek()) != null && ev[0] <= evUpTo) {
  pq.poll();
  int slot = (int) ev[2];
  if (slot >= 0 && sEp[slot] != (int) ev[3]) continue;
  tt = ev[0]; integrate();
  evType = (int) ev[1]; cs = slot < 0 ? 0 : slot;
  handleEvent();
}
if (!runDone) { tt = evUpTo; integrate(); }
return true;""")

VARS.append(("evUpTo", "double", "0"))


def metric_java():
    """Computes the paper's M1-M11 from the current counters into mv[0..13]."""
    return """double el = Math.max(1e-9, tt - statT0);
double hrs = el / 3600.0;
double tot = nCompleted + nAband;
mv[0] = turnN > 0 ? turnSum / turnN : 0;
mv[1] = sessN > 0 ? sessSum / sessN : 0;
mv[2] = nCompleted / hrs;
mv[3] = uSampN > 0 ? uSamp[1] / uSampN : 100.0 * busyInt[1] / el;
mv[4] = uSampN > 0 ? uSamp[2] / uSampN : 100.0 * busyInt[2] / el;
mv[5] = qN > 0 ? qSumL / qN : 0;
mv[6] = qMaxL;
mv[7] = wLlmN > 0 ? wLlmSum / wLlmN : 0;
mv[8] = wSbxN > 0 ? wSbxSum / wSbxN : 0;
mv[9] = nAband;
mv[10] = tot > 0 ? 100.0 * nAband / tot : 0;
mv[11] = uSampN > 0 ? uSamp[0] / uSampN : 100.0 * busyInt[0] / el;
mv[12] = nLoginRetry;
mv[13] = nResub;
return true;"""


FN["computeMetrics"] = ("boolean", metric_java())
VARS.append(("mv", "double[]", "new double[14]"))
VARS.append(("population", "int", "10"))  # placeholder, real one is a parameter (removed by build)
VARS.pop()


def render(body):
    return body.replace("%MAXA%", str(MAXA))
