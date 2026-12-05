# Blind precision and recall grading of A-CDM class models

You give the script your class models as JSON files. It writes two blind grading pages, one with 200 precision items and one with 200 recall items. A person grades them in a browser and exports the grades, and the script turns those exports into precision and recall.

| file | what it is |
|---|---|
| `eval.py` | the script (Python 3.10 or later, nothing to install) |
| `data.json` | the A-CDM milestone document as numbered sentences, and the claim inventory |
| `grade_page.html` | the grading page template |
| `convert_text.py` | turns a text model in the "SECTION 1 / SECTION 2" format into the JSON below, keeping everything (optional) |
| `README.md` | this file |

**The claim inventory is the paper's.** Recall is graded on its 326 claims, which were drawn from every sentence of the 16 milestone tables and decided by two reviewers. It is not rebuilt for your models.

## 1. Put your models in folders by configuration

```
models/
  multi/run1.json  run2.json  ...
  single/run1.json run2.json  ...
```

The folder name is the configuration, and results are reported per configuration. One model in one folder works too.

Each file follows the paper's model schema. Only names are required; any field that is missing is treated as empty.

```json
{
  "classes": [
    {"name": "Flight", "package": "Flights", "stereotype": "entity", "definition": "...", "source_milestones": [1, 2],
     "attributes": [{"name": "regulated", "type": "Boolean", "description": "..."}],
     "operations": [{"name": "updateTobt", "parameters": [{"name": "tobt", "type": "DateTime"}], "returns": "void", "description": "..."}]}
  ],
  "enumerations": [{"name": "OperationalStatus", "package": "Flights", "literals": ["INITIATED", "AIRBORNE"], "source_milestones": [1]}],
  "relationships": [{"type": "association", "source": "Flight", "target": "ATCFlightPlan", "label": "has", "source_milestones": [1]}]
}
```

The relationship `type` is `association`, `aggregation`, `composition`, `dependency` or `generalization`; for a generalization, `source` is the subclass. `source_milestones` lists the milestones (1–16) an element comes from. If an element cites none, its precision item is shown under the milestone whose text names it most.

**Constraints.** A class may carry a `constraints` list. Each constraint is an object with any fields, for example:

```json
{"id": "K-004", "type": "derivation", "rule": "TTOT uses EIBT + MTTT + EXOT when that is later than EOBT + EXOT.", "condition": "...", "evidence": "SRC-M2"}
```

- Every field of every constraint is printed under its class on the grading pages, one constraint per line.
- Constraints are graded as text, like a class definition or a description: a claim held only in a constraint scores 0.5.
- Constraints are not elements of their own, so they are not drawn for the precision sample.

**Converting a text model without losing anything.** If your pipeline writes the "SECTION 1 — FINAL UML MODEL / SECTION 2 — CONSTRAINTS" text format, do not ask a language model to rewrite it as JSON: that is where information gets dropped. Instead run

```
python convert_text.py run1.txt models/single/run1.json
```

once per model. The script's docstring lists every line it reads and where each line goes.

- **Section 1** gives packages, classes, attributes (with any default value), enumerations and relationships.
- **Section 2** gives each constraint with all its fields, including `CONDITION` lines, on every class named in `APPLIES TO`.
- **Not read:** Sections 3–5 (traceability, rejected candidates, validation) and the interim agent outputs. They describe how the model was made, not the model.
- **Unreadable lines:** if any line of Section 1 or 2 cannot be read, the script stops and names the line rather than skipping it. It prints counts of everything it kept, so you can check them against your output.

## 2. Make the grading pages

```
python eval.py pages --grader anna models
```

Run the commands from the folder that holds `eval.py`. On Windows, `py` works in place of `python`.

You can give the models as a folder, which takes every `.json` file below it, or as files or patterns such as `models/*/*.json`.

This writes `grading/grade_precision_anna.html` and `grading/grade_recall_anna.html`, and the answer keys in `sample/`. The items are drawn uniformly at random with seed 0, so the same models always give the same items. Add `--n` to change the 200 items per task.

For a second grader, run the same command with their name, for example `--grader ben`. They get the same items.

If you run `pages` on different models later, the script refuses to replace `sample/`, because the grading already done is keyed to it. Score that grading first, or move `sample/` away; `--overwrite` replaces it.

Send the grader the two HTML files and nothing else.

- **Do not send `sample/`.** Its `*_key.json` files say which model made each item, and the script needs them later to score.
- Every model appears on the pages only as an anonymous id (m00, m01, ...).

## 3. The grader grades

- Open each page in any browser, precision first. No install or internet is needed.
- The rules are under "how to grade" at the top of each page. Each item gets 1, 0.5 or 0.
- **Precision:** is this element of the model supported by the document? The whole document is on the page, and Ctrl+F searches it.
- **Recall:** does the model hold this claim from the document? The model's likely matches are listed first, and the whole model follows.
- Work saves automatically in that browser, so stopping and coming back is fine.
- To move to another browser or computer, Export there and Import on the new one.
- At the end, click **Export JSON** on each page and send back `grades_precision_anna.json` and `grades_recall_anna.json`.

## 4. Compute precision and recall

```
python eval.py score grades_precision_anna.json grades_recall_anna.json
```

This reads the `sample/` that step 2 wrote. If an export was graded on a different sample, the script says so and stops, so it never scores against the wrong key. For each configuration and each kind of element (class, attribute, operation, enumeration, relationship), the output gives:

- **Precision or recall:** the mean grade over the graded items, between 0 and 1.
- **95% CI:** resample the items with replacement 2,000 times (seed 0) and take the 2.5th and 97.5th percentiles of the resampled means.

With two or more configurations it also compares every pair:

- **Difference:** first minus second, with its 95% CI, each configuration resampled independently.
- **Significant:** the interval excludes 0. No t-test is used, because the grades take only three values.
- **MDE:** the smallest true difference the sample would detect 80% of the time, (1.96 + 0.84) · √(s_a²/n_a + s_b²/n_b). About 55 items per configuration detect a difference of about 0.12.

A partly graded export can be scored too. The items are in random order, so the graded ones are still a random sample.

## Faithful to the paper

Run on the paper's 18 models, `pages` draws the paper's exact 200 + 200 items, and `score` on a paper grader's exports prints that grader's published precision and recall. The draw depends on the order in which the models are given, so name the four configurations in the paper's order, multi, single, single_high, noscaffold, as below. A single pattern such as `../src/runs/*/run_*/model.json` sorts them alphabetically and draws a different sample.

```
python eval.py pages --grader check "../src/runs/multi/run_*/model.json" "../src/runs/single/run_*/model.json" "../src/runs/single_high/run_*/model.json" "../src/runs/noscaffold/run_*/model.json"
python eval.py score ../src/evaluate/graders/grades_precision_grader_A.json ../src/evaluate/graders/grades_recall_grader_A.json
```

The paper's grade files predate the sample check, so `score` cannot tell when they are scored against a different sample; check that the per-configuration counts are 60, 51, 57 and 32 for precision and 59, 53, 53 and 35 for recall. The mean grades then equal Table I, and the intervals agree with the paper's to within about 0.01, because the two scripts take their bootstrap draws from the seeded generator in a different order. The sampling and matching code in `eval.py`, below the line "copied from the paper", is the paper's own. Do not edit it, `data.json` or `grade_page.html`, or the results stop being comparable with the paper's.
