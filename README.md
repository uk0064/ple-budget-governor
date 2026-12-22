# ple-harness

An engineering-assurance harness for the [Physical-Engineering's Last Exam](https://www.kaggle.com/competitions/physical-engineerings-last-exam) competition, targeting `google-cloud/gemini-4-neon`.

What the harness does and what we measured are in the writeup, [`docs/writeup/writeup.md`](docs/writeup/writeup.md).

## Status

The official `custom-openai` sample (`serve.py`, `taskbridge.py`) wrapped in a crash guard, so every trial ends in `done` with the deliverables listed in its final message. The guard:

- reads the graded paths from the instruction at the start (`ple/manifest.py`);
- writes the model's files at those paths atomically, and only if the new version ranks at least as high as the one on disk (`ple/issue.py`): a version that parses beats one that does not, and between two that parse, the one that passes more of the hard requirements bound to that file wins, counting only the requirements both versions report the same number of values for (a part written so far, or a renamed column, is not compared);
- reads each deliverable back and checks it parses, in memory-capped worker processes (`ple/roundtrip.py`, `ple/workers.py`);
- gives the model one audit of what is missing or broken before it stops (`ple/audit.py`), including scratch files left in a deliverable folder (bytecode and notebook caches, temporary, backup and lock files), which a grader would also receive;
- on a task with MCP servers, reads the commands in the instruction that ask for an action in an app (send, post, reply, upload, share, create, add, update, comment, move, rename, delete, or open a work package, ticket or issue) and name the app or a named place in it (`#site-ops`, the Reports folder, email, OpenProject), leaving out prose, negated and conditional steps, and tracks them like deliverables: an action is done when an app tool that does it answers without an error (by its own verb first, then by a word that does it and the kind of place; a tool whose name has a reading word and no writing verb does none), and the ones still open are named before the model finishes (`ple/actions.py`).

Around the model calls:

- a spend cap per task (`ple/budget.py`): near the cap the agent stops calling tools and writes its summary (at 95% of the cap with the task states and the cache-friendly calls on, at 90% otherwise);
- patient retries (`ple/retry.py`): a capacity error (HTTP 429 or 503) is waited out for up to 30 minutes per call instead of the sample's 4;
- capability profiles (`ple/profiles.py`, measured into `ple/profiles.json` by `devtools/probe_models.py`): a setting the model is known to reject is never sent, and a model whose endpoint reasons harder when no level is named (Gemini 4 Neon and Hydrogen, at `xhigh`) is sent none, unless `REASONING_EFFORT` names one.

Through the task:

- the task states (`ple/governor.py`, `ple/orchestrator.py`): the trial moves through reading, basis, first version, improvement, check and issue as its budget is used. The model gets the schedule in its first message and a brief when each stage begins. A first version of every deliverable is due by a quarter of the budget and an answer given before the files exist is sent back. From then on the harness watches the graded paths: when no deliverable has changed for 15% of the budget it sends a standstill note asking the model to put its results so far into the files, at most three times, and the check and issue briefs say so too. What the checks find is sent to the model, and once more before the trial ends if it is still there. When the trial ends with a deliverable never written, the request for the final summary names it, so the summary says it is missing instead of describing it;
- playbooks (`ple/playbooks.py`): the task's fingerprint (its deliverables' formats, zip members included, whether one is code or a model file a grader runs, whether one is a memo, whether the instruction asks to minimise, maximise or optimise something or to answer review items such as comments, mark-ups and dispositions, its input files and disciplines) picks how to work it: design and optimization (a checker first, a feasible design, then one chain of improvements with a stop rule), calculation, or document review and memo. Limit words ("at least", "the maximum allowed") and the smallest size that passes are not objectives, and an RFI log among the inputs is not a review item. An instruction that names an all-or-nothing gate (clash-free, every load served, pass/fail) adds a line to check the gates on every version first. A task with an executable output and a memo runs design and then the memo's lines (the review lines when it answers review items). Each playbook adds a sentence to the schedule and to the first-version and check briefs;
- procedure cards (`ple/skills.py`, `skills/*.md`): the first message carries at most two short methods (cable sizing, plan review, settlement memo and others) whose words the instruction uses and whose file types the task ships; a tie goes to the card with more of its words, and a second card needs half the first one's score;
- effort by state (`ple/orchestrator.py`): each call of the agent loop asks for the reasoning effort its stage needs (medium for reading, high for the basis, the numbers and the check, low for the issue), never above the model's configured level and only where its profile marks that level as accepted; the closing summary keeps the configured level;
- the plateau rule: a design refinement whose objective, logged with `ple_checks.objective()`, gains less than 1% in each of three passes in a row (a pass is the model step between two reads of the log, and counts its best value) gets one note to stop refining it, put the best result in the deliverables and check it; while a hard requirement still fails its check, the note names it and asks for it to be met first. A task with no objective gets one note to stop refining once every deliverable has a first version and every hard requirement passes, except a memo, which a reader grades past its checks;
- rollback (`ple/orchestrator.py`): a model call that fails for a reason other than the spend cap or a cancel sends the trial back to the conversation as it stood at the last stage brief, with the files and the app's servers and tools left as they are, at most twice a trial and only with more than three minutes left; the model is told the error, the deliverables on disk and the app actions already done, which it must not do again. The sample ends the trial instead;
- side calls and the sub-agent (`ple/sidecall.py`, `ple/subagent.py`): a question about the project goes, through the `delegate` tool, to a helper with its own conversation on the loop's model that can only read (the file and project-index tools, at most eight calls); its answer comes back as one tool result. Side calls stop at 90% of the spend cap;
- a clean reading (`ple/reextract.py`): at the check stage, each confirmed hard requirement's cited text is read again in a side call that sees only that text, and a limit it reads differently is named in the check brief;
- the reviewer grade (`ple/grade.py`): from the check stage, two versions of a memo that tie on everything else are ranked by a 0-10 grade a side call gives each against a rubric written once a trial from the instruction, at most six grades a trial;
- parallel reads (`ple/parallel.py`): the reading calls of one reply (files, the project index, an app tool its server marks read-only) run together, at most eight at a time; every other call runs alone in its place;
- checkers (`ple/checkers.py`): a script the model registers with the `checker` tool runs in the task container on each new version of its deliverable and on the issued file; the issue desk keeps the version that passes more of its checks, and a failing check is named before the model finishes;
- test runs (`ple/exectest.py`): when the instruction states how a deliverable is run (`python3 solve.py`), the harness runs that command in a copy of the deliverable's folder before the model finishes, and reports a run that fails;
- stubs (`ple/guard.py`): at intake each graded file path that does not exist gets a valid empty file of its format (CSV, JSON, Markdown, text, Python), so a trial cut short still leaves a file; it counts as missing until the model replaces it;
- stage scoping (`ple/orchestrator.py`): leaving the basis with a hard requirement that has no limit, or a numbered ask no requirement restates, sends the task back to basis once for 5% of the budget; in the issue stage the reading tools answer that the stage is for issuing; with an app catalog, each brief names the app tools whose words fit the instruction and the stage;
- richer readback (`ple/domain.py`, `workstation/readback.py`): a requirement bound to a PDF reads the number after its label on the lines of the PDF's text, and one bound to `model.ifc#IfcType.Pset.Property` reads that property on every entity of the type. PDF drawings give `kb_count` their drawn lengths by stroke colour and width, scaled by the scale the page states;
- the manifest log and offline packages (`ple/guard.py`, `ple/packages.py`): the trial's log ends with each deliverable's status and validation and each app action's state; a container whose Python lacks a pure-Python library the harness has (openpyxl) gets it in `/tmp/ple-site`: as wheels written into the container and installed offline when it has pip, else unpacked from one archive. The model's own scripts can import it; a deliverable a grader runs must not;
- documented effort levels: a model whose effort levels were never measured is sent the levels its provider documents (Gemini 4 Neon's low, medium and high);
- the intake probe (`ple/probe.py`): the first message says which OS, Python, libraries and command-line tools the task container has and which files the task shipped; a container without Python is asked with shell tools;
- the records digest (`ple/domain.py`): when old turns are replaced by the model's notes, the notes message ends with the engineering records the harness keeps (hard requirements with their limits, sources and outcomes, the latest value of each calculation, decisions, the other requirements, then the instruction's asks), at most 3,000 characters with the number left out, so the model does not depend on its notes for them;
- the independent check (`ple/independent.py`, `ple/registers.py`, `ple/safekeep.py`, `ple/orchestrator.py`; off in the entry until a run measures it): when the model has finished or has used its share of the budget, the same loop starts again from a new conversation that holds the task, the deliverables as they stand and the first one's summary, and none of the reasoning behind them. It checks each conclusion against the project's files and corrects the files itself; when the first conversation was stopped early, it also finishes what is missing. The first conversation may use 75% of the cap and of the time, the check at most 25%, and never past the point where any trial stops for its closing summary. Each is told its own share; the log's `version` lines count the whole trial's. When a deliverable is a register of requirements (a table whose header names a requirement and its source), the message also lists the documents its rows cite and asks for what they leave out.
  - Its answer is the final message when it stands for the whole work. One under half the first summary's length, and under 3,000 characters, is sent back once; after that it is added to the first summary instead. A check that fails or is cut off leaves the last whole summary, with the names of the files corrected since.
  - The deliverables are copied before it starts; when they cannot all be copied whole (they may take 200 MB), there is no check. One that it leaves missing, empty or unreadable is put back, and so is one left under half its size when the check was cut short. A check that ends on empty turns counts as cut short. A package is unreadable when a member that opened before no longer does, and a table or a memo in another text encoding is not. A file that could not be put back is tried again at the end, and the final message names it if that fails too. A check that answers with a file cut to under half, in a folder too, is asked once whether it meant to, and told where the copy is.
  - A trial under 28 minutes keeps all its time for the first conversation, and has a check only when that one ends early.
  - `independent` lines in the log say where it started and what was or could not be put back, or why there was no check;
- cache-friendly calls (`ple/closing.py`): at the spend cap the closing summary, and at the compaction point the notes, are asked for with the tools left on, so the provider's prompt cache keeps matching. A reply that holds a tool call is not taken as the answer. Old tool results are trimmed in place only when the context is full or the notes brought nothing, and notes that brought nothing are not asked for again until the prompt has grown by a quarter;
- the trace (`ple/trace.py`): each trial's log ends with its tool counts and where its spend went, and records each time the harness stepped in or had to leave a step out. A `version` line marks each time the deliverables changed, a `standstill` line each standstill note, an `unchecked` line each requirement that ends the trial not checked, with the reason, a `summary-cost` line what the closing summary cost, and a `summary-missing` line how many deliverables the summary was told were never written, and a `toolbelt` line which helper packages were uploaded and passed their self-test, and a `compaction` line each compaction with its share of the budget and whether the first version existed. `python -m eval.behaviour RUN_DIR...` counts these lines per trial and runs the source check offline on the delivered files, so two arms of one batch can be compared on what they did.

The project index (`ple/kb.py`, `workstation/`):

- at intake every project file (PDF, Word, Excel, CSV, text, HTML, DXF, IFC, images and zip members) is copied out of the task container, files over 10 MB in parts, and digested in background worker calls while the trial goes on: text by page or section, tables, drawing layers, blocks, text and dimensions, model elements by storey, and scanned pages read by OCR and marked inferred. A digest call gives way to any worker call the trial is waiting on, and starts again after it; the digest stops before the final checks. Text past a cap is noted, not read, and what a digest left out (cut tables, unread text) is shown to the model. Digests, the index and cached files are kept within their storage budgets under `/tmp` of the serve container, and the index ranks parts by BM25 (SQLite FTS5);
- the model reads the project with `kb_search`, `kb_read`, `kb_table` (with `save_to`, the whole table is written as CSV), `kb_refs` and `kb_view_page`, which sends a PDF page or an image as a picture after the tool results when the model's profile says it takes images, and the page's text otherwise; at most 2 pictures a turn and 24 a trial;
- each digest is also read for what the document says about itself (`ple/docfacts.py`): its number, revision, date, issue status and kind from its title lines, the rows a transmittal lists, and the sentences that supersede another document or state an order of precedence. The document register (`ple/documents.py`) joins this with what the names and folders say: a file is not current when its own stamp, a transmittal row for its revision, a supersession statement or a later revision of the same number says so, and each flag names its evidence. Search puts files that are not current after the current ones and marks them, `kb_read` shows each document's facts and whether it is current, and a citation of a superseded document by file name or by number and revision ("E-210 Rev C") is found before the model finishes. Published codes and standards keep their own revision history to themselves;
- `kb_count` takes quantities off the current files: block inserts by block and layer, model elements by type and storey, tag mentions per page and drawn length by layer, with the files counted and those left out as not current. With a schedule column (`PATH:TABLE:COLUMN`, or with a quantity column) it says which names agree, which differ and which were counted but not scheduled;
- the drawing graph: every sheet a title block defines, every detail callout (`3/S-501`), drawing-index row and table row, and every tag, grid line and spec section a page mentions, so `kb_refs` answers where a name is defined and where it is used, page by page. DXF digests also total line lengths and closed areas by layer;
- the first message says how far the index has got, which files are scanned and which could not be read, what the documents say about which files are current, and the sheets that are called out but defined nowhere.

The engineering records (`ple/requirements.py`, `ple/limits.py`, `ple/decisions.py`, `ple/bounds.py`, `ple/basis.py`):

- a requirement keeps its authority (the kind of document its source is) and is marked superseded when the register flags its source. A requirement recorded as restating another (`same_as`) with a different limit is settled by the order of precedence of their sources, and one taken from the task instruction governs over any project document; a tie is left conflicted for the model to decide with the `decide` tool. A value the model takes from engineering knowledge, with no table in the project, is recorded as an assumed requirement naming the table;
- `calc_sheet` writes the recorded calculations as a calc sheet (id, description, formula, inputs with units, the clause or formula each follows, and result) in Markdown or CSV; a deliverable path goes through the issue desk like any other write;
- `decide` keeps each engineering decision with its evidence, the options it rejects and the requirements and calculations it feeds. A failing check names the decisions to revisit, and the final message lists the decisions;
- after the requirements, the final message lists the key results (each calculation bound to a deliverable, with its value as recorded and where it is reported), where each requirement is reported (its place in a deliverable, or that it has none) and the assumptions (each requirement recorded as assumed, with its source), then the decisions;
- the final message's requirement block starts with closure: "Closed" when every hard requirement that still governs passes its check, otherwise "Not closed" with each open requirement and why. Closure decides what the message claims; it never holds back delivery;
- before the model finishes, a delivered value far outside the usual range of the quantity its column or key names is reported as a likely unit slip, and the requirement sentences of the current criteria and specifications whose amounts neither the records nor the deliverables state are listed.

Checks before the model finishes (`ple/domain.py`, `ple/crossfile.py`, `ple/imports.py`), each quiet when it cannot decide:

- each confirmed hard requirement's limit is looked for where its source points: the cited page of each cited project file and then the whole file (a printed page number need not be the file's), in any unit, feet and inches and fractions included, and to the precision each number is written with. A limit that no cited file states is reported, asking the model to read the clause again. Skipped: inferred and assumed limits, sources that name a published standard or no project file, a name two folders hold, and files that cannot be read whole (longer than the read, scanned pages not yet read, text the digest left out);
- a calculation whose result lies outside the usual range of its quantity says so in the `calc` tool's reply, and is still recorded;
- two deliverables that state the same named value differently, after unit conversion and to the precision of the less precise one, are reported: one of them is usually left from an earlier pass. A JSON value is named by its key and the object that holds it (`feeder` and `length_m` make `feeder length`); names of one word are not compared, since which object they belong to is not known;
- a Python deliverable is compiled with the task container's `python3` and its imports are looked up there, until the version checks clean; none of its code runs and nothing is written beside it;
- at the check stage, a task with a memo deliverable gets one brief: write the criteria the grading engineer would use, grade the memo against them, and fix the top three misses once.

Python helpers for the model's own scripts (`toolbelt/`, uploaded by `ple/toolbelt.py`): at intake, when the task container has `python3`, the harness writes `ple_checks` and `ple_solvers` to `/tmp/ple-tools` in one command and runs their self-tests there, and the system prompt names the ones that passed. `ple_checks` compares a value with a limit in the requirement tool's own grammar and units, and checks clearances, clashes, separations, loads served, voltage drop, ampacity, counts and schedule tags; each result is logged, and a result tied to a requirement (`rid="R3"`) sets its outcome. `ple_solvers` routes services orthogonally in 3D around obstacles with clearances, separations and bend costs, joins many terminals in one tree (Steiner), sizes conductors and conduit from tables the model cites, computes conductor areas and DC resistance from the wire gauge, and does the cooling (sensible load, airflow, chilled-water flow) and sprinkler (K-factor flow, Hazen-Williams loss) arithmetic. Both are stdlib only and run on Python 3.9 or later.

A tool output longer than the prompt takes is saved whole to `/tmp/ple-outputs/` in the task container, and the model gets its head and tail with the path (`ple/spill.py`).

`TOKEN_BUDGET` sets the cap in US dollars per task, at the competition's fixed prices; `0` means no cap. Unset, Neon is capped at $10, Flash at $2.75 and gpt-oss at $0.20, and other models are not capped. A value over $100 is taken as a token count set by mistake, so the default cap is used.

Each part can be switched off for an A/B run with `PLE_OFF`, a comma-separated list of switches. With every switch off the harness is the plain sample.

The entry ships with only the parts our paid runs measured switched on. `PLE_OFF` in `submission.yaml` turns off the engineering records (`docs`, `checklist`, `reqs`, `calc`), because in our runs on Gemini 3.8 Flash at $2.75 a task they used more of the cap than they returned in score, and every part built after those runs (`kb`, `spill`, `checks`, `solvers`, `bounds`, `ledger`, `coverage`, `count`, `calcsheet`, `review`, `authority`, `closure`, `skills`, `reverify`, `calcbounds`, `crossfile`, `imports`, `actions`, `finalmap`, `lean`, `effort`, `playbook`, `plateau`, `digest`, `rank`, `rollback`, `probeos`, `subagents`, `reextract`, `reviewgrade`, `parallel`, `checker`, `exectest`, `stubs`, `exitchecks`, `scoped`, `mcprank`, `richread`, `pdflen`, `manifestlog`, `packages`, `doclevels`, `bashdesk`, `objective`, `allstubs`, `ifcwrite`, `docexit`, `checkexit`, `namehint`, `stepeffort`, `serveroute`, `checkertest`, `ocrinferred`, `clauseorder`, `reextractall`, `calccheck`, `assumptionsin`, `optional`, `stagecompact`, `provenance`, `asks`, `escalate`, `headeronly`, `independent`), which stays off until a run measures it. Four parts built later are on, because a three-arm run on six dev tasks measured them: `imagetext`, `draftfirst`, `keepreads` and `hashstamp` scored the same as the entry without them (0.349 against 0.350) at 2% more cost, no trial compacted before its first version (4 of 6 did without them), and quotations that no project file holds fell from 20 of 35 to 9 of 42. `sendback` is on without a run of its own: it acts only on an answer given with nothing delivered before a first version is due, which no Flash trial in 108 gave, so it cannot change a Flash score, and a model that stops early needs it. A new switch ships off the same way.

| Switch | What it turns off |
| --- | --- |
| `guard` | The crash guard, and with it everything kept in the trial's state: the engineering records, the task states and the probe |
| `issue` | Atomic, ranked writes at the graded paths |
| `rank` | Ranking two parsing versions of a graded file by the hard requirements bound to it that pass |
| `audit` | Reading the deliverables back before the model stops and for the final message |
| `nudge` | Sending the model back when it answers early, and the longer empty-turn policy |
| `budget` | The spend cap |
| `retry` | Patient waits on capacity errors |
| `profile` | Measured model settings |
| `docs` | The document register: what the names and the documents' own title blocks, transmittals and statements say about which files are current, its notes, the marks in search, `kb_read` and `kb_refs`, and the drawing references that do not close |
| `checklist` | The coverage pass over the task's own list of asks |
| `reqs` | The requirement and check tools, and the requirements in the final message |
| `calc` | The calculation tool |
| `calcsheet` | The `calc_sheet` tool |
| `resolve` | Finding the deliverable or the member of a delivered zip that a requirement's or a calculation's location names loosely; without it a location is read only as written |
| `shortnote` | Keeping the check note to what the model can act on in a deliverable; without it the note also lists what could not be read, what was never checked and citations of documents whose names look superseded, and the final message gives the reason a requirement is not checked. A citation of a document whose own content marks it superseded is in the note either way |
| `states` | The schedule, the briefs, the first-version rule, returns, the later stop (95% of the cap, while `cache` is on) and the missing deliverables named in the request for the summary |
| `standstill` | The standstill notes, and the lines the schedule and the briefs add about keeping the deliverables current. The log's `version` lines stay while `trace` is on |
| `sendback` | Sending back, without counting a return, an answer that comes with nothing delivered before a first version is due (25% of the cap; at most 12 times). Without it such an answer counts as a return from the first one, three at most |
| `cache` | Summary and notes calls with the tools on; without it old tool results are trimmed in place, as the sample does, and the stop is back at 90% of the cap |
| `probe` | The container note in the first message |
| `probeos` | The OS line in the container note, and the probe with shell tools of a container without Python |
| `trace` | The trial's own log lines about tools, spend and interventions |
| `kb` | The project index: every project file digested in workers and the `kb_*` tools |
| `count` | The `kb_count` takeoff tool |
| `checks` | The check library uploaded to the task container, and reading its results into the requirements |
| `solvers` | The routing and sizing library uploaded to the task container |
| `bounds` | Reporting delivered values outside the usual range of their quantity |
| `ledger` | The `decide` tool, settling conflicting requirements by precedence, and the decisions in the final message (it needs `reqs` or `calc`); without it two conflicting requirements are both marked conflicted |
| `authority` | A requirement taken from a superseded document marked superseded, `same_as` for one stated again in another document, and the hint when two look alike (it needs `reqs`) |
| `closure` | The line opening the requirements in the final message that says whether every hard requirement passes its check, and the stop notes that follow it (it needs `reqs`) |
| `coverage` | Listing requirement sentences of the current criteria and specifications that neither the records nor the deliverables state (it needs `reqs` and `docs`) |
| `reverify` | Looking for each hard requirement's limit where its source points, and reporting one that is not there (it needs `reqs` and `kb`) |
| `calcbounds` | The note on a `calc` result outside the usual range of its quantity |
| `crossfile` | Reporting values that two deliverables state differently |
| `imports` | Compiling Python deliverables with the task container's `python3` and looking up their imports there |
| `review` | The check-stage brief that has the model grade its memo as the grading engineer would and fix the top misses |
| `skills` | The procedure cards that fit the task, in the first message |
| `playbook` | The playbook picked from the task's fingerprint, in the schedule and the first-version and check briefs |
| `effort` | The reasoning effort each stage asks for (it needs `profile`) |
| `plateau` | The note to stop refining an objective that improved less than 1% over three passes, and the `objective()` hint in the helpers' note |
| `actions` | Tracking the app actions the instruction asks for, and naming the open ones before the model finishes |
| `finalmap` | The key results, where each requirement is reported, and the assumptions in the final message |
| `lean` | Reporting scratch files in deliverable folders, and images over 2 MB there that the instruction does not name |
| `digest` | The engineering records at the end of the notes that replace old turns |
| `rollback` | Going back to the last stage's conversation when a model call fails |
| `subagents` | The `delegate` tool and its read-only helper |
| `reextract` | The clean reading of each confirmed hard requirement's cited text at the check stage |
| `reviewgrade` | The reviewer grade that breaks a tie between two memo versions |
| `parallel` | Running the reading calls of one reply together |
| `checker` | The `checker` tool and the runs of the model's registered checkers |
| `exectest` | Running an executable deliverable with the command the instruction states |
| `stubs` | The placeholders written at intake at the graded paths |
| `exitchecks` | The return to basis when a hard requirement has no limit |
| `scoped` | Refusing the reading tools in the issue stage |
| `mcprank` | Naming the app tools that fit each stage in its brief |
| `richread` | Reading bound values back from PDF text, IFC property sets and text deliverables |
| `pdflen` | Drawn lengths of PDF drawings |
| `manifestlog` | The deliverable and app-action status lines at the end of the trial's log |
| `packages` | Copying missing pure-Python packages into the task container |
| `doclevels` | Sending a model's documented effort levels when none is measured |
| `bashdesk` | Ranking a shell command's rewrite of a graded file against the issued version, and putting the better one back |
| `objective` | Ranking versions that meet the same hard requirements by how far they miss the rest, then by the checker's objective |
| `allstubs` | Placeholders that open in their own format for Excel, Word, PDF, IFC, ZIP and DXF deliverables |
| `ifcwrite` | The `ifc_write` tool, offered when a deliverable is an IFC model |
| `docexit` | The return to the documents stage when a register question is still open at the basis exit |
| `checkexit` | The return to the check stage when a hard requirement was never checked at the QA exit |
| `namehint` | Treating a document flagged by its name or folder alone as a warning rather than a supersession |
| `stepeffort` | Medium reasoning effort after two read-only turns in a row at compute and check |
| `serveroute` | The `route` tool, which runs the routing solver in a serve worker for tasks that ask for routing |
| `checkertest` | Registering a checker only after it passes a compliant sample and fails a violating one |
| `ocrinferred` | Recording a requirement read from an OCR page as inferred |
| `clauseorder` | Settling a conflict by the project's own order-of-precedence clause when it ranks both kinds of document |
| `reextractall` | Reading every confirmed hard requirement again in the clean pass, not only the first six |
| `calccheck` | Checking a recorded calculation's result against a requirement by the calculation's id |
| `assumptionsin` | Naming each assumed or unsettled requirement that no memo states |
| `optional` | Leaving paths the instruction only allows ("you may write") out of the required deliverables |
| `stagecompact` | Compacting the conversation once on entering compute, check or issue |
| `spill` | Long tool outputs saved whole to `/tmp/ple-outputs/` in the task container, with the model told where; without it they are cut in the middle, as the sample does |
| `imagetext` | `read_file` on an image answers with its OCR text, marked inferred, and the page view may give a value no text holds; without it an image gets the sample's binary-file notice |
| `draftfirst` | No compaction before the first version, up to 1.6 times the compaction point; the log's `compaction` lines stay either way |
| `keepreads` | The tool outputs a compaction cuts saved word for word in the task container and listed in the notes, which are asked to copy exact values |
| `provenance` | The source check at the pre-finish audit: identifiers, quotations and numbers in a deliverable that no project file holds, and the harness's own record IDs; with `kb` off the index is built for the check alone |
| `asks` | The ask review at check: one side call names unanswered asks, conclusions to try to disprove and documents relied on but not shipped |
| `escalate` | Write-only turns after a second reminder or standstill note in a row with no change to the deliverables |
| `hashstamp` | Telling a deliverable's versions apart by a checksum of its content (files up to 10 MB); without it by size and whole-second time |
| `headeronly` | The audit's warning about a CSV that holds a header row and no data |
| `independent` | The independent check: a second conversation that corrects the finished deliverables, on the last quarter of the cap and the time |

## Layout

| Path | What it is |
| --- | --- |
| `submission.yaml` | Entry name, model, build and start commands |
| `serve.py`, `taskbridge.py` | The harness: the sample's agent, with `# ple:` hooks into the guard |
| `ple/` | Harness components: guard, manifest, issue desk, round trip, audit, workers, replay, pricing, spend cap, retries, profiles, engineering records, task states, probe, trace, project index, long outputs |
| `.github/workflows/kit.yml`, `devtools/stub_model.py` | The kit's entry check (`kit check --no-smoke`) on every pull request to main, every push to main and on demand, against a stand-in model that answers the kit's probe, so it needs no key |
| `devtools/probe_models.py` | Measures each model's capabilities through the model proxy into `ple/profiles.json` |
| `workstation/` | Third-party engineering libraries (PDF, Word, Excel, DXF, IFC, OCR), imported only in worker processes |
| `ple/kb.py` | The project index: intake, storage budgets, BM25 search, the drawing graph and the `kb_*` tools |
| `ple/docfacts.py`, `ple/documents.py` | What a document says about itself, and the document register that decides which files are current |
| `ple/spill.py` | Long tool outputs saved whole in the task container |
| `ple/requirements.py`, `ple/limits.py`, `ple/decisions.py` | Requirement records with their limits, authority, status and closure; the limit grammar the check library shares; the decision ledger |
| `ple/takeoff.py` | Counts for `kb_count` and their reconciliation with a schedule |
| `ple/actions.py` | The app actions an instruction asks for, and which tool calls did them |
| `ple/sidecall.py`, `ple/subagent.py`, `ple/reextract.py`, `ple/grade.py` | Side calls on the loop's model; the read-only helper; the clean reading of cited requirements; the memo grade |
| `ple/parallel.py`, `ple/checkers.py`, `ple/exectest.py`, `ple/packages.py` | Parallel reads; the model's registered checkers; test runs of executable deliverables; copied pure-Python packages |
| `ple/independent.py`, `ple/registers.py`, `ple/safekeep.py` | The messages of the independent check, finding a register of requirements among the deliverables, and the copies that are put back where the check leaves a file worse |
| `ple/playbooks.py`, `ple/skills.py`, `skills/` | The task's fingerprint and its playbooks; the procedure cards and how one is picked |
| `ple/crossfile.py`, `ple/imports.py` | Values two deliverables state differently, and the compile and import check of Python deliverables in the task container |
| `ple/bounds.py`, `ple/basis.py` | The usual ranges of quantities in deliverables, and requirement sentences in the basis of design |
| `toolbelt/`, `ple/toolbelt.py` | The check and solver packages for the model's own scripts, and their upload to the task container |
| `devtools/digest_dir.py` | `uv run python devtools/digest_dir.py FOLDER [--query WORDS] [--refs NAME ...]`: digests a local folder with the intake's code and reports each file, the files that are not current and why, and where each NAME is defined and used; never commit its output |
| `devtools/lock_bundle.py`, `devtools/licenses.py` | Regenerate `requirements.txt` (every package pinned for the serve platform, installed with `--no-deps`) and `THIRD_PARTY_LICENSES.md` after a dependency change in `pyproject.toml` |
| `eval/splits.json` | Mini-suite and frozen held-out dev tasks |
| `eval/inventory.py` | Prints an inventory of the dev tasks from the official `dev_set.yaml`; never reads graders or reference files |
| `eval/report.py` | `uv run python -m eval.report [--final] [--tasks-dir DATASET/tasks] [--dev-set KIT/eval/dev_set.yaml] RUN_DIR...`: per task, score, minutes, tokens, US$, failed calls, spend-cap stops, files delivered, when the first version existed and when the deliverables last changed, re-reads and tools; per run, the plain and hidden-mix means, the zero-score rate, deliveries, how many trials ended over their spend cap and by how much at most, and how many trials ended with their first version unchanged (a frozen first version, counted from the log's `version` lines: a change that leaves a file's size and second of writing the same is not seen); for two runs, the paired difference with a bootstrap interval; for two or more, each task's score range across the runs; and the share of trials whose final message says Closed. With `--tasks-dir` it also reads each task's `instruction.md` and counts the trials that delivered every deliverable the instruction names. Never reads the grader's files. Without `--final` it opens a trial folder only for a task that `eval/splits.json` names and does not hold out |
| `eval/stats.py` | The run figures the report prints |
| `eval/labels.py` | `PLE_LABEL_BASE_URL=... PLE_LABEL_API_KEY=... PLE_LABEL_MODEL=... uv run python -m eval.labels [--final] RUN_DIR`: a cheap model labels why each trial that scored below 1 lost points (wrong format or path, timeout or early stop, misread document, wrong code clause, unit or arithmetic error, hard-constraint violation, incomplete scope, tool or environment error) into `labels.json`, and 20 of the labels go to `labels-sample.md` for a hand check. It spends money: run it only on a run worth labelling |
| `eval/tier1.py` | `uv run python -m eval.tier1 --labels eval/tier1-labels.json RUN_DIR`: scores the paths, superseded documents and hard requirements a stage-level run logged (`PLE_STOP_AFTER=basis` ends each trial after the basis of design) against labels made by hand; the labels file is git-ignored |
| `eval/behaviour.py` | `uv run python -m eval.behaviour [--final] RUN_DIR...`: per trial, what the harness and the model did, from the log: when the first version came, compactions before it, reminders and standstill notes, write-only turns and refusals, the ask review's counts and image reads; and the source check run offline on the delivered text files against the instruction and the transcript's tool outputs (outputs of commands that name a delivered file left out). Per run, the totals. Never reads the grader's files; skips held-out tasks unless `--final` |
| `eval/failures.py` | `uv run python -m eval.failures --tasks-dir DATASET/tasks --dev-set KIT/eval/dev_set.yaml [--final] RUN_DIR...`: what became of each trial: it scored, it delivered and scored zero, it left no deliverable, or the evaluator could not measure it. A trial delivered when the file its grader reads is there (the kit's dev-set file names it); for a task graded on whole folders, when every deliverable the instruction names is there, so scripts and drafts beside a missing deliverable do not count. With the dev-set file each run is also split by how its tasks are graded |
| `eval/figures.py` | `uv run python -m eval.figures before-after --before RUN... --after RUN... [--dev-set KIT/eval/dev_set.yaml] --out FILE.svg`: one row per task both arms measured, a dot for each arm's score, grouped by whether the first arm scored on the task, or with the dev-set file by how the task is graded. `uv run python -m eval.figures breakdown --tasks-dir DATASET/tasks --dev-set KIT/eval/dev_set.yaml --bar NAME RUN... --bar NAME RUN... [--shared] [--by-grading] --out FILE.svg`: one bar per arm, split by what became of its trials; with `--by-grading`, a bar per arm for each way of grading. `uv run python -m eval.figures budget --point NAME CAP RUN... --point NAME CAP RUN... [--dev-set KIT/eval/dev_set.yaml --by-grading] [--mark CAP TEXT] --out FILE.svg`: the mean score against the spend cap, over the tasks every run measured; points with one name are joined into a line, and with `--by-grading` there is a panel for each way of grading `uv run python -m eval.figures repeat --shares FILE.json --out FILE.svg`: one bar per task run several times, split into the share of its score earned in every run, in some and in none |
| `docs/writeup/` | The writeup, editable SVG figures and PNG exports for Kaggle |
| `artifacts/` | Dev-set outputs exported by the official `eval/run.py`. The [manifest](artifacts/manifest.json) lists the included tasks and their local grades. |

## Dev loop

Bundle check (Docker, no model): from `../ple-official`, `uv run python -m kit build ../physical-engineerings-last-exam --rebuild` builds `/opt/harness` as the server does. On Dec 12 it built in 41 s to a 328 MiB bundle (limits: 30 minutes, 2 GiB), and `serve` imported in about 1 s inside the image.

Offline tests (no model, no Docker):

```bash
uv sync
uv run pytest -q
```

The fake evaluator runs one task against a harness the way the competition evaluator does, then writes `transcript.jsonl`, `serve.log` and `summary.json` under `runs/fake/<time>/` (gitignored). It copies the task folder first, so the original is never changed. To replay a recorded run without calling a model, put the replay settings in an env file:

```bash
# replay.env
MODEL_NAME=gemini-4-neon
MODEL_BASE_URL=http://replay.invalid/v1
PLE_CASSETTE=runs/cassettes/example.jsonl
PLE_CASSETTE_MODE=replay
```

```bash
uv run python -m devtools.fake_eval --task-dir path/to/task --instruction-file path/to/instruction.md --env-file replay.env --sandbox docker
```

`PLE_CASSETTE_MODE=record` records a live run instead, and `replay-strict` fails on the first model call that differs from the recording. A live model must use `--sandbox docker`: the local sandbox runs commands on this machine, so the CLI refuses it unless the model is replayed or `--allow-host-exec` is passed. (The guard trusts the serve command to honour `PLE_CASSETTE`; a harness that ignores it would call a live model.)

Replay a recorded run with `--sandbox docker` as well. The Docker sandbox's workdir is `/app` unless `--workdir` says otherwise, while the local sandbox's workdir is a different host folder on every run, so a recorded command or path that names `/app` fails there and the run quietly takes another course. The local sandbox suits synthetic cassettes from the tests. Plain `replay` serves a recorded call even when the request differs; `summary.json` reports how often that happened as `replay_divergences`.

To run a dev task the way its grader sees it, build the task's own image from its `environment/` folder and pass it with `--image`. Pass the task's `workdir` (often `/filesystem`) with `--workdir`, and give the folder that is copied into that path as `--task-dir`.

The Docker sandbox has no network and the task container's limits (2 CPUs, 4 GB of memory, 8 GiB per file). It stops itself if the workdir grows by more than 2 GiB, because that folder is on this machine's disk.

## Running locally

The official kit lives in a separate clone of [google-research/ple](https://github.com/google-research/ple) next to this repo (`../ple-official`). From that clone:

```bash
uv run python -m kit check ../physical-engineerings-last-exam
uv run python eval/run.py ../physical-engineerings-last-exam --tasks <id,id>
```

Keys and proxy settings go in a `*.env` file outside git (see `.gitignore`) and are passed with `--env-file`.

## License

Apache 2.0. See [LICENSE](LICENSE). `serve.py` and `taskbridge.py` start from Google's Apache-2.0 sample code and keep its notices.
