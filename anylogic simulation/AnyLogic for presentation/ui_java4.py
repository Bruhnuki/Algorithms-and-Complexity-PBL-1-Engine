"""Java for v4: the real AnyLogic flowchart (cloned from Main) is the engine; this layer only follows it.

Hooks in the cloned blocks record which block each student is in; the tiles, charts, metrics table and the Swing
control window read that state. Nothing here simulates the process itself."""
import ui_java as U

MAXA = 800

# phase code written by each block's onEnter hook (same codes as the v3 tile logic)
PHASE_OF_BLOCK = {"seizeAuth": 1, "loginAuth": 2, "loginRetry": 3, "studentThink": 4, "buildContext": 5, "seizeLLM": 6,
                  "llmCall": 7, "seizeSandbox": 8, "runTests": 9, "reviseSolution": 10, "computeScore": 11,
                  "studentExit": 12, "sinkAbandonedLLM": 13, "sinkAbandonedSbx": 13}

HOOKS = {}   # block name -> code appended to its onEnter parameter
for _b, _k in PHASE_OF_BLOCK.items():
    _c = f"int _sl = slotMap.get(agent); sPh[_sl] = {_k};"
    if _b == "studentThink":
        _c += " sThinkT0[_sl] = time();"
    if _k in (12, 13):
        _c += " sAlive[_sl] = false; nAlive--;"
    HOOKS[_b] = "\n" + _c
SOURCE_ONEXIT = ("\nnSpawned++; int _sl = nSpawned % %MAXA%; sAg[_sl] = agent; sId[_sl] = nSpawned; sAlive[_sl] = true; sPh[_sl] = 1; sThinkT0[_sl] = 0;"
                 "\nslotMap.put(agent, _sl); if (nSpawned <= 100) idSlot[nSpawned] = _sl; nAlive++;").replace("%MAXA%", str(MAXA))

VARS = [
    ("started", "boolean", "false"), ("tt", "double", "0"), ("runDone", "boolean", "false"), ("paperMode", "boolean", "false"),
    ("runNo", "int", "1"), ("cmdApply", "boolean", "true"), ("settingsDirty", "boolean", "false"), ("lastSave", "double", "0"), ("renderMs", "double", "50"), ("nSpawned", "int", "0"), ("nAlive", "int", "0"), ("nBlocked", "int", "0"),
    ("mv", "double[]", "new double[14]"), ("uW", "double[]", "new double[3]"),
    ("qSumL", "double", "0"), ("qN", "int", "0"), ("qMaxL", "int", "0"),
    ("idSlot", "int[]", "new int[101]"),
    ("sAlive", "boolean[]", f"new boolean[{MAXA}]"), ("sId", "int[]", f"new int[{MAXA}]"), ("sPh", "int[]", f"new int[{MAXA}]"),
    ("sPersona", "int[]", f"new int[{MAXA}]"), ("sNeed", "int[]", f"new int[{MAXA}]"), ("sDone", "int[]", f"new int[{MAXA}]"),
    ("sAtt", "int[]", f"new int[{MAXA}]"), ("sQT", "double[]", f"new double[{MAXA}]"), ("sThinkT0", "double[]", f"new double[{MAXA}]"),
    ("sThinkD", "double[]", "new double[%d]" % MAXA),
    ("sAg", "Student[]", f"new Student[{MAXA}]"),
    ("slotMap", "java.util.HashMap<Object,Integer>", "new java.util.HashMap<Object,Integer>()"),
]

FN = {}
for _n in ("initTables", "wantScreen", "pickStudent", "statusText", "startHop", "ord2", "tileStep", "tilesUpdate", "computeTier"):
    FN[_n] = U.FN[_n]
FN["initTables"] = ("boolean", U.FN["initTables"][1].replace("for (int k = 0; k < 100; k++) { tSlot[k] = -1;",
    "for (int k = 0; k <= 100; k++) idSlot[k] = -1;\nfor (int k = 0; k < %MAXA%; k++) sThinkD[k] = 45;\nfor (int k = 0; k < 100; k++) { tSlot[k] = -1;"))

FN["mirror"] = ("boolean", """int n = 0;
for (int s = 0; s < %MAXA%; s++) {
  Student a = sAg[s];
  if (a == null) continue;
  sDone[s] = a.turnsDone; sNeed[s] = a.turnsNeeded; sAtt[s] = a.attempts; sPersona[s] = a.persona; sQT[s] = a.tQ;
}
return true;""")

FN["computeMetrics"] = ("boolean", """double up = paperMode ? Math.max(time() - warmupSeconds, 1.0) : Math.max(time(), 1.0);
boolean sampled = paperMode && statUtilLLM.count() > 0;
mv[0] = statTurn.count() > 0 ? statTurn.mean() : 0;
mv[1] = sessionMin();
mv[2] = nCompleted / (up / 3600.0);
mv[3] = 100.0 * (sampled ? statUtilLLM.mean() : llmPool.utilization());
mv[4] = 100.0 * (sampled ? statUtilSbx.mean() : sandboxPool.utilization());
mv[5] = (paperMode && statQLLM.count() > 0) ? statQLLM.mean() : (qN > 0 ? qSumL / qN : 0);
mv[6] = (paperMode && statQLLM.count() > 0) ? statQLLM.max() : qMaxL;
mv[7] = statLLMWait.count() > 0 ? statLLMWait.mean() : 0;
mv[8] = statSbxWait.count() > 0 ? statSbxWait.mean() : 0;
mv[9] = Abandoned_Users();
mv[10] = abandonPct();
mv[11] = 100.0 * (sampled ? statUtilAuth.mean() : authPool.utilization());
mv[12] = nLoginRetry;
mv[13] = nResubmit;
return true;""")

# ---- hudStrings: drop the old drawn-flowchart counters, use the real model's variables ----------------
_h = U.FN["hudStrings"][1]
_a = _h.index("// live counts for the process flowchart")
_b = _h.index("// utilization law used by the paper")
_h = _h[:_a] + _h[_b:]
_h = _h.replace("nAband", "Abandoned_Users()")
_h = _h.replace("for (int s = 0; s < %MAXA%; s++) if (sAlive[s]) {\n  int ph = sPh[s];", "for (int s = 0; s < %MAXA%; s++) if (sAlive[s]) {\n  int ph = sPh[s];")
FN["hudStrings"] = ("boolean", _h)

FN["saveSettings"] = ("boolean", """try {
  java.util.Properties p = new java.util.Properties();
  p.setProperty("population", String.valueOf(population)); p.setProperty("user_arrival_rate", String.valueOf(user_arrival_rate));
  p.setProperty("authWorkers", String.valueOf(authWorkers)); p.setProperty("llmSlots", String.valueOf(llmSlots));
  p.setProperty("numSandboxWorkers", String.valueOf(numSandboxWorkers)); p.setProperty("budgetedContext", String.valueOf(budgetedContext));
  p.setProperty("patienceSeconds", String.valueOf(patienceSeconds)); p.setProperty("sandboxPatience", String.valueOf(sandboxPatience));
  p.setProperty("loginSuccessProb", String.valueOf(loginSuccessProb)); p.setProperty("baseTurns", String.valueOf(baseTurns));
  p.setProperty("lazyExtraTurns", String.valueOf(lazyExtraTurns)); p.setProperty("passProbLazy", String.valueOf(passProbLazy));
  p.setProperty("passProbPerfectionist", String.valueOf(passProbPerfectionist)); p.setProperty("speed", String.valueOf(speed));
  java.io.FileOutputStream o = new java.io.FileOutputStream(System.getProperty("user.home") + java.io.File.separator + ".fixitwithscrum_sim.properties");
  p.store(o, "Fix it with Scrum simulation settings"); o.close();
} catch (Exception ex) { }
return true;""")

FN["loadSettings"] = ("boolean", """try {
  java.util.Properties p = new java.util.Properties();
  java.io.File f = new java.io.File(System.getProperty("user.home") + java.io.File.separator + ".fixitwithscrum_sim.properties");
  if (f.exists()) {
    java.io.FileInputStream i = new java.io.FileInputStream(f); p.load(i); i.close();
    population = Integer.parseInt(p.getProperty("population", String.valueOf(population)));
    user_arrival_rate = Double.parseDouble(p.getProperty("user_arrival_rate", String.valueOf(user_arrival_rate)));
    authWorkers = Integer.parseInt(p.getProperty("authWorkers", String.valueOf(authWorkers)));
    llmSlots = Integer.parseInt(p.getProperty("llmSlots", String.valueOf(llmSlots)));
    numSandboxWorkers = Integer.parseInt(p.getProperty("numSandboxWorkers", String.valueOf(numSandboxWorkers)));
    budgetedContext = Boolean.parseBoolean(p.getProperty("budgetedContext", String.valueOf(budgetedContext)));
    patienceSeconds = Double.parseDouble(p.getProperty("patienceSeconds", String.valueOf(patienceSeconds)));
    sandboxPatience = Double.parseDouble(p.getProperty("sandboxPatience", String.valueOf(sandboxPatience)));
    loginSuccessProb = Double.parseDouble(p.getProperty("loginSuccessProb", String.valueOf(loginSuccessProb)));
    baseTurns = Integer.parseInt(p.getProperty("baseTurns", String.valueOf(baseTurns)));
    lazyExtraTurns = Integer.parseInt(p.getProperty("lazyExtraTurns", String.valueOf(lazyExtraTurns)));
    passProbLazy = Double.parseDouble(p.getProperty("passProbLazy", String.valueOf(passProbLazy)));
    passProbPerfectionist = Double.parseDouble(p.getProperty("passProbPerfectionist", String.valueOf(passProbPerfectionist)));
    speed = Double.parseDouble(p.getProperty("speed", String.valueOf(speed)));
  }
} catch (Exception ex) { }
return true;""")

FN["applyAll"] = ("boolean", """cmdApply = true; settingsDirty = true;
return true;""")

FN["restartExperiment"] = ("boolean", """saveSettings();
final com.anylogic.engine.Experiment ex = getEngine().getExperiment();
Thread th = new Thread(new Runnable() { public void run() {
  try { ex.stop(); Thread.sleep(1500); ex.run(); }
  catch (Throwable err) {
    javax.swing.SwingUtilities.invokeLater(new Runnable() { public void run() {
      javax.swing.JOptionPane.showMessageDialog(null, "AnyLogic did not allow a restart from here.\\nYour settings are saved: press Stop, then Run in AnyLogic's toolbar.");
    } });
  }
} });
th.setDaemon(true); th.start();
return true;""")

FN["pushHistory"] = ("boolean", """computeMetrics();
final String when = new java.text.SimpleDateFormat("MM-dd HH:mm").format(new java.util.Date());
final String[] row = new String[]{when, paperMode ? "24 h" : String.valueOf(population), String.format("%.0f", user_arrival_rate),
  authWorkers + "/" + llmSlots + "/" + numSandboxWorkers, budgetedContext ? "on" : "off", String.valueOf(nCompleted), String.format("%.2f", mv[10]),
  String.format("%.1f", mv[0]), String.format("%.1f", mv[1]), String.format("%.1f", mv[2]), String.format("%.1f", mv[3]), String.format("%.1f", mv[4])};
try {
  java.io.FileWriter w = new java.io.FileWriter(System.getProperty("user.home") + java.io.File.separator + ".fixitwithscrum_history.csv", true);
  w.write(String.join(",", row) + "\\n"); w.close();
} catch (Exception ex) { }
if (histModel != null) { final javax.swing.table.DefaultTableModel hm = histModel; javax.swing.SwingUtilities.invokeLater(new Runnable() { public void run() { hm.addRow(row); } }); }
return true;""")

FN["loadHistory"] = ("boolean", """try {
  java.io.File f = new java.io.File(System.getProperty("user.home") + java.io.File.separator + ".fixitwithscrum_history.csv");
  if (f.exists() && histModel != null) {
    java.io.BufferedReader r = new java.io.BufferedReader(new java.io.FileReader(f));
    String ln;
    while ((ln = r.readLine()) != null) { String[] c = ln.split(","); if (c.length >= 12) histModel.addRow(c); }
    r.close();
  }
} catch (Exception ex) { }
return true;""")

FN["tick"] = ("boolean", """double t = time(); tt = t;
double wall = System.currentTimeMillis();
if (!started) { started = true; loadSettings(); initTables(); applyAll(); openControls(); }
if (cmdApply) {   // AnyLogic passes a changed parameter on to the blocks (arrival rate, pool sizes, student limit) only through these handlers
  cmdApply = false; onChange_user_arrival_rate(); onChange_authWorkers(); onChange_llmSlots(); onChange_numSandboxWorkers(); onChange_population();
}
if (settingsDirty && wall - lastSave > 1500) { settingsDirty = false; lastSave = wall; saveSettings(); }
if (cmdSpeed) {
  cmdSpeed = false;
  if (speed >= 100000) { getEngine().setRealTimeMode(false); fastMode = true; }
  else { getEngine().setRealTimeMode(true); getEngine().setRealTimeScale(speed); fastMode = false; }
}
if (computeTier() || cmdView) { cmdView = false; applyView(); }
paperMode = population <= 0;
if (wall - lastRender >= (fastMode ? Math.max(150, renderMs) : renderMs)) { mirror(); tilesUpdate(); lastRender = wall; }
if (wall - lastHud >= 500) { hudStrings(); lastHud = wall; }
uW[0] += (100.0 * authPool.busy() / Math.max(1, authPool.size()) - uW[0]) * 0.1;
uW[1] += (100.0 * llmPool.busy() / Math.max(1, llmPool.size()) - uW[1]) * 0.1;
uW[2] += (100.0 * sandboxPool.busy() / Math.max(1, sandboxPool.size()) - uW[2]) * 0.1;
qSumL += nWaitLLM; qN++; if (nWaitLLM > qMaxL) qMaxL = nWaitLLM;
if (!runDone) {
  if (paperMode && t >= runLength) { runDone = true; hudStrings(); pushHistory(); getEngine().pause(); }
  else if (!paperMode && nSpawned >= population && nAlive <= 0) { runDone = true; hudStrings(); pushHistory(); getEngine().pause(); }
}
eTick.restart(fastMode ? 60.0 : Math.max(0.05, 0.05 * speed));
return true;""")

# ---- Swing window: same look as v3, but the settings act on the real blocks --------------------------
_o = U.FN["openControls"][1]
_o = _o.replace("{ population = (int) v; }", "{ population = (int) v; applyAll(); }")
for _n in ("authWorkers", "llmSlots", "numSandboxWorkers"):
    _o = _o.replace("{ %s = (int) v; }" % _n, "{ %s = (int) v; applyAll(); }" % _n)
_o = _o.replace("cmdRestart = true;", "applyAll();")
_o = _o.replace("set.accept(v);", "set.accept(v); applyAll();")
_o = _o.replace("set.accept(cb.isSelected());", "set.accept(cb.isSelected()); applyAll();")
_dt = """  final javax.swing.JComboBox<String> dtl = new javax.swing.JComboBox<String>(new String[]{"Animation: smooth (about 20 fps)", "Animation: balanced (about 8 fps)", "Animation: light (about 3 fps)"});
  final double[] dtv = {50, 120, 330};
  dtl.addActionListener(new java.awt.event.ActionListener() { public void actionPerformed(java.awt.event.ActionEvent e) { renderMs = dtv[dtl.getSelectedIndex()]; } });
  java.awt.GridBagConstraints dc = new java.awt.GridBagConstraints();
  dc.gridx = 0; dc.gridy = b.r++; dc.gridwidth = 3; dc.anchor = java.awt.GridBagConstraints.WEST; dc.insets = new java.awt.Insets(2, 0, 2, 0);
  p.add(dtl, dc);"""
_o = _o.replace("  p.add(sp, sc);", "  p.add(sp, sc);\n" + _dt)
# drop buttons that need an engine restart / replications, the seed section and auto-restart tickbox
_a = _o.index("  javax.swing.JButton b5")
_b = _o.index("  b.buttons(b7);") + len("  b.buttons(b7);")
_o = _o[:_a] + _o[_b:]
_a = _o.index('  b.header("Random numbers");')
_b = _o.index('  b.header("Playback");')
_o = _o[:_a] + _o[_b:]
_a = _o.index('  b.check("Restart automatically when a run completes"')
_b = _o.index("\n", _a)
_o = _o[:_a] + _o[_b + 1:]
_o = _o.replace('"Thr /h", "LLM %", "Sbx %", "Seed"}, 0)', '"Thr /h", "LLM %", "Sbx %"}, 0)')
_o = _o.replace('"Run", "Students"', '"When", "Students"')
_o = _o.replace("  final javax.swing.JTable tb = new javax.swing.JTable(histModel);", "  loadHistory();\n  final javax.swing.JTable tb = new javax.swing.JTable(histModel);")
_o = _o.replace('RUN HISTORY (compare settings and population sizes)', 'RUN HISTORY (saved between runs)')
_o = _o.replace('  b.header("Scenarios from the paper");', '  b.header("Scenarios from the paper (applied now, saved for the next run)");')
_o = _o.replace("  final Bld b = new Bld();", """  final Bld b = new Bld();
  javax.swing.JButton rb = new javax.swing.JButton("Restart run (keeps these settings)");
  rb.setToolTipText("Stops this run and starts a new one with the settings below");
  rb.addActionListener(new java.awt.event.ActionListener() { public void actionPerformed(java.awt.event.ActionEvent e) { restartExperiment(); } });
  b.buttons(rb);""", 1)
FN["openControls"] = ("boolean", _o)
