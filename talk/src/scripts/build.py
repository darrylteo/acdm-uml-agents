"""Assemble the talk:  py -I talk/src/scripts/build.py   (from anywhere)

Writes talk/talk.html: one offline file with fonts, D3 and images inlined.

Numbers are never typed into the slides. Write {{key}} in slides.html or PN['key'] in slides.js:
  - a key of paper/numbers.tex (\\pn{key} in the paper), produced by src/evaluate/paper_numbers.py, or
  - a key of talk/src/data/facts.json, a number the paper states in its prose, with the passage that states it.
The build stops if a key is missing, or if a facts.json passage is no longer in paper/main.tex.
"""
import base64
import json
import re
import sys
from pathlib import Path

TALK = Path(__file__).resolve().parents[2]
SRC = TALK / "src"
PAPER = TALK.parent / "paper"


def paper_numbers():
    tex = (PAPER / "numbers.tex").read_text(encoding="utf-8")
    return dict(re.findall(r"\\@namedef\{pn@([^}]*)\}\{([^}]*)\}", tex))


def facts():
    main = re.sub(r"\s+", " ", (PAPER / "main.tex").read_text(encoding="utf-8"))
    out, bad = {}, []
    for k, f in json.loads((SRC / "data" / "facts.json").read_text(encoding="utf-8")).items():
        if f["passage"] not in main:
            bad.append(k)
        out[k] = f["value"]
    if bad:
        sys.exit("facts.json passages not found in paper/main.tex: " + ", ".join(bad))
    return out


def numbers():
    pn = paper_numbers()
    fx = facts()
    clash = set(pn) & set(fx)
    if clash:
        sys.exit("facts.json repeats keys of numbers.tex: " + ", ".join(sorted(clash)))
    return {**pn, **fx, **boxes(pn)}


EVAL = TALK.parent / "src" / "evaluate"
GROUP = {"multi": "multi", "single": "single", "single_high": "singlehigh", "noscaffold": "noscaffold"}


def boxes(pn, draws=10000):
    """Researcher grades pooled for slides 8 to 10, where the two researchers are not the point: each item's grade
    is the mean of researcher A's and B's, so the pooled mean of a configuration is exactly the mean of the paper's
    two (the build checks this). Its 95% interval and the box edges (25th and 75th percentile) come from a
    percentile bootstrap over the items, resampled the way reliability.py resamples. Keys: {task}:R:{conf},
    {task}:R:{conf}:ci, box:{task}:R:{conf}. Each researcher's own mean is first recomputed and checked against
    the paper, so the pooled figures rest on the same grades."""
    import random
    out = {}
    for task in ("recall", "precision"):
        key = json.loads((EVAL / "sample" / f"{task}_key.json").read_text(encoding="utf-8"))["items"]
        g = {r: {i: v["credit"] for i, v in json.loads((EVAL / "graders" / f"grades_{task}_grader_{r}.json").read_text(encoding="utf-8"))["grades"].items()
                 if v.get("credit") is not None} for r in ("A", "B")}
        for run_dir, conf in GROUP.items():
            ids = [i for i in g["A"] if i in g["B"] and key[i]["run"].split("/")[0] == run_dir]
            for r in ("A", "B"):
                m = sum(g[r][i] for i in ids) / len(ids)
                if abs(m - float(pn[f"{task}:{r}:{conf}"])) > 0.005:
                    sys.exit(f"{task}:{r}:{conf}: recomputed mean {m:.3f} is not the paper's {pn[f'{task}:{r}:{conf}']}")
            xs = [(g["A"][i] + g["B"][i]) / 2 for i in ids]
            mean = sum(xs) / len(xs)
            rng = random.Random(0)
            ms = sorted(sum(rng.choice(xs) for _ in xs) / len(xs) for _ in range(draws))
            q = lambda p: ms[min(draws - 1, int(p * draws))]
            k = f"{task}:R:{conf}"
            out[k] = f"{mean:.2f}"
            out[k + ":ci"] = f"[{q(.025):.2f}, {q(.975):.2f}]"
            out["box:" + k] = f"[{q(.25):.3f}, {q(.75):.3f}]"
    return out


RUNS = TALK.parent / "src" / "runs"
MODELS = {"single": "single/run_01", "noscaffold": "noscaffold/run_02"}  # run_01 is the paper's Fig. 2; run_02 has the probe's median 13 classes
DETAIL = ("TimeQuantity", "ALDT", "Milestone", "LandedMilestone", "Flight")


def model_data():
    """The generated models the slides draw, read from the release package so every name is as generated."""
    out = {}
    for key, run in MODELS.items():
        m = json.loads((RUNS / run / "model.json").read_text(encoding="utf-8"))
        out[key] = {
            "run": run,
            "classes": [{"n": c["name"], "p": c["package"], "s": c["stereotype"], "a": len(c["attributes"]),
                         "o": len(c["operations"]), "m": c["source_milestones"]} for c in m["classes"]],
            "detail": {c["name"]: {"a": [[a["name"], a["type"]] for a in c["attributes"]],
                                   "o": [[o["name"], [[p["name"], p["type"]] for p in o.get("parameters", [])]] for o in c["operations"]]}
                       for c in m["classes"] if c["name"] in DETAIL},
            "gen": [[r["source"], r["target"]] for r in m["relationships"] if r["type"] == "generalization"],
            "relationships": len(m["relationships"]),
        }
    return json.dumps(out, separators=(",", ":"))


def fill(text, pn, where):
    missing = sorted({k for k in re.findall(r"\{\{([^}]+)\}\}", text) if k not in pn})
    if missing:
        sys.exit(f"{where}: unknown number keys " + ", ".join(missing))
    return re.sub(r"\{\{([^}]+)\}\}", lambda m: pn[m.group(1)].strip("$"), text)  # $+0.09$ is LaTeX math in numbers.tex


def assemble() -> str:
    pn = numbers()
    used_js = set(re.findall(r"PN\['([^']+)'\]", (SRC / "slides.js").read_text(encoding="utf-8")))
    missing = sorted(used_js - set(pn))
    if missing:
        sys.exit("slides.js: unknown number keys " + ", ".join(missing))
    used = used_js | set(re.findall(r"\{\{([^}]+)\}\}", (SRC / "slides.html").read_text(encoding="utf-8")))
    html = (SRC / "shell.html").read_text(encoding="utf-8")
    rep = {
        "<!--SLIDES-->": fill((SRC / "slides.html").read_text(encoding="utf-8"), pn, "slides.html"),
        "/*THEME*/": (SRC / "theme.css").read_text(encoding="utf-8"),
        "/*DECKCSS*/": (SRC / "deck.css").read_text(encoding="utf-8"),
        "/*CHIBIJS*/": (SRC / "chibi.js").read_text(encoding="utf-8"),
        "/*SLIDESJS*/": (SRC / "slides.js").read_text(encoding="utf-8"),
        "/*ENGINEJS*/": (SRC / "engine.js").read_text(encoding="utf-8"),
        "/*PN*/": json.dumps(pn, separators=(",", ":")),
        "/*MODEL*/": model_data(),
    }
    css = (SRC / "vendor" / "fonts-local.css").read_text(encoding="utf-8")
    css = re.sub(r"url\((vendor/[^)]+)\)", lambda m: "url(data:font/woff2;base64," +
                 base64.b64encode((SRC / m.group(1)).read_bytes()).decode() + ")", css)
    rep["<!--FONTS-->"] = "<style>\n" + css + "\n</style>"
    rep["<!--D3-->"] = "<script>\n" + (SRC / "vendor" / "d3.v7.9.0.min.js").read_text(encoding="utf-8") + "\n</script>"
    for k, v in rep.items():
        assert k in html, k
        html = html.replace(k, v)
    mime = {".jpg": "image/jpeg", ".png": "image/png", ".svg": "image/svg+xml"}
    html = re.sub(r'src="(assets/[^"]+)"', lambda m: 'src="data:' + mime[Path(m.group(1)).suffix.lower()] + ';base64,' +
                  base64.b64encode((SRC / m.group(1)).read_bytes()).decode() + '"', html)
    return ('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n' +
            html.replace('<div id="viewport">', '</head>\n<body>\n<div id="viewport">', 1) + "\n</body>\n</html>\n")


def main():
    out = TALK / "talk.html"
    out.write_text(assemble(), encoding="utf-8")
    print("built", out.name, out.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
