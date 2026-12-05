"""Turn a text model in the 'SECTION 1 / SECTION 2' format into the JSON that eval.py reads, keeping everything
in the final model and its constraints. No model call: the same input always gives the same JSON.

  python convert_text.py run1.txt models/single/run1.json
  python convert_text.py final_MAS_id5.xlsx models/multi/id5.json      # the consolidator cell (needs openpyxl)

What is read, and where it goes:

  SECTION 1, the final model (every line must be one of these, or the script stops and names the line)
    FUNCTIONAL BOUNDARY: X                 -> package X
    ROOT CLASS X <<s>>                     -> class X, stereotype s
    CLASS X EXTENDS Y                      -> class X (stereotype of its root) + generalization X -> Y
    ATTRIBUTES / - name: Type [:= value]   -> attribute name of type Type; a default value goes in its description
    ENUMERATION X / - LITERAL              -> enumeration X with its literals
    RELATIONSHIPS / - A --> B : label      -> association A -> B with its label
                  / - A --|> B             -> generalization A -> B
  SECTION 2, the constraints (every line must be one of these)
    CONSTRAINT id / TYPE: / APPLIES TO: / RULE: / CONDITION: / EVIDENCE: (any other 'NAME: value' line is kept too)
                                           -> one entry in the 'constraints' list of every class it applies to,
                                              with every field; one that applies to no class of the model goes in
                                              the model's 'unplaced_constraints' and is reported
  Not read: SECTION 3 (traceability), SECTION 4 (rejected or transformed candidates), SECTION 5 (validation
  summary) and the interim agent outputs. They describe how the model was made, or what was left out of it; the
  final model is what is graded, as for every other pipeline.

Names are written as the model writes them, in CamelCase ('Aircraft Turn-Round' -> AircraftTurnRound) and literals in
UPPER_SNAKE, so that every model prints alike on the grading pages and no pipeline can be recognised by its format.
"""
import json
import re
import sys
from pathlib import Path


def camel(name: str) -> str:
    """'Aircraft Turn-Round' -> AircraftTurnRound; a one-letter hyphen suffix keeps its case (T-DPI-s -> TDPIs)."""
    out = []
    for word in re.split(r"[^A-Za-z0-9-]+", name.strip()):
        for i, p in enumerate(x for x in word.split("-") if x):
            out.append(p if (i and len(p) == 1) else p[0].upper() + p[1:])
    return "".join(out)


def literal(s: str) -> str:
    return "_".join(p for p in re.split(r"[^A-Za-z0-9]+", s.strip().upper()) if p)


def unmangle(line: str) -> str:
    """Text saved through a database export can hold UTF-8 that was once read as code page 437 ('┬▒1 minute' for
    '±1 minute'); undo that where it applies."""
    if line.isascii():
        return line
    try:
        return line.encode("cp437").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return line


def clean(line: str) -> str:
    """The line without Markdown heading marks and bold."""
    return re.sub(r"^#+\s*|\*\*", "", unmangle(line)).strip()


REL = re.compile(r"^-\s+(.+?)\s+(-->|--\|>)\s+(.+?)(?:\s+:\s+(.*))?$")
ATTR = re.compile(r"^-\s+(\w+)\s*(?::\s*(.+?))?$")
FIELD = re.compile(r"^([A-Z][A-Z ]*[A-Z]):\s*(.*)$")


def sections(text: str) -> dict[int, list[str]]:
    sec, cur = {}, None
    for line in (clean(x) for x in text.replace("\r", "").splitlines()):
        if not line:
            continue
        m = re.match(r"^SECTION (\d)", line)
        if m:
            cur = int(m.group(1))
            sec[cur] = []
        elif line.startswith("INTERIM"):
            cur = None
        elif cur:
            sec[cur].append(line)
    if 1 not in sec:
        sys.exit("no 'SECTION 1' (the final model) in the input")
    return sec


def convert(text: str) -> tuple[dict, dict]:
    sec = sections(text)
    model = {"packages": [], "classes": [], "enumerations": [], "relationships": []}
    classes, roots, rels = {}, {}, []
    pkg, block, owner = None, None, None
    for line in sec[1]:
        if m := re.match(r"^FUNCTIONAL BOUNDARY:\s*(.+)$", line):
            pkg, block, owner = m.group(1).strip(), None, None
            model["packages"].append({"name": pkg, "description": ""})
        elif m := re.match(r"^ROOT CLASS\s+(.+?)\s*<<(\w+)>>$", line):
            n = camel(m.group(1))
            owner = classes[n] = {"name": n, "package": pkg, "stereotype": m.group(2), "definition": "",
                                  "source_milestones": [], "attributes": [], "operations": [], "constraints": []}
            roots[n], block = m.group(2), "class"
        elif m := re.match(r"^CLASS\s+(.+?)\s+EXTENDS\s+(.+)$", line):
            n, parent = camel(m.group(1)), camel(m.group(2))
            owner = classes[n] = {"name": n, "package": pkg, "stereotype": roots.get(parent, ""), "definition": "",
                                  "source_milestones": [], "attributes": [], "operations": [], "constraints": []}
            rels.append(("generalization", n, parent, ""))
            block = "class"
        elif m := re.match(r"^ENUMERATION\s+(.+)$", line):
            owner = {"name": camel(m.group(1)), "package": pkg, "literals": [], "source_milestones": []}
            model["enumerations"].append(owner)
            block = "enum"
        elif line == "ATTRIBUTES":
            block = "attrs"
        elif line == "RELATIONSHIPS":
            block = "rels"
        elif block == "rels" and (m := REL.match(line)):
            rels.append(("generalization" if m.group(2) == "--|>" else "association", camel(m.group(1)), camel(m.group(3)),
                         (m.group(4) or "").strip()))
        elif block == "attrs" and (m := ATTR.match(line)):
            typ, _, default = (m.group(2) or "").partition(":=")
            owner["attributes"].append({"name": m.group(1), "type": typ.strip() or "untyped",
                                        "description": f"default: {default.strip()}" if default.strip() else ""})
        elif block == "enum" and line.startswith("- "):
            owner["literals"].append(literal(line[2:]))
        else:
            sys.exit(f"SECTION 1: cannot read this line, so nothing has been written: {line!r}")
    model["classes"] = list(classes.values())
    seen = set()
    for typ, s, t, lab in rels:
        if (typ, s, t, lab) in seen or (typ == "generalization" and (typ, s, t, "") in seen):
            continue   # the same relationship written twice
        seen.add((typ, s, t, lab))
        model["relationships"].append({"type": typ, "source": s, "target": t, "label": lab, "source_multiplicity": "",
                                       "target_multiplicity": "", "source_milestones": []})
    # SECTION 2: each constraint with every field it has, on every class it applies to
    cons, c = [], None
    for line in sec.get(2, []):
        if m := re.match(r"^CONSTRAINT\s+(\S+)$", line):
            c = {"id": m.group(1)}
            cons.append(c)
        elif c is not None and (m := FIELD.match(line)):
            k = m.group(1).lower().replace(" ", "_")
            c[k] = (c[k] + " " + m.group(2).strip()) if k in c else m.group(2).strip()
        else:
            sys.exit(f"SECTION 2: cannot read this line, so nothing has been written: {line!r}")
    unplaced = []
    for c in cons:
        targets = [camel(x) for x in re.split(r",\s*", c.get("applies_to", "")) if x.strip()]
        placed = [t for t in targets if t in classes]
        for t in placed:
            classes[t]["constraints"].append({k: v for k, v in c.items() if k != "applies_to"})
        if not placed:
            unplaced.append(c)
    model["unplaced_constraints"] = unplaced
    ends = {x for r in model["relationships"] for x in (r["source"], r["target"])}
    stats = {"classes": len(classes), "attributes": sum(len(x["attributes"]) for x in classes.values()),
             "enumerations": len(model["enumerations"]), "relationships": len(model["relationships"]),
             "constraints": len(cons), "constraint_fields": sum(len(c) - 1 for c in cons), "unplaced_constraints": len(unplaced),
             "relationship_ends_not_in_model": sorted(ends - set(classes) - {e["name"] for e in model["enumerations"]})}
    return model, stats


def read(path: Path) -> str:
    if path.suffix.lower() == ".xlsx":
        import openpyxl   # pip install openpyxl
        ws = openpyxl.load_workbook(path, read_only=True).active
        cells = [r[4] for r in ws.iter_rows(values_only=True) if r[3] == "class_diagram_text_output_consolidator"]
        if not cells:
            sys.exit(f"{path}: no class_diagram_text_output_consolidator row")
        return str(cells[0])
    return path.read_text(encoding="utf-8-sig")


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    model, stats = convert(read(src))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(model, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{src.name} -> {out}: " + ", ".join(f"{k} {v}" for k, v in stats.items()))
    if stats["unplaced_constraints"]:
        print("  constraints that apply to no class of the model are kept under 'unplaced_constraints' and are not on "
              "the grading pages: " + ", ".join(c["id"] for c in model["unplaced_constraints"]))


if __name__ == "__main__":
    main()
