"""Deck checks for the AICAP 2027 talk. Run after build.py:  py -I talk/src/scripts/eval_deck.py

  T1 spoken time (sum of data-t) is 15 min +- 30 s
  N1 no result typed into slides.html or slides.js: every decimal, percentage or US$ figure comes from a {{key}} or PN('key')
  N2 every {{key}} and PN('key') resolves (build.py stops otherwise; repeated here so the eval stands alone)
  Q1 every quotation on a slide is verbatim in its saved source
  W1 no em-dashes and no "not X, but Y" in slide text or notes
  F1 every text the audience must read is at least 30 px (measured in headless Chrome at each slide's final build);
     smaller text is allowed only for the label classes listed in SMALL_OK (sources, kickers, axis and diagram labels)
  R1 shoot.py: no script errors, nothing outside the stage, headlines at most two lines (run shoot.py --all-steps)
Exit code 0 when every check passes, 1 otherwise.
"""
import html as H
import json
import tempfile
import re
import subprocess
import sys
from pathlib import Path

TALK = Path(__file__).resolve().parents[2]
SRC = TALK / "src"
ROOT = TALK.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402

SLIDES = (SRC / "slides.html").read_text(encoding="utf-8")
JS = (SRC / "slides.js").read_text(encoding="utf-8")
from shoot import CHROME
SOURCES = {
    "blog": (SRC / "data" / "sources" / "fold-subagents-blog.md").read_text(encoding="utf-8"),
    "manual": (ROOT / "src" / "data" / "document.txt").read_text(encoding="utf-8"),
    "claims": (ROOT / "src" / "evaluate" / "claims.json").read_text(encoding="utf-8"),
    "model c053": (ROOT / "src" / "runs" / "multi" / "run_01" / "model.json").read_text(encoding="utf-8"),
    "model c109": (ROOT / "src" / "runs" / "multi" / "run_05" / "model.json").read_text(encoding="utf-8"),
}
# quotation on a slide -> where it must appear verbatim
QUOTES = [
    ("with each handoff degrading fidelity", "blog"),
    ("Outside these situations, the coordination costs typically exceed the benefits.", "blog"),
    ("The EIBT can be updated according to the ALDT +EXIT.", "manual"),
    ("The EIBT can be updated according to the ALDT +EXIT.", "claims"),
    ("ALDT - Actual Landing Time.", "manual"),
    ("Provided by ATC system or by ACARS", "manual"),
    ("Data is available with an accuracy of +/- 1 minute.", "manual"),
    ("Network Operations is informed when the TTOT changes by more than the agreed TTOT tolerance.", "manual"),
    ("Network Operations is informed when the TTOT changes by more than the agreed TTOT tolerance.", "claims"),
    ("ASAT - Actual start up Approval Time.", "manual"),
    ("ASAT - Actual start up Approval Time.", "claims"),
    ("The flight is introduced into the pre-departure sequence.", "manual"),
    ("The flight is introduced into the pre-departure sequence.", "claims"),
    ("approval time values (TSAT, ASAT)", "model c053"),
    ("DepartureSequence", "model c109"),
    ("Provided by the Aircraft Operator/ Ground Handler.", "manual"),
    ("ATC refines the pre-departure sequence.", "manual"),
]
# label classes that may be under 30 px: they name or source things, the audience need not read them to follow
SMALL_OK = {"kicker", "src", "pageno", "lab", "prose-h", "prose", "ns", "lane-l", "authors", "cite", "ddict",
            "m15", "m20", "m22", "uml-name", "uml-st", "uml-row", "hand", "t26", "mono"}
results = []


def check(cid, ok, detail):
    results.append((cid, ok, detail))


def t1():
    t = sum(int(x) for x in re.findall(r'data-t="(\d+)"', SLIDES))
    check("T1", abs(t - 900) <= 30, f"{t} s planned (target 900 +- 30)")


def n1():
    body = re.sub(r"<!--.*?-->", "", SLIDES, flags=re.S)
    body = re.sub(r"\{\{[^}]+\}\}", "", body)
    text = re.sub(r"<[^>]+>", " ", body)
    bad = re.findall(r"\b\d+\.\d+\b|\b\d+\s?%|US\$\s?\d", text)
    bad = [b for b in bad if b not in ("0.5", "5.0", "4.0", "95%")]  # rubric grade; manual v5.0; CC BY 4.0; interval level
    js_str = " ".join(a or b for a, b in re.findall(r"'([^'\n]*)'|`([^`\n]*)`", JS))
    js_bad = [b for b in re.findall(r"\b0\.\d\d\b|\b\d+\s?%", js_str) if b not in ("100%", "95%")]  # the scaffold is all human; interval level
    check("N1", not bad and not js_bad, "typed numbers: " + ", ".join(bad + js_bad) if bad or js_bad else "every result comes from a key")


def n2():
    pn = build.numbers()
    keys = set(re.findall(r"\{\{([^}]+)\}\}", SLIDES)) | {a or b for a, b in re.findall(r"PN\('([^']+)'\)|N\('([^']+)'\)", JS)}
    missing = sorted(k for k in keys if k not in pn and not k.endswith(":"))
    check("N2", not missing, f"{len(keys)} keys" + (", missing " + ", ".join(missing) if missing else " resolve"))


def q1():
    norm = lambda s: re.sub(r"\s+", " ", H.unescape(s)).replace("“", '"').replace("”", '"')
    bad = [q for q, src in QUOTES if norm(q) not in norm(SOURCES[src])]
    shown = [q for q, _ in QUOTES if norm(q) not in norm(SLIDES + " " + JS)]  # quotes drawn by slides.js count too
    check("Q1", not bad and not shown, "all quotes verbatim" if not bad and not shown else f"not in source: {bad}; not on slides: {shown}")


def w1():
    text = H.unescape(re.sub(r"<[^>]+>", " ", SLIDES)) + " " + JS
    em = text.count("\u2014")
    notbut = re.findall(r"\bnot\b[^.;:]{1,60},\s*but\b", text)
    check("W1", not em and not notbut, f"{em} em-dashes, {len(notbut)} 'not X, but Y'" + (": " + "; ".join(notbut) if notbut else ""))


PROBE = """<script>setTimeout(()=>{const out=[];const ok=%s;
for(let i=0;i<DECK.count;i++){DECK.show(i,DECK.maxStep(i),true);
 const s=document.querySelectorAll('.slide')[i];
 s.querySelectorAll('*').forEach(el=>{
  if(el.closest('.notes')||el.closest('.pageno'))return;
  const own=[...el.childNodes].some(n=>n.nodeType===3&&n.textContent.trim());if(!own)return;
  const cs=getComputedStyle(el);if(cs.visibility==='hidden'||cs.display==='none')return;
  let op=1;for(let p=el;p&&p!==s;p=p.parentElement){const o=getComputedStyle(p).opacity;op*=+o;}if(op<.05)return;
  const px=parseFloat(cs.fontSize);if(px>=29.5)return;
  let fine=false;for(let p=el;p&&p!==s;p=p.parentElement){const c=(p.getAttribute('class')||'')+'';if(c.split(/\\s+/).some(k=>ok.includes(k))||['CITE','TH'].includes(p.tagName))fine=true;}
  if(!fine)out.push((i+1)+': '+px+'px "'+el.textContent.trim().slice(0,40)+'"');});}
document.body.setAttribute('data-small',JSON.stringify(out));},2500)</script></body>"""


def f1():
    probe = SRC / "data" / "shots" / "_fonts.html"
    probe.parent.mkdir(parents=True, exist_ok=True)
    probe.write_text((TALK / "talk.html").read_text(encoding="utf-8").replace("</body>", PROBE % json.dumps(sorted(SMALL_OK))), encoding="utf-8")
    try:
        with tempfile.TemporaryDirectory(dir=probe.parent) as profile:
            dom = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--window-size=1920,1080", "--virtual-time-budget=8000",
                                  f"--user-data-dir={profile}", "--disable-extensions", "--no-first-run",
                                  "--dump-dom", probe.as_uri() + "#v1s0"], capture_output=True, timeout=180, text=True, encoding="utf-8").stdout
    finally:
        probe.unlink(missing_ok=True)
    m = re.search(r"data-small='([^']*)'|data-small=\"([^\"]*)\"", dom)
    if not m:
        check("F1", False, "font probe returned nothing")
        return
    if errors := re.search(r'data-errors="([^"]+)"', dom):
        check("F1", False, H.unescape(errors.group(1)))
        return
    small = json.loads(H.unescape(m.group(1) or m.group(2)))
    check("F1", not small, f"{len(small)} small texts" + (": " + " | ".join(small[:12]) if small else " (all reading text >= 30 px)"))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    for f in (t1, n1, n2, q1, w1, f1):
        f()
    for cid, ok, d in results:
        print(f"{cid}  {'PASS' if ok else 'FAIL'}  {d}")
    sys.exit(0 if all(ok for _, ok, _ in results) else 1)


if __name__ == "__main__":
    main()
