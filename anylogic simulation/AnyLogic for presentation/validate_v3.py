"""Compiles the engine from engine_java.py with AnyLogic's own JRE and replays the paper's experiments.

Prints simulated means (10 replications of 24 h, 30 min warm-up, as in the paper) next to the paper's values.
Run: python validate_v3.py [replications]
"""
import os, subprocess, sys, tempfile
import engine_java as E

JRE = r"C:\Program Files\AnyLogic 8.9 Personal Learning Edition\jre\bin"

PARAMS = [("user_arrival_rate", "double", "10"), ("population", "int", "0"), ("llmSlots", "int", "5"), ("authWorkers", "int", "2"),
          ("numSandboxWorkers", "int", "1"), ("budgetedContext", "boolean", "false"), ("patienceSeconds", "double", "120"),
          ("sandboxPatience", "double", "300"), ("loginSuccessProb", "double", "0.94"), ("baseTurns", "int", "30"),
          ("lazyExtraTurns", "int", "4"), ("passProbLazy", "double", "0.70"), ("passProbPerfectionist", "double", "0.80"),
          ("warmupSeconds", "double", "1800"), ("runLength", "double", "86400")]

# paper Table 2 (baseline capacities 5/1/2, E1 off): lambda -> (M10, M11, M1, M4, M5, M3)
T2 = {5: (0.0, 0.00, 13.0, 10.6, 8.1, 4.8), 10: (0.0, 0.00, 13.0, 23.1, 17.3, 10.5), 15: (0.0, 0.00, 13.1, 32.0, 23.9, 14.7),
      20: (0.0, 0.00, 13.3, 42.4, 32.0, 19.5), 25: (0.6, 0.10, 13.8, 54.3, 40.8, 24.7), 30: (1.5, 0.21, 15.3, 67.0, 49.2, 30.2),
      35: (3.0, 0.36, 18.6, 76.9, 57.4, 35.0), 40: (15.4, 1.65, 33.1, 86.5, 63.5, 38.9), 45: (79.7, 7.74, 68.9, 93.6, 64.6, 40.3),
      50: (246.9, 21.83, 101.4, 95.3, 61.0, 37.5), 55: (423.6, 34.24, 109.2, 95.8, 56.2, 34.5), 60: (654.2, 47.30, 113.8, 96.2, 51.1, 30.9),
      65: (818.7, 54.93, 116.0, 96.3, 48.5, 28.5), 70: (1011.6, 62.46, 117.7, 96.9, 42.4, 25.8), 75: (1221.8, 69.48, 119.2, 97.0, 36.8, 22.8),
      80: (1313.1, 71.57, 119.7, 97.2, 36.6, 22.2)}
# paper Table 3 at 60/h: (llm, sbx, E1) -> (M11, M2 session, M3, M4)
T3 = {(7, 2, False): (0.00, 52.5, 58.2, 92.1), (6, 2, True): (0.15, 45.6, 59.7, 87.6), (5, 1, False): (47.66, 89.3, 30.7, 96.3)}


def java_source():
    fields = "\n".join(f"  {t} {n} = {v};" for n, t, v in PARAMS + E.VARS)
    funcs = "\n".join(f"  {rt} {n}() {{\n{E.render(b)}\n  }}" for n, (rt, b) in E.FN.items())
    return """import java.util.*;
public class H3 {
  Random rnd = new Random();
  double uniform(){return rnd.nextDouble();}
  double triangular(double a,double m,double b){double u=rnd.nextDouble(),c=(m-a)/(b-a);return u<c?a+Math.sqrt(u*(b-a)*(m-a)):b-Math.sqrt((1-u)*(b-a)*(b-m));}
  boolean randomTrue(double p){return rnd.nextDouble()<p;}
  boolean pushHistory(){return true;}
  Random getDefaultRandomGenerator() { return rnd; }
""" + fields + "\n" + funcs + """
  double[] run(long seed){ rnd = new Random(seed); restartRun(); evUpTo = runLength; runEvents(); computeMetrics(); return mv.clone(); }
  public static void main(String[] a){
    int reps = Integer.parseInt(a[0]);
    H3 h = new H3();
    for (int i = 1; i + 6 < a.length + 1 && i < a.length; i += 6) {
      h.user_arrival_rate = Double.parseDouble(a[i]); h.llmSlots = Integer.parseInt(a[i+1]); h.numSandboxWorkers = Integer.parseInt(a[i+2]);
      h.authWorkers = Integer.parseInt(a[i+3]); h.budgetedContext = a[i+4].equals("1"); h.population = Integer.parseInt(a[i+5]);
      double[] s = new double[14];
      for (int r = 0; r < reps; r++) { double[] m = h.run(1000 + r); for (int k = 0; k < 14; k++) s[k] += m[k] / reps; }
      StringBuilder sb = new StringBuilder();
      for (int k = 0; k < 14; k++) sb.append(String.format("%.4f ", s[k]));
      System.out.println(sb);
    }
  }
}
"""


def main():
    reps = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    d = tempfile.mkdtemp()
    open(os.path.join(d, "H3.java"), "w", encoding="utf-8").write(java_source())
    r = subprocess.run([os.path.join(JRE, "javac.exe"), "H3.java"], cwd=d, capture_output=True, text=True)
    if r.returncode:
        print(r.stdout, r.stderr); sys.exit(1)
    cases = [(l, 5, 1, 2, 0, 0) for l in (10, 30, 45, 60)] + [(60, 7, 2, 2, 0, 0), (60, 6, 2, 2, 1, 0)]
    args = [str(x) for c in cases for x in c]
    out = subprocess.run([os.path.join(JRE, "java.exe"), "-cp", d, "H3", str(reps)] + args, capture_output=True, text=True)
    if out.returncode:
        print(out.stdout, out.stderr); sys.exit(1)
    print(f"{reps} replications x 24 h, warm-up 1800 s.  columns: sim | paper")
    print("M1 turn s | M2 session min | M3 thr/h | M4 LLM% | M5 sbx% | M7 maxQ | M8 wait s | M9 sbx wait | M10 aband | M11 aband% ")
    for c, line in zip(cases, out.stdout.strip().splitlines()):
        v = [float(x) for x in line.split()]
        lam, llm, sbx, au, e1, _ = c
        print(f"\nlambda={lam} llm={llm} sbx={sbx} E1={bool(e1)}")
        print(f"  sim   M1={v[0]:.1f} M2={v[1]:.1f} M3={v[2]:.1f} M4={v[3]:.1f} M5={v[4]:.1f} M7={v[6]:.1f} M8={v[7]:.2f} M9={v[8]:.1f} M10={v[9]:.1f} M11={v[10]:.2f}  login retries={v[12]:.1f} resubmits={v[13]:.1f}")
        if (llm, sbx, bool(e1)) == (5, 1, False) and lam in T2:
            p = T2[lam]
            print(f"  paper M1={p[2]} M3={p[5]} M4={p[3]} M5={p[4]} M10={p[0]} M11={p[1]}")
        if lam == 60 and (llm, sbx, bool(e1)) in T3:
            p = T3[(llm, sbx, bool(e1))]
            print(f"  paper M11={p[0]} M2={p[1]} M3={p[2]} M4={p[3]}")


if __name__ == "__main__":
    main()
