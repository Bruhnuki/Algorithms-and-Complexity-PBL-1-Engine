"""Compile-checks every Java function the v4 model adds (AnyLogic's own JRE) against stubs of the Main model's members,
then smoke-runs the tile / HUD / metrics code with fake students. The cloned Process Modeling blocks are not simulated here."""
import json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
JRE = r"C:\Program Files\AnyLogic 8.9 Personal Learning Edition\jre\bin"
code = json.load(open(os.path.join(HERE, "ui", "v4_code.json")))

main_params = [("user_arrival_rate", "double", "60"), ("authWorkers", "int", "2"), ("llmSlots", "int", "5"), ("numSandboxWorkers", "int", "1"),
               ("budgetedContext", "boolean", "false"), ("baseTurns", "int", "30"), ("lazyExtraTurns", "int", "4"), ("passProbLazy", "double", "0.7"),
               ("passProbPerfectionist", "double", "0.8"), ("loginSuccessProb", "double", "0.94"), ("patienceSeconds", "double", "120"),
               ("sandboxPatience", "double", "300"), ("warmupSeconds", "double", "1800")]
main_vars = [(n, "int", "0") for n in ("nArrived", "nCompleted", "nAbandonLLM", "nAbandonSbx", "nLoginRetry", "nResubmit", "nTurns", "nWaitLLM", "nWaitSbx")]
fields = "\n".join(f"  {t} {n} = {v};" for n, t, v in main_params + main_vars)
fields += "\n" + "\n".join(f"  {t} {n} = {v};" for n, t, v in code["vars"])
fields += "\n" + "\n".join(f"  {t} {n} = {d};" for n, t, d, _ in code["params"])
names = []
for t in code["tiers"]:
    n = t["n"]
    names.append(f"bg{n}")
    for i in range(t["cap"]):
        names += [f"p{n}_{i}", f"h{n}_{i}", f"c{n}_{i}", f"r{n}_{i}"] + ([f"s1_{i}"] if n == 1 else [])
fields += "\n" + "\n".join(f"  Sh {nm} = new Sh();" for nm in names)
funcs = "\n".join(f"  {rt} {n}() {{\n{b}\n  }}" for n, (rt, b) in code["functions"].items())
src = """import java.util.*;
public class H5 {
  static class Sh { double x, y; void setPos(double a, double b) { x = a; y = b; } void setVisible(boolean v) { } }
  static class Ev { void restart(double d) { } }
  static class Eng { com.anylogic.engine.Experiment getExperiment() { return null; } void setRealTimeMode(boolean b) { } void setRealTimeScale(double s) { } void pause() { } Object getState() { return "RUNNING"; } }
  static class Student { int persona = 1, turnsNeeded = 34, turnsDone = 0, attempts = 0; double tQ = 0; }
  static class Stat { int count() { return 0; } double mean() { return 0; } double max() { return 0; } }
  static class Pool { int cap = 1; int busy() { return 0; } int size() { return cap; } double utilization() { return 0.4; } void set_capacity(int c) { cap = c; } }
  static class Src { void set_maxArrivals(int m) { } void set_limitArrivals(boolean b) { } }
  Eng getEngine() { return new Eng(); }
  void onChange_user_arrival_rate() { } void onChange_authWorkers() { } void onChange_llmSlots() { } void onChange_numSandboxWorkers() { } void onChange_population() { }
  Ev eTick = new Ev();
  Stat statTurn = new Stat(), statSession = new Stat(), statLLMWait = new Stat(), statSbxWait = new Stat(), statQLLM = new Stat(), statQSbx = new Stat(), statUtilLLM = new Stat(), statUtilSbx = new Stat(), statUtilAuth = new Stat();
  Pool authPool = new Pool(), llmPool = new Pool(), sandboxPool = new Pool();
  Src studentSource = new Src();
  double clock = 0;
  double time() { return clock; }
  int Abandoned_Users() { return nAbandonLLM + nAbandonSbx; }
  double abandonPct() { int t = nCompleted + Abandoned_Users(); return t > 0 ? 100.0 * Abandoned_Users() / t : 0; }
  double sessionMin() { return 0; }
  double throughputPerHour() { return 0; }
""" + fields + "\n" + funcs + """
  public static void main(String[] a) throws Exception {
    H5 h = new H5(); h.population = Integer.parseInt(a[0]);
    h.initTables(); h.computeTier(); h.applyView();
    Random r = new Random(3);
    for (int id = 1; id <= Math.min(h.population, 40); id++) {              // fake students arriving, as the hooks would register them
      h.nSpawned++; int sl = h.nSpawned % 800; h.sAg[sl] = new Student(); h.sId[sl] = h.nSpawned; h.sAlive[sl] = true; h.sPh[sl] = 1;
      h.slotMap.put(h.sAg[sl], sl); if (h.nSpawned <= 100) h.idSlot[h.nSpawned] = sl; h.nAlive++;
    }
    if (a.length > 1) {                                                    // tab test: students finish, tabs must settle on "Tab closed"
      int hops = 0, hopsAfterClosed = 0; int[] prev = new int[100]; boolean[] wasClosed = new boolean[100];
      for (h.clock = 0; h.clock < 900; h.clock += 1.0) {
        for (int s = 0; s < 800; s++) if (h.sAg[s] != null) {
          if (h.clock < 60) h.sPh[s] = 4; else if (h.clock < 70) h.sPh[s] = 11; else { h.sPh[s] = 12; h.sAlive[s] = false; }
          h.sAg[s].turnsDone = 30;
        }
        h.tt = h.clock; h.mirror(); h.tilesUpdate();
        for (int k = 0; k < h.tileCount; k++) {
          if (h.tMode[k] == 1 && prev[k] != 1) { hops++; if (wasClosed[k]) hopsAfterClosed++; }
          if (h.tShown[k] == 16 && h.tMode[k] == 0) wasClosed[k] = true;
          prev[k] = h.tMode[k];
        }
        Thread.sleep(4);
      }
      int closed = 0; for (int k = 0; k < h.tileCount; k++) if (h.tShown[k] == 16 && h.tMode[k] == 0) closed++;
      System.out.println("hops=" + hops + " hopsAfterClosed=" + hopsAfterClosed + "   tiles settled on Tab closed: " + closed + " of " + h.tileCount);
      return;
    }
    for (h.clock = 0; h.clock < 600; h.clock += 1.0) {
      for (int s = 0; s < 800; s++) if (h.sAlive[s] && r.nextInt(12) == 0) { h.sPh[s] = 1 + r.nextInt(11); h.sAg[s].turnsDone = r.nextInt(30); h.sThinkT0[s] = h.clock; h.sAg[s].tQ = h.clock - 3; }
      h.tt = h.clock; h.mirror(); h.tilesUpdate(); h.hudStrings();
      Thread.sleep(1);
    }
    System.out.println(h.hdrTop); System.out.println(h.hdrSub);
    int shown = 0; for (int k = 0; k < 100; k++) if (h.tSlot[k] >= 0) shown++;
    System.out.println("tiles in use: " + shown + " of tileCount " + h.tileCount + " tier " + h.tier + " dedicated " + h.dedicated);
    for (int k = 0; k < Math.min(4, h.tileCount); k++) System.out.println(h.tHdr[k] + " | " + h.tStat[k] + " | scr=" + h.tShown[k]);
    h.applyAll();
  }
}
"""
d = tempfile.mkdtemp()
open(os.path.join(d, "H5.java"), "w", encoding="utf-8").write(src)
import re
_cpf = os.path.join(os.path.expanduser("~"), ".AnyLogicPLE", "Workspace8.8", "FixItWithScrum-UserJourney-v4_BUILD", ".classpath")
_jars = []
if os.path.exists(_cpf):
    _t = open(_cpf, encoding="utf-8").read()
    _jars = [q for q in dict.fromkeys(re.findall(r'kind="(?:lib|var)"[^>]*path="([^"]+)"', _t) + re.findall(r'path="([^"]+)"[^>]*kind="(?:lib|var)"', _t)) if os.path.exists(q)]
r = subprocess.run([os.path.join(JRE, "javac.exe"), "-cp", os.pathsep.join(_jars) or ".", "H5.java"], cwd=d, capture_output=True, text=True)
if r.returncode:
    print(r.stdout[-5000:], r.stderr[-5000:]); sys.exit(1)
print("COMPILED OK")
o = subprocess.run([os.path.join(JRE, "java.exe"), "-Duser.home=" + d, "-cp", d, "H5"] + sys.argv[1:2] + sys.argv[2:3], capture_output=True, text=True)
print(o.stdout[-3000:], o.stderr[-3000:])
