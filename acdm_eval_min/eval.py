"""Blind precision and recall grading of UML class models of the A-CDM milestone document.
Python 3.10+, standard library only.

  python eval.py pages --grader anna models/multi/run1.json models/single/run1.json ...
      draws 200 precision items and 200 recall items over the given models, and writes two self-contained
      grading pages, grading/grade_precision_anna.html and grading/grade_recall_anna.html
  python eval.py score grades_precision_anna.json grades_recall_anna.json
      precision and recall from the grader's two exports

A model is a JSON file in the paper's schema (README.md). Models are grouped into configurations by folder:
models/multi/run1.json is run 'run1' of configuration 'multi' (a file named model.json takes its folder's name
as the run: runs/multi/run_01/model.json is multi/run_01). The pages show every model under an anonymous id
(m00, m01, ...), so the grader cannot tell which configuration made an item. sample/*_key.json says which;
never show it to the grader.

Recall is graded on the paper's claim inventory: the 326 claims of data.json, drawn from every sentence of the
document and decided by two reviewers.

The code below the line 'copied from the paper' is the paper's own (src/evaluate/match.py, paths.py and
sample.py in this repository), copied function by function with module prefixes removed. Do not edit it.
"""
import argparse
import hashlib
import json
import math
import random
import re
import statistics
import sys
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAMPLE, PAGES = HERE / "sample", HERE / "grading"
D = json.loads((HERE / "data.json").read_text(encoding="utf-8"))
MILESTONES = D["milestones"]            # number, name
SENTENCES = D["sentences"]              # the document, split into numbered sentences
CLAIMS = D["claims"]                    # the claim inventory recall is graded on
FIELD_LABELS = {"definition": "Definition", "origin_and_priority": "Origin and priority", "timing": "Timing",
                "data_quality": "Data Quality", "effect": "Effect", "procedures": "Procedures",
                "operational_status": "Operational Status (changes to)", "action_on_cdm": "Action on CDM Operation (ACISP)"}
POOL_LEXICAL, HIGHLIGHT = 5, 3          # recall shortlist length; sentences highlighted on a precision item
BOOT = 2000
KINDS = ["class", "attribute", "operation", "enumeration", "relationship"]


# ------------------------------------------------------------------ the models

def label(path: Path) -> str:
    """'configuration/run' from the file's place: models/multi/run1.json -> multi/run1, runs/multi/run_01/model.json -> multi/run_01."""
    p = path.resolve()
    return f"{p.parent.parent.name}/{p.parent.name}" if p.stem == "model" else f"{p.parent.name}/{p.stem}"


def model_files(args: list[str]) -> list[Path]:
    """The model files named on the command line: files, folders (every .json below them), or patterns such as
    models/*/*.json, expanded here because Windows shells pass them on unexpanded."""
    out = []
    for a in args:
        p = Path(a)
        if p.is_dir():
            found = sorted(p.rglob("*.json"))
        elif any(ch in a for ch in "*?["):
            found = sorted(Path().glob(a))
        else:
            found = [p]
        if not found:
            sys.exit(f"no model files found for {a!r}")
        out += [f for f in found if f not in out]
    return out


def load_models(args: list[str]) -> dict[str, dict]:
    models = {}
    for f in model_files(args):
        lab = label(f)
        if lab in models:
            sys.exit(f"two models are both called {lab}; give each run its own file name")
        try:
            m = json.loads(f.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as e:
            sys.exit(f"{f}: cannot read it as JSON ({e})")
        if not isinstance(m, dict) or not m.get("classes"):
            sys.exit(f"{f}: no 'classes' list at the top level; see README.md for the format")
        bad = [x for k in ("classes", "enumerations", "relationships") for x in m.get(k, []) if not isinstance(x, dict)] + \
              [x for c in m["classes"] if isinstance(c, dict) for k in ("attributes", "operations") for x in c.get(k, []) if not isinstance(x, dict)]
        if bad:
            sys.exit(f"{f}: every class, attribute, operation, enumeration and relationship must be a JSON object with a name; "
                     f"found {bad[0]!r}; see README.md")
        # fields the schema has but a model may leave out; their absence never changes what is sampled
        for k in ("classes", "enumerations", "relationships"):
            m.setdefault(k, [])
        for c in m["classes"]:
            for k, v in (("stereotype", ""), ("package", ""), ("definition", ""), ("source_milestones", []),
                         ("attributes", []), ("operations", [])):
                c.setdefault(k, v)
            # a class's constraints are shown as part of its definition, every field of each, one per line; the
            # rubric treats what is held only in a definition as text (0.5), as for the paper's descriptions
            lines = []
            for k in c.get("constraints") or []:
                head = f"Constraint {k.get('id', '')}" + (f" ({k['type']})" if k.get("type") else "")
                rest = [f"{f.replace('_', ' ').capitalize()}: {v}" for f, v in k.items() if f not in ("id", "type") and v]
                lines.append(head + ". " + " ".join(r if r.endswith(".") else r + "." for r in rest))
            if lines:
                c["definition"] = "\n".join(([c["definition"]] if c["definition"] else []) + lines)
            for a in c["attributes"]:
                a.setdefault("type", ""), a.setdefault("description", "")
            for o in c["operations"]:
                o.setdefault("parameters", []), o.setdefault("returns", ""), o.setdefault("description", "")
                for q in o["parameters"]:
                    q.setdefault("type", "")
        for e in m["enumerations"]:
            e.setdefault("package", ""), e.setdefault("literals", []), e.setdefault("source_milestones", [])
        for r in m["relationships"]:
            for k, v in (("type", "association"), ("label", ""), ("source_multiplicity", ""), ("target_multiplicity", ""),
                         ("source_milestones", [])):
                r.setdefault(k, v)
        models[lab] = m
    return models


# ------------------------------------------------------------------ the samples

def aliases(labels: list[str], seed: int) -> dict[str, str]:
    """run label -> m00..; one shuffle from the seed, so both samples share it."""
    labels = sorted(labels)
    random.Random(seed).shuffle(labels)
    return {lab: f"m{i:02d}" for i, lab in enumerate(labels)}


def draw_precision(models: dict, alias: dict, n: int, seed: int):
    """sample.py draw_precision: uniform over (run, element, cited milestone). An element that cites no
    milestone enters once and is shown under the milestone whose text names it most (the paper's models all
    cite; other pipelines may not)."""
    rng = random.Random(seed)
    names = {m["number"]: m["name"] for m in MILESTONES}
    ms_tokens: dict[int, list[str]] = {}
    for s in SENTENCES:
        ms_tokens.setdefault(s["milestone"], []).extend(tokens(s["text"]))
    pop = []
    for lab, m in models.items():
        for e in elements(m):
            e["cites"] = [x for x in e["cites"] if x in names]
            if e["cites"]:
                pop += [(lab, e, ms) for ms in e["cites"]]
            else:
                e["cites"] = sorted(names)
                nt = set(name_sequence(e))
                pop.append((lab, e, max(names, key=lambda k: (len(nt & set(ms_tokens[k])), -k))))
    n = min(n, len(pop))
    pick = rng.sample(pop, n)
    rng.shuffle(pick)
    items, key = [], {}
    for i, (lab, e, drawn) in enumerate(pick, start=1):
        iid = f"g{i:03d}"
        ms = shown_milestone(e, drawn, ms_tokens)
        items.append({"id": iid, "task": "precision", "model": alias[lab], "milestone": ms, "milestone_name": names[ms],
                      "element": element_card(e, models[lab]),
                      "sentences": highlight(milestone_sentences(ms), element_words(e))})
        key[iid] = {"run": lab, "path": e["path"], "kind": e["kind"], "milestone": ms, "drawn_milestone": drawn}
    document = [{"number": k, "name": names[k], "sentences": milestone_sentences(k)} for k in sorted(names)]
    return items, key, len(pop), {}, document


def draw_recall(models: dict, alias: dict, n: int, seed: int):
    """sample.py draw_recall: uniform over (run, claim); the shortlist is the paper's lexical ranking."""
    rng = random.Random(seed)
    names = {m["number"]: m["name"] for m in MILESTONES}
    pop = [(lab, c) for lab in models for c in CLAIMS]
    n = min(n, len(pop))
    pick = rng.sample(pop, n)
    rng.shuffle(pick)
    items, key = [], {}
    for i, (lab, c) in enumerate(pick, start=1):
        iid = f"c{i:03d}"
        pool = rank_candidates(c, models[lab])
        field_sents = [{"id": s["id"], "text": s["text"], "hl": s["id"] == c["sentence_id"]}
                       for s in SENTENCES if s["milestone"] == c["milestone"] and s["field"] == c["field"]]
        items.append({"id": iid, "task": "recall", "model": alias[lab], "milestone": c["milestone"], "milestone_name": names[c["milestone"]],
                      "field": FIELD_LABELS[c["field"]],
                      "claim": {k: c[k] for k in ("id", "text", "kind", "owner", "rel_type")},
                      "field_sentences": field_sents, "candidates": pool, "owner_classes": owner_classes(c, models[lab])})
        key[iid] = {"run": lab, "claim": c["id"], "kind": c["kind"], "pool": pool, "judge_paths": [], "lexical_paths": pool}
    return items, key, len(pop), {alias[lab]: display_model(m) for lab, m in models.items()}, []


def pages(args):
    models = load_models(args.models)
    alias = aliases(list(models), args.seed)
    built = []
    for task, draw in (("precision", draw_precision), ("recall", draw_recall)):
        items, key, pop, shown, document = draw(models, alias, args.n, args.seed)
        d = {"task": task, "seed": args.seed, "n": len(items), "population": pop, "items": items, "models": shown,
             "document": document, "grader": args.grader.lower(), "start": None}
        # what the grader sees per item, hashed, so the page's saved state cannot outlive a change to the sample,
        # and an export can be checked against the key it is scored with
        d["fingerprint"] = hashlib.sha1(json.dumps([(i["id"], i.get("milestone"), i.get("candidates"), i["element"]["path"] if "element" in i else i["claim"]["id"])
                                                   for i in items], sort_keys=True).encode()).hexdigest()[:10]
        old = SAMPLE / f"{task}_key.json"
        if old.exists() and not args.overwrite and json.loads(old.read_text(encoding="utf-8")).get("fingerprint") != d["fingerprint"]:
            sys.exit(f"sample/ already holds a different {task} sample, which any grading done so far is keyed to. "
                     "Score that grading first, or move sample/ away, or pass --overwrite to replace it.")
        built.append((task, d, key, pop))
    SAMPLE.mkdir(exist_ok=True)
    PAGES.mkdir(exist_ok=True)
    for task, d, key, pop in built:
        (SAMPLE / f"{task}_key.json").write_text(json.dumps({"task": task, "seed": args.seed, "n": d["n"], "population": pop, "fingerprint": d["fingerprint"],
                                                             "models": {v: k for k, v in alias.items()}, "items": key}, indent=1), encoding="utf-8")
        html = (HERE / "grade_page.html").read_text(encoding="utf-8")
        html = html.replace("__DATA__", json.dumps(d, ensure_ascii=False).replace("</", "<\\/")).replace("__TASK__", task)
        out = PAGES / f"grade_{task}_{d['grader']}.html"
        out.write_text(html, encoding="utf-8")
        per = {}
        for k in key.values():
            per[k["run"].split("/")[0]] = per.get(k["run"].split("/")[0], 0) + 1
        print(f"{task}: {d['n']} of {pop} items over {len(models)} models, per configuration {dict(sorted(per.items()))} -> {out.relative_to(HERE)}")
    print("send the grader the two pages (precision first). Keep sample/ to yourself: it says which model made each item.")


# ------------------------------------------------------------------ the scores

def pct(ms):
    return ms[max(0, round(0.025 * BOOT) - 1)], ms[min(BOOT - 1, round(0.975 * BOOT) - 1)]


def score(args):
    """Precision (or recall) is the mean grade, 1, 0.5 or 0, over the graded items, with a 95% percentile-bootstrap
    interval (2,000 resamples, seed 0), overall and per kind of element, per configuration. With two or more
    configurations, every pair: the difference, its interval (each configuration resampled on its own), whether
    it is significant (the interval excludes 0), and the smallest difference the sample detects at 80% power,
    MDE = (1.96 + 0.84) * sqrt(s_a^2/n_a + s_b^2/n_b)."""
    for f in args.grades:
        try:
            g = json.loads(Path(f).read_text(encoding="utf-8-sig"))
            task = g["task"]
        except (OSError, json.JSONDecodeError, KeyError) as e:
            sys.exit(f"{f}: not a grades export from a grading page ({e})")
        kp = SAMPLE / f"{task}_key.json"
        if not kp.exists():
            sys.exit(f"{kp} is missing: score in the folder where the pages were made, with its sample/ folder")
        K = json.loads(kp.read_text(encoding="utf-8"))
        if g.get("fingerprint") and g["fingerprint"] != K.get("fingerprint"):
            sys.exit(f"{f} was graded on a different sample from the one in sample/ (pages was rerun on other models since); "
                     "score it with the sample/ folder its pages were made with")
        key = K["items"]
        rows: dict[tuple[str, str], list[float]] = {}
        for iid, v in g["grades"].items():
            if v.get("credit") is None or iid not in key:
                continue
            conf = key[iid]["run"].split("/")[0]
            for kd in (key[iid]["kind"], "all"):
                rows.setdefault((conf, kd), []).append(float(v["credit"]))
        rng = random.Random(0)
        confs = sorted({c for c, _ in rows})
        graded = sum(len(rows[(c, "all")]) for c in confs)
        print(f"\n{task.upper()}  (grader {g.get('grader')}, {graded} of {len(key)} items graded)\n\n  mean grade [95% CI] (n)")
        for kd in ["all"] + KINDS:
            cells = []
            for c in confs:
                xs = rows.get((c, kd), [])
                if len(xs) > 1:
                    lo, hi = pct(sorted(statistics.mean(rng.choice(xs) for _ in xs) for _ in range(BOOT)))
                    cells.append(f"{c}: {statistics.mean(xs):.2f} [{lo:.2f}, {hi:.2f}] ({len(xs)})")
                elif xs:
                    cells.append(f"{c}: {xs[0]:.2f} (1)")
            if cells:
                print(f"  {kd:13s}" + "   ".join(cells))
        if len(confs) > 1:
            print("\n  difference, first minus second [95% CI], significance, MDE at 80% power")
            for kd in ["all"] + KINDS:
                for a, b in combinations(confs, 2):
                    xs, ys = rows.get((a, kd), []), rows.get((b, kd), [])
                    if len(xs) > 1 and len(ys) > 1:
                        lo, hi = pct(sorted(statistics.mean(rng.choice(xs) for _ in xs) - statistics.mean(rng.choice(ys) for _ in ys) for _ in range(BOOT)))
                        mde = 2.80 * math.sqrt(statistics.variance(xs) / len(xs) + statistics.variance(ys) / len(ys))
                        sig = "significant" if lo > 0 or hi < 0 else "not significant"
                        print(f"  {kd:13s}{a} - {b}: {statistics.mean(xs) - statistics.mean(ys):+.2f} [{lo:+.2f}, {hi:+.2f}]  {sig}  MDE {mde:.2f}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pages", help="draw the samples and write the two grading pages")
    p.add_argument("models", nargs="+", help="the model JSON files")
    p.add_argument("--grader", required=True, help="the grader's name")
    p.add_argument("--n", type=int, default=200, help="items per task (default 200)")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--overwrite", action="store_true", help="replace a different sample already in sample/")
    s = sub.add_parser("score", help="precision and recall from the grader's exports")
    s.add_argument("grades", nargs="+", help="grades_precision_<name>.json and/or grades_recall_<name>.json")
    args = ap.parse_args()
    (pages if args.cmd == "pages" else score)(args)


# ================================================================== copied from the paper

# src/evaluate/py: name normalisation


STOPWORDS = {"of", "the", "a", "an", "and"}


MILESTONE_NUMBER = re.compile(r"m\d{1,2}")            # 'M9', 'M15'


TIME_PREFIXES = {"scheduled", "estimated", "target", "actual", "calculated"}   # scaffold.md line 15


TEXT_STOPWORDS = STOPWORDS | {"to", "in", "on", "for", "by", "at", "is", "are", "be", "as", "or", "with",
                              "from", "that", "this", "it", "its", "which", "when", "if", "not", "used"}


def _load_abbreviations() -> dict[str, str]:
    """Upper-cased keys, each also indexed without its hyphen ('T-DPI' and 'TDPI')."""
    d = D["abbreviations"]
    out = {}
    for k, v in (d["abbreviations"] | d["document_defined"]).items():
        out[k.upper()] = v
        out.setdefault(k.upper().replace("-", ""), v)
    return out


ABBR = _load_abbreviations()


def _split(name: str) -> list[str]:
    """'TobtFeasibilityCheck' -> ['Tobt','Feasibility','Check']; 'A-SMGCS' -> ['A','SMGCS']."""
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)          # camelCase boundary
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", s)           # 'CDMPlatform' -> 'CDM Platform'
    return [t for t in re.split(r"[^A-Za-z0-9]+", s) if t]


def _singular(tok: str) -> str:
    if len(tok) <= 3 or not tok.endswith("s") or tok.endswith(("ss", "us", "is")):
        return tok
    if tok.endswith("ies"):
        return tok[:-3] + "y"
    if tok.endswith(("sses", "uses", "xes", "ches", "shes")):
        return tok[:-2]
    return tok[:-1]


def tokens(text: str) -> list[str]:
    """Folded, abbreviation-expanded, singularised tokens of a name or a sentence."""
    raw = text.strip()
    if raw.upper() in ABBR:                                       # whole name is an abbreviation
        return tokens(ABBR[raw.upper()])
    toks = _split(raw)
    out: list[str] = []
    i = 0
    while i < len(toks):
        t = toks[i]
        two = f"{t}-{toks[i + 1]}".upper() if i + 1 < len(toks) else None
        if two in ABBR:                                           # 'E', 'Dpi' -> E-DPI
            out.extend(_split(ABBR[two])); i += 2; continue
        one = t.upper() if t.upper() in ABBR else _singular(t).upper()   # 'Eldts' -> ELDT
        if one in ABBR:
            out.extend(_split(ABBR[one])); i += 1; continue
        out.append(t); i += 1
    return [_singular(w.lower()) for w in out]


def content_words(text: str) -> set[str]:
    return {w for w in tokens(text) if w not in TEXT_STOPWORDS and not w.isdigit()}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a or b else 0.0


# src/evaluate/py: element paths


def rel_path(r: dict) -> str:
    return f"{r['source']}->{r['target']} [{r['type']}]"


def elements(model: dict) -> list[dict]:
    """Every scorable element with its path, kind, citations, and display content.
    Attributes and operations inherit their class's citations (src/evaluate/paths.py)."""
    out = []
    for c in model.get("classes", []):
        cites = list(c.get("source_milestones", []))
        out.append({"path": c["name"], "kind": "class", "cites": cites, "class": c["name"],
                    "content": {"name": c["name"], "stereotype": c["stereotype"], "package": c["package"],
                                "definition": c["definition"]}})
        for a in c.get("attributes", []):
            out.append({"path": f"{c['name']}.{a['name']}", "kind": "attribute", "cites": cites, "class": c["name"],
                        "content": {"name": a["name"], "type": a["type"], "description": a["description"]}})
        for o in c.get("operations", []):
            params = ", ".join(f"{p['name']}: {p['type']}" for p in o.get("parameters", []))
            out.append({"path": f"{c['name']}.{o['name']}()", "kind": "operation", "cites": cites, "class": c["name"],
                        "content": {"signature": f"{o['name']}({params}): {o['returns']}", "description": o["description"]}})
    for e in model.get("enumerations", []):
        out.append({"path": e["name"], "kind": "enumeration", "cites": list(e.get("source_milestones", [])), "class": e["name"],
                    "content": {"name": e["name"], "package": e["package"], "literals": list(e["literals"])}})
    for r in model.get("relationships", []):
        out.append({"path": rel_path(r), "kind": "relationship", "cites": list(r.get("source_milestones", [])), "class": None,
                    "content": {"type": r["type"], "source": r["source"], "target": r["target"], "label": r["label"],
                                "source_multiplicity": r["source_multiplicity"], "target_multiplicity": r["target_multiplicity"]}})
    return out


def index(model: dict) -> dict[str, dict]:
    """path -> element, plus lookups the credit rule needs."""
    return {e["path"]: e for e in elements(model)}


# src/evaluate/sample.py: the samples


def element_words(e: dict) -> set[str]:
    c = e["content"]
    text = " ".join(str(v) for k, v in c.items() if k not in ("source_multiplicity", "target_multiplicity"))
    if e.get("class") and e["kind"] in ("attribute", "operation"):
        text += " " + e["class"]
    return content_words(text)


def own_words(e: dict) -> set[str]:
    """Content words of the element's own name: the attribute or operation name, the relationship's two
    ends and label, the class name, the enumeration name with its literals; a member's class name is
    context, not its name."""
    c = e["content"]
    if e["kind"] == "operation":
        text = c["signature"].split("(")[0]
    elif e["kind"] == "relationship":
        text = c["source"] + " " + c["target"] + " " + (c.get("label") or "")
    elif e["kind"] == "enumeration":
        text = c["name"] + " " + " ".join(c["literals"])   # the literals are what an enumeration holds
    else:
        text = c["name"]
    return content_words(text)


def word_hit(a: str, b: str) -> bool:
    """A claim word and an element word are the same word: equal, one inside the other from four letters
    up (unregulated / regulated, late / later), or a common stem of six letters (approval / approved)."""
    if a == b:
        return True
    if min(len(a), len(b)) >= 4 and (a in b or b in a):
        return True
    return len(a) >= 6 and len(b) >= 6 and a[:6] == b[:6]


RANK_STOPWORDS = {"must", "may", "shall", "should", "will", "can", "could", "would", "normally", "also", "any", "all",
                  "each", "every", "other", "than", "then", "there", "these", "those", "has", "have", "been", "being",
                  "into", "onto", "via", "per", "e.g", "i.e", "etc"}   # carry no content for ranking; TEXT_STOPWORDS holds the rest


def claim_terms(text: str) -> list[frozenset[str]]:
    """The claim's content as terms: one per word, an abbreviation's expansion kept together as one term
    ('ATC' -> {air, traffic, control}) so it counts once and hits only where all its words appear."""
    out = []
    for raw in _split(text):
        ws = frozenset(w for w in tokens(raw) if w not in TEXT_STOPWORDS and w not in RANK_STOPWORDS and not w.isdigit())
        if ws and ws not in out:
            out.append(ws)
    return out


def owner_words(claim: dict) -> set[str]:
    return {w for w in content_words(claim.get("owner") or "") if w not in ("milestone", "process")}


OWNER_AFFIXES = {"milestone", "event", "process"}   # a class may add these to the owner's name and still be the owner


def owner_match(ow: set[str], class_name: str) -> bool:
    """The class is the claim's owner: the words shared exceed half of the words either side uses, the
    manual's labels and a milestone number not counted ('Milestone 8: Ground Handling Started' is
    GroundHandlingStartedMilestone; 'Flight' is not FlightPlan); two prefixed time quantities only when
    identical (AOBT is not AIBT), a prefixed one and an unprefixed one by the same rule (TSAT is
    StartUpApprovalTime where a model keeps the prefix as an attribute)."""
    if not ow:
        return False
    cw = {w for w in content_words(class_name) if w not in OWNER_AFFIXES and not MILESTONE_NUMBER.fullmatch(w)}
    if (ow & TIME_PREFIXES) and (cw & TIME_PREFIXES):
        return ow == cw   # two prefixed time quantities are the same only word for word: AOBT is not EOBT, nor AIBT
    return len(ow & cw) / len(ow | cw) > 0.5 if cw else False


def owner_classes(claim: dict, model: dict) -> list[str]:
    """The classes and enumerations of the model that are the claim's owner, shown opened on the recall
    page so the grader sees at once what the owner holds."""
    ow = owner_words(claim)
    return [c["name"] for c in model.get("classes", []) + model.get("enumerations", []) if owner_match(ow, c["name"])][:3]


def names_of(e: dict) -> list[list[str]]:
    """Token sequences an element can be called by: its own name, and each literal of an enumeration."""
    c = e["content"]
    if e["kind"] == "operation":
        return [tokens(c["signature"].split("(")[0])]
    if e["kind"] == "relationship":
        return []
    if e["kind"] == "enumeration":
        return [tokens(c["name"])] + [tokens(lit) for lit in c["literals"]]
    return [tokens(c["name"])]


def homes(e: dict) -> set[str]:
    """The classes an element belongs to: its own class for a member or a classifier, both ends for a relationship."""
    if e["kind"] == "relationship":
        return {e["content"]["source"], e["content"]["target"]}
    return {e["class"]}


POOL_PER_CLASS = 2        # at most this many pool elements from one class, so one class cannot fill the shortlist


POOL_RELATIONSHIPS = 2    # at most this many relationships in the shortlist, counted separately from the classes they join


def display_label(e: dict) -> str:
    """The element as the page prints it, which is what decides whether two entries look alike to a grader.
    Models repeat one operation across their milestone classes, so five elements can carry one signature."""
    c = e["content"]
    if e["kind"] == "operation":
        return c["signature"]   # the signature already carries the parameters and the return type
    if e["kind"] == "attribute":
        return f"{c['name']}: {c['type']}"
    if e["kind"] == "relationship":
        return e["path"]
    return c["name"]


def rank_candidates(claim: dict, model: dict, k: int = POOL_LEXICAL) -> list[str]:
    """The k elements of the model most likely to hold the claim (src/evaluate/sample.py).

    The claim's text is cut into terms, one per word, an abbreviation's expansion held together as one
    term ('ATC' is {air, traffic, control} and hits only where all three appear); stopwords, modal verbs
    and the owner's own words drop out. Two words are the same word when equal, when one contains the
    other (unregulated / regulated), or when they share a six-letter stem (approval / approved).

    An element scores the weight of each term it accounts for, 1 when the term is in its own name (an
    enumeration's literals included) and 0.5 when only in its class name, type, description, parameters
    or literals, each weighted by the term's rarity among the model's elements, log(N/df); a term no
    element of the model uses at all is dropped, since it is evidence about neither. That sum is then
    multiplied by the share of the remaining terms the element accounts for, so an element that explains
    the whole claim in its description beats
    one whose name happens to carry the claim's rarest word and nothing else. Without that factor a bare
    class M9FinalConfirmationTOBT outranked the operation whose description is the claim (22 September).
    An element on the claim's owner class gains half the weight of the claim's rarest term. An element
    named exactly as the claim reads (the class ACGT for the claim 'ACGT', the literal IN-BLOCK), or
    named as the claim's owner while sitting elsewhere (Flight.ardt for a claim about ARDT), gains that
    weight whole. The owner's own class takes the first bonus only, never both.

    An element accounting for none of the claim's terms is left off the list unless it is named as the
    claim or its owner, since the owner's own class is shown in its own panel on the page.

    Ties go to the element of the claim's kind, then to the shorter element. No class contributes more
    than POOL_PER_CLASS elements and no shortlist more than POOL_RELATIONSHIPS relationships, so a class
    and its generalization cannot crowd out the member that carries the claim, and no two entries print
    the same label, since a model that gives one operation to each of its sixteen milestone classes would
    otherwise fill the list with one signature repeated.
    """
    els = elements(model)
    words = [(e, own_words(e), element_words(e)) for e in els]
    n = len(words)

    def hit(term: frozenset[str], ws: set[str]) -> bool:
        return all(any(word_hit(w, x) for x in ws) for w in term)

    ow = owner_words(claim)
    idf = {}
    for t in claim_terms(claim["text"]):
        if t <= ow:
            continue   # the owner says where the claim lives; the rest of the text says what it holds
        df = sum(1 for _, _, ew in words if hit(t, ew))
        if df:   # a term no element uses is not evidence either way, and must not count against coverage
            idf[t] = math.log(n / df)
    rarest = max(idf.values(), default=0.0)
    exact = tokens(claim["text"])
    scored = []
    for e, nw, ew in words:
        parts = [(wt, 1.0 if hit(t, nw) else 0.5 if hit(t, ew) else 0.0) for t, wt in idf.items()]
        covered = sum(1 for _, f in parts if f)
        base = sum(wt * f for wt, f in parts) * (covered / len(parts) if parts else 0)
        s = base
        on_owner = any(owner_match(ow, h) for h in homes(e) if h)
        if on_owner:
            s += rarest / 2
        # the second bonus is for an element NAMED as the claim's owner somewhere else in the model
        # (Flight.ardt for a claim about ARDT); the owner's own class already has the first bonus, and
        # giving it both put the owner class and its generalization above the member holding the claim
        named = exact in names_of(e) or (not on_owner and owner_match(ow, e["path"].split(".")[-1].rstrip("()")))
        if named:
            s += rarest
        # an element that accounts for none of the claim's terms is on the list only for living on the
        # owner's class, which the page now shows in its own panel; it would displace a real candidate
        if base > 0 or named:
            scored.append((-s, e["kind"] != claim["kind"], len(ew), e["path"], e))
    out, used, rels, labels = [], {}, 0, set()
    for _, _, _, path, e in sorted(scored, key=lambda x: x[:4]):
        if path in out:
            continue
        # one entry per printed label. Where the model puts a thing is not graded, so a second element
        # printing the same signature is a spent slot; seven items had one operation five times over
        # (23 September). The ranking has already put the best-scoring copy first.
        lab = display_label(e)
        if lab in labels:
            continue
        labels.add(lab)
        if e["kind"] == "relationship":
            if rels >= POOL_RELATIONSHIPS:
                continue
            rels += 1
        elif used.get(e["class"], 0) >= POOL_PER_CLASS:
            continue
        else:
            used[e["class"]] = used.get(e["class"], 0) + 1
        out.append(path)
        if len(out) == k:
            break
    return out


def name_sequence(e: dict) -> list[str]:
    """The element's name as an ordered token list (abbreviations expanded), without the class name."""
    c = e["content"]
    if e["kind"] == "operation":
        n = c["signature"].split("(")[0]
    elif e["kind"] == "relationship":
        n = c["source"] + " " + c["target"]
    else:
        n = c["name"]
    return [w for w in tokens(n) if w not in TEXT_STOPWORDS]


MILESTONE_HINT = re.compile(r"\bmilestones?\s*((?:\d{1,2}(?:\s*(?:,|and|&)\s*)?)+)|\bM(\d{1,2})\b", re.I)


def hinted_milestones(e: dict) -> set[int]:
    """Milestone numbers the element's own description or definition names: '(milestones 2, 3)' or '(M3)'."""
    text = e["content"].get("description") or e["content"].get("definition") or ""
    out: set[int] = set()
    for m in MILESTONE_HINT.finditer(text):
        out |= {int(x) for x in re.findall(r"\d{1,2}", m.group(1))} if m.group(1) else {int(m.group(2))}
    return {n for n in out if 1 <= n <= 16}


def longest_run(name: list[str], text: list[str]) -> int:
    """Length of the longest contiguous run of the name's tokens found in the text's token sequence."""
    best = 0
    for i in range(len(name)):
        for j in range(len(text)):
            k = 0
            while i + k < len(name) and j + k < len(text) and name[i + k] == text[j + k]:
                k += 1
            best = max(best, k)
    return best


def shown_milestone(e: dict, drawn: int, ms_tokens: dict[int, list[str]]) -> int:
    """The drawn milestone if its text names the element as fully as any cited milestone does (token count);
    otherwise the cited milestone the element's description names, then the longest contiguous run of the
    name's tokens, then the token count, then content-word overlap."""
    ms_words = {m: set(t) for m, t in ms_tokens.items()}
    seq, ew = name_sequence(e), element_words(e)
    nt = set(seq)
    count = {m: len(nt & ms_words[m]) for m in e["cites"]}
    if count[drawn] == max(count.values()):
        return drawn
    hints = hinted_milestones(e)
    return max(e["cites"], key=lambda m: (m in hints, longest_run(seq, ms_tokens[m]), count[m], jaccard(ew, ms_words[m]), -m))


def milestone_sentences(n: int) -> list[dict]:
    return [{"id": s["id"], "field": FIELD_LABELS[s["field"]], "text": s["text"]} for s in SENTENCES if s["milestone"] == n]


def highlight(sentences: list[dict], words: set[str], k: int = HIGHLIGHT) -> list[dict]:
    scored = [(jaccard(words, content_words(s["text"])), i) for i, s in enumerate(sentences)]
    top = {i for sc, i in sorted(scored, key=lambda x: (-x[0], x[1]))[:k] if sc > 0}
    return [{**s, "hl": i in top} for i, s in enumerate(sentences)]


def display_model(model: dict) -> list[dict]:
    """The whole model as the filterable list the recall page shows."""
    out = []
    for c in model.get("classes", []):
        members = [{"path": f"{c['name']}.{a['name']}", "kind": "attribute", "label": f"{a['name']}: {a['type']}", "desc": a["description"]}
                   for a in c.get("attributes", [])]
        members += [{"path": f"{c['name']}.{o['name']}()", "kind": "operation",
                     "label": f"{o['name']}({', '.join(p['name'] + ': ' + p['type'] for p in o.get('parameters', []))}): {o['returns']}",
                     "desc": o["description"]} for o in c.get("operations", [])]
        out.append({"path": c["name"], "kind": "class", "package": c["package"], "stereotype": c["stereotype"],
                    "definition": c["definition"], "members": members})
    for e in model.get("enumerations", []):
        out.append({"path": e["name"], "kind": "enumeration", "package": e["package"], "stereotype": "enumeration",
                    "definition": ", ".join(e["literals"]), "members": []})
    rels = [{"path": rel_path(r), "kind": "relationship",
             "label": f"{r['source']} {'--|>' if r['type'] == 'generalization' else '--'} {r['target']} [{r['type']}]" + (f" {r['label']}" if r.get("label") else "")}
            for r in model.get("relationships", [])]
    return out + [{"path": "__relationships__", "kind": "relationships", "members": rels}]


def element_card(e: dict, model: dict) -> dict:
    cls = next((c for c in model["classes"] if c["name"] == e["class"]), None) if e["kind"] in ("attribute", "operation") else None
    return {"path": e["path"], "kind": e["kind"], "content": e["content"],
            "class": {"name": cls["name"], "stereotype": cls["stereotype"], "package": cls["package"], "definition": cls["definition"]} if cls else None}


if __name__ == "__main__":
    main()
