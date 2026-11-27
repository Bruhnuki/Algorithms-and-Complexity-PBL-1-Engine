"""Compiles every Java function of the v3 agent (AnyLogic JRE) with stubs and runs it headless as a smoke test.
Usage: python check_v3.py [population] [arrival_rate] [model_seconds]"""
import json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
JRE = r"C:\Program Files\AnyLogic 8.9 Personal Learning Edition\jre\bin"
code = json.load(open(os.path.join(HERE, "ui", "v3_code.json")))
pop = sys.argv[1] if len(sys.argv) > 1 else "30"; lam = sys.argv[2] if len(sys.argv) > 2 else "60"; T = sys.argv[3] if len(sys.argv) > 3 else "9000"
fields = "\n".join(f"  {t} {n} = {v};" for n, t, v in code["vars"])
fields += "\n" + "\n".join(f"  {t} {n} = {d};" for n, t, d, _ in code["params"])
names = []
for t in code["tiers"]:
    n = t["n"]
    names.append(f"bg{n}")
    for i in range(t["cap"]):
        names += [f"p{n}_{i}", f"h{n}_{i}", f"c{n}_{i}", f"r{n}_{i}"] + ([f"s1_{i}"] if n == 1 else [])
fields += "\n  " + "\n  ".join(f"Sh {nm} = new Sh();" for nm in names)
funcs = "\n".join(f"  {rt} {n}() {{\n{b}\n  }}" for n, (rt, b) in code["functions"].items())
src = """import java.util.*;
public class H4 {
  static class Sh { double x, y; void setPos(double a, double b) { x = a; y = b; } void setVisible(boolean v) { } }
  static class Ev { void restart(double d) { } }
  static class Eng { void setRealTimeMode(boolean b) { } void setRealTimeScale(double s) { } Object getState() { return "RUNNING"; } }
  Eng getEngine() { return new Eng(); }
  Ev eTick = new Ev();
  Random rnd = new Random(5); double clock = 0;
  double time() { return clock; }
  Random getDefaultRandomGenerator() { return rnd; }
  double uniform() { return rnd.nextDouble(); }
  double triangular(double a, double m, double b) { double u = rnd.nextDouble(), c = (m - a) / (b - a); return u < c ? a + Math.sqrt(u * (b - a) * (m - a)) : b - Math.sqrt((1 - u) * (b - a) * (b - m)); }
  boolean randomTrue(double p) { return rnd.nextDouble() < p; }
""" + fields + "\n" + funcs + """
  public static void main(String[] a) throws Exception {
    H4 h = new H4(); h.population = Integer.parseInt(a[0]); h.user_arrival_rate = Double.parseDouble(a[1]); double T = Double.parseDouble(a[2]);
    h.initTables(); h.restartRun(); h.computeTier(); h.applyView();
    for (h.clock = 0; h.clock < T; h.clock += 1.0) {
      h.evUpTo = h.clock; h.runEvents(); h.dispatchAll();
      h.tilesUpdate(); h.hudStrings();
      if (((int) h.clock) % 1500 == 0) System.out.println(h.hdrTop + " | " + h.hdrSub);
      Thread.sleep(0, 200000);
    }
    System.out.println(h.hdrTop); System.out.println(h.hdrSub);
    for (int k = 0; k < 10; k++) System.out.println(h.tHdr[k] + " | " + h.tStat[k] + " | scr=" + h.tShown[k] + " mode=" + h.tMode[k]);
    String[] lab = {"M1","M2","M3","M4","M5","M6","M7","M8","M9","M10","M11","auth","retry","resub"};
    for (int i = 0; i < 14; i++) System.out.println(lab[i] + " now=" + h.mNow[i] + " paper=" + h.mRef[i]);
    for (String s : h.fx) System.out.println(s);
  }
}
"""
d = tempfile.mkdtemp()
open(os.path.join(d, "H4.java"), "w", encoding="utf-8").write(src)
r = subprocess.run([os.path.join(JRE, "javac.exe"), "H4.java"], cwd=d, capture_output=True, text=True)
if r.returncode:
    print(r.stdout[-4000:], r.stderr[-4000:]); sys.exit(1)
print("COMPILED OK")
o = subprocess.run([os.path.join(JRE, "java.exe"), "-cp", d, "H4", pop, lam, T], capture_output=True, text=True)
print(o.stdout[-5000:], o.stderr[-3000:])
