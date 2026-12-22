# PLE Harness

An agent harness entered in the Physical-Engineering's Last Exam competition. It solves engineering tasks by driving a model through the competition's serve protocol.

## Competition

**Task**:
One engineering assignment from the benchmark: an instruction, project files and graded deliverables.
_Avoid_: problem, job, exercise

**Dev set**:
The 29 public tasks used for development, split into the mini-suite, the held-out set and the rest.
_Avoid_: training set, public set

**Hidden set**:
The 56 private tasks that score entries in Stage 2.
_Avoid_: test set

**Mini-suite**:
The 9 dev tasks run in full to measure progress between checkpoints.
_Avoid_: smoke set, quick set

**Held-out set**:
The 8 dev tasks frozen before any tuning, whose transcripts are read only after the final run.
_Avoid_: validation set, test set

**Trial**:
One attempt by the harness at one task, from the first task message to its end.
_Avoid_: run (for a single task), attempt

**Dev run**:
A batch of trials over chosen dev tasks, launched and graded together.
_Avoid_: eval, benchmark run

**Stage-level run**:
A dev run whose trials end after a named stage, scored on the records they logged against hand labels.
_Avoid_: partial run

**Failure label**:
One of eight reasons a trial lost points, given by a cheap model from the trial's log and checked by hand on a sample.
_Avoid_: error category, tag

**Deliverable**:
A file at a graded path, or an action in a task's project app, that a grader inspects.
_Avoid_: output, result

**Optional deliverable**:
A path the instruction allows but does not ask for ("you may write"); it gets no placeholder and is never reported missing.
_Avoid_: extra file

**Records digest**:
The engineering records written short at the end of the notes that replace old turns: hard requirements first, then the latest calculations, decisions, the other requirements and the instruction's asks, with how many were left out.
_Avoid_: memory, summary (the summary is the final message)

**Rollback**:
Going back, after a failed model call, to the conversation as it stood at the last stage brief, with a note of what failed, the deliverables on disk and the app actions already done; the files stay as they are.
_Avoid_: retry (a retry repeats the same call), restart

**Fingerprint**:
What can be seen of a task before work starts: its deliverables' formats, whether one is code or a model file a grader runs, whether one is a memo, whether the instruction asks for the least or the most of something or for answers to review items, its input files and its disciplines. Never the task's name.
_Avoid_: task type, task ID

**Playbook**:
How to work a kind of task, picked from its fingerprint: design and optimization, calculation, or document review and memo. A task with an executable output and a memo runs design and then the memo playbook.
_Avoid_: strategy, prompt style

**Skill card**:
A short method for a common task family (cable sizing, plan review, a settlement memo), given in the first message when the instruction's words and the task's files fit it.
_Avoid_: skill (a skill is a Claude Code feature), template

**Plateau**:
Three refinement passes in a row, each improving a design objective by less than 1% of the best value before it. A pass is one step of the model's work, however many values it logs. The model is told once per objective to stop refining it.
_Avoid_: convergence, stall (a standstill is about the deliverables, not the objective)

**Action**:
A step the instruction asks for in one of the task's apps, such as posting a summary in a channel or uploading a file to a folder. It is a deliverable: done when an app tool that does it answers without an error.
_Avoid_: side effect, task step

**Key result**:
A recorded calculation bound to a deliverable, listed in the final message with its value as recorded and where the deliverable reports it.
_Avoid_: headline number, output

**Scratch file**:
A file left in a deliverable folder from the work rather than part of it: a bytecode or notebook cache, a temporary, backup or lock file, or a copy of the harness's own outputs. The audit names them for the model to delete; the harness deletes nothing.
_Avoid_: junk, temp file (the issue desk's temporary files never reach a deliverable)

**Side call**:
A model call the harness makes beside the agent loop, on the same model and budget, with its own short conversation; it never enters the loop's conversation.
_Avoid_: hidden call, extra prompt

**Sub-agent**:
A helper that answers one question about the project in its own conversation and can only read; its answer comes back to the model as one tool result.
_Avoid_: child agent, worker (a worker is a process that parses files)

**Stub**:
A valid empty file of a deliverable's format that the harness puts at a graded path at intake; it counts as missing until the model replaces it.
_Avoid_: template, dummy file

**Checker**:
A script the model writes and registers for one deliverable, which the harness runs on each new version of it to rank the versions and to report failing checks; it is registered only after it passes a compliant sample and fails a violating one.
_Avoid_: validator, test (a test run executes the deliverable itself)

**Violation**:
How far a value misses its hard limit, as a share of the limit; versions of a deliverable are ranked by their summed violation before their objective.
_Avoid_: error, penalty

**Objective**:
A quantity a checker reports for the design to make smaller or larger (cost, run length); it ranks versions that meet the same hard requirements.
_Avoid_: score, metric

**Final message**:
The summary the harness sends when a trial ends; rubric graders read it alongside the deliverables.
_Avoid_: answer, summary

**Artifacts**:
The deliverables and final messages of a dev run, exported and committed with the entry.
_Avoid_: outputs, results

**Grader**:
A task's scoring code: automatic checks, a judge, or both. We read those of the open dev tasks to see why trials lost points, never a held-out task's, and nothing read there goes into the harness.
_Avoid_: verifier, scorer

**Judge**:
The model a grader asks to score rubric items.
_Avoid_: evaluator, grader model

## Protocol

**Evaluator**:
The competition's side of the serve protocol: it sends the task and carries out the harness's requests in the task container.
_Avoid_: runner, host

**Task container**:
The per-trial container holding the project files and deliverables, with no network.
_Avoid_: sandbox, workspace

**Serve container**:
The container where the harness itself runs.
_Avoid_: harness container

**Session**:
The one WebSocket connection between the evaluator and the harness for a trial.
_Avoid_: connection, conversation

**Request**:
An `exec`, `read_file`, `write_file` or `http` frame the harness sends for the evaluator to carry out.
_Avoid_: command, call

**Model call**:
One request from the harness to the model endpoint.
_Avoid_: completion, request

**Project app**:
An application a task serves over MCP inside the task container, such as documents, spreadsheets or email.
_Avoid_: tool server, world app

## Development tooling

**Fake evaluator**:
Our local stand-in for the evaluator, used to run the harness without the competition's infrastructure.
_Avoid_: mock evaluator, simulator, local runner

**Sandbox**:
The fake evaluator's stand-in for the task container: a local folder, or a native container without network.
_Avoid_: backend, workspace

**Cassette**:
A recording of the model's responses during one trial.
_Avoid_: recording, tape, fixture

**Model replay**:
Re-running a trial with model calls answered from a cassette instead of the model.
_Avoid_: replay (on its own)

**Artifact regrade**:
Grading committed artifacts again without running the harness.
_Avoid_: replay

**Cost summary**:
The tokens and US$ of a trial, computed from its usage reports at the competition's fixed prices.
_Avoid_: ledger, bill

## Harness

**Manifest**:
The list of a trial's deliverables that the harness found in the instruction: graded paths, their formats, and the members expected inside a zip.
_Avoid_: contract (for the list), checklist

**Candidate**:
A version of a deliverable offered for issue.
_Avoid_: draft, attempt

**Issue**:
To put a candidate at its graded path, which happens only if it ranks at least as high as the version already there.
_Avoid_: publish, save, deliver

**Issue desk**:
The part of the harness that ranks candidates and issues them with atomic writes.
_Avoid_: writer, file manager

**Round trip**:
Reading an issued file back from the task container and parsing it as its format.
_Avoid_: validation, verification (both are broader)

**Audit**:
Checking every graded path in the manifest: present, a regular file, parses, expected zip members, not older than the files it packages.
_Avoid_: review (that is the reviewer pass for memos)

**Worker**:
A subprocess of the harness with a memory cap and a timeout, used for parsing, solvers and model-written code.
_Avoid_: job, child

**Empty turn**:
A model turn with no visible text and no tool call.
_Avoid_: blank reply, null turn

**Capability profile**:
What one model accepts through the model proxy, measured by calling it: reasoning levels, token limits, image input, whether cache hits show in usage, and what a tool call must carry back.
_Avoid_: model config, model card

**Spend cap**:
The most a trial may spend on model calls, in US$ at the competition's fixed prices. Its setting is named `TOKEN_BUDGET`, but it is counted in dollars, not tokens.
_Avoid_: token budget (it is dollars), quota (that is the provider's limit)

**Capacity error**:
A model call refused because the provider has no capacity at that moment (HTTP 429 or 503), as opposed to a request the model rejects.
_Avoid_: rate limit (one cause of it), outage

**Check note**:
What the harness's checks find in the deliverables, sent to the model to act on: audit problems, findings and, the first time in a trial, the coverage pass. A list of problems still there is sent once more, then not again.
_Avoid_: review, feedback

**Unsourced value**:
An identifier, a quotation of four words or more, or a number in a deliverable that no project file the harness could read holds, nor the instruction. A computed result is unsourced too; the check note asks for its working rather than its source.
_Avoid_: hallucination (says why, which the check cannot know), invented value

**Ask review**:
The one side call at check that reads the deliverables against the instruction alone and names the asks left unanswered, the determinations to try to disprove, and the documents relied on that the task did not ship.
_Avoid_: coverage pass (that works from the checklist record), clean reading (that re-reads requirement citations)

**Independent check**:
A second conversation at the end of a trial that did not see the work being done: it starts from the task, the deliverables as they stand and the first conversation's summary, checks them against the project files, corrects the files itself and writes the final message.
_Avoid_: reviewer pass (the same conversation grades its own memo), ask review (a side call that only names gaps), checker (a script)

**Pre-finish note**:
The check note sent the one time the model tries to finish, in a trial that runs without states.
_Avoid_: nudge (that also names the reminders after empty turns), reminder

**State**:
One of the seven parts a trial's work is divided into: intake, documents, basis, compute, check, QA and issue. A trial is in one state at a time and moves forward as its budget is used or when the model answers. The model is shown them as six numbered stages.
_Avoid_: phase, step

**Budget share**:
The part of a trial's budget a state may use. For a trial under way, the share used is the larger of the share of its spend cap and the share of its time.
_Avoid_: quota, allowance

**Brief**:
A message the harness sends the model when a state begins, saying what that state is for.
_Avoid_: prompt, nudge

**First version**:
A deliverable the model has written at its path since the trial began, complete or not. A trial has its first version when every deliverable has one.
_Avoid_: stub (a placeholder the harness would write), draft, v0

**Standstill**:
A stretch of a trial in which no deliverable changes at its graded path although a first version exists.
_Avoid_: stale (says nothing of how long), idle (the model may be busy reading)

**Standstill note**:
What the harness tells the model during a standstill: put the results so far into the deliverables.
_Avoid_: pass note (a pass is the coverage pass or the reviewer pass), reminder, brief (a brief opens a state)

**Write-only turns**:
The turns after a second reminder or standstill note in a row with no change to the deliverables: tools that only read are refused, and writing a deliverable or running what builds it still works. They end when a deliverable changes, after 5% of the budget, or after six refusals.
_Avoid_: lockout, escalation (names the step that starts them)

**Frozen first version**:
A trial that ends with its first version still at the graded paths: nothing the model worked out afterwards reached a deliverable.
_Avoid_: stub, placeholder (those describe content; a frozen first version may be complete)

**Return**:
Sending a trial back to an earlier state because the model answered too early or a check still fails. Returns are capped per state and per trial. An answer that comes with nothing delivered before a first version is due is sent back without counting as a return.
_Avoid_: retry (a repeated model call), loop

**Stage compaction**:
The one replacement of the conversation by the model's notes and the records when a trial enters compute, check or issue.
_Avoid_: reset, summary

**Saved outputs**:
The tool outputs a compaction cuts, kept word for word in one scratch file in the task container per compaction and listed in the notes, so a value, name or quotation can be found again exactly.
_Avoid_: fact sheet (the model's own list), cache, notes (the model's summary)

**Re-read**:
A model call that pays the full input price for conversation the trial had already paid for, because that part no longer matches the provider's prompt cache.
_Avoid_: cache miss (new content misses too), re-send

**Trace**:
What a trial writes to its own log about itself: the tools it used, where its spend went and each time the harness stepped in.
_Avoid_: telemetry, transcript (the whole conversation)

## Project index

**Project index**:
Every project file of a trial, digested once and searchable, which the model reads through its own tools instead of parsing files itself.
_Avoid_: knowledge base, vector store (it ranks by words, not embeddings)

**Digest**:
What one project file yields when it is read once: its parts, its tables and notes on how well it was read (scanned pages, units, failures).
_Avoid_: extract, parse (the act, not the result)

**Part**:
A piece of a digest the model reads at one time: a page of a PDF, a section of a Word file, a sheet of a workbook, or a stretch of a drawing's or model's text.
_Avoid_: chunk (a chunk is how long text is cut into parts), page (not every part is a page)

**Inferred text**:
Text read from a picture of a page by OCR; it is marked as such and must be confirmed before it is relied on.
_Avoid_: OCR result

**Drawing graph**:
Which project file defines each sheet, tag, grid line and spec section, and which pages call it out, list it or mention it.
_Avoid_: cross-reference index, knowledge graph

**Callout**:
A mark on one sheet that points to a detail or view on another, such as 3/S-501 for detail 3 on sheet S-501.
_Avoid_: reference (too broad), link

## Engineering records

**Document register**:
A trial's project files with what their names, their folders and the documents themselves say about version and status: which files are revisions of one document, which is current, which are superseded, void, draft or archived, and which are change documents, each with its evidence. What a document says (its title block, its stamp, a transmittal, a supersession statement) is evidence; a name is a hint, never proof.
_Avoid_: file index, file list

**Current set**:
The documents that govern a task at its date; values are taken only from them. A document leaves it when its own stamp, a transmittal, a later document's supersession statement or a later revision of it says so.
_Avoid_: latest files (the latest file is not always the governing one)

**Supersession statement**:
A sentence in a project document saying that it replaces an earlier document or value, such as "this letter supersedes the 2024 memorandum". It takes the named document out of the current set; a value it replaces stays a fact about that value, not about a document.
_Avoid_: revision note, change note

**Precedence clause**:
A project document's own statement of which kind of document governs when two disagree; it settles a conflict between kinds it ranks.
_Avoid_: priority rule

**Change document**:
A document that alters or transmits others rather than being a version of one: an addendum, amendment, supplement, bulletin, RFI response, transmittal, change order or errata.
_Avoid_: revision (a revision is a version of the same document)

**Requirement**:
A condition the work must meet, kept with its limit and units, kind (hard, soft or objective), source document and clause, authority, and status: confirmed, inferred, assumed, conflicted or unknown as the model records it; superseded when its source is not current or a conflict is settled against it; needs review when its self-test fails.
_Avoid_: constraint, spec item, checklist item

**Authority**:
The kind of document a requirement's source is (change document, specification, criteria, drawing, correspondence, published standard and so on). Between two project documents of known kinds it decides which disagreeing requirement governs, unless the project states its own order of precedence; a published standard or a document of unknown kind is left to a decision.
_Avoid_: confidence, priority

**Restatement**:
A requirement that states another's condition from a different document. With a different limit the two conflict, and the order of precedence or a decision settles which governs.
_Avoid_: duplicate

**Check**:
Testing values against a requirement's limit, with the values given directly or read from an issued deliverable.
_Avoid_: validation, audit (the audit is about graded paths, not values)

**Self-test**:
Running a check on one value built to pass and one built to fail before trusting it.
_Avoid_: unit test

**Bound location**:
The place in a deliverable that reports a requirement's or a calculation's value: a table column, a single cell or a key.
_Avoid_: target, field (fields are part of a deliverable's schema)

**Calculation record**:
A computed value kept with its expression, its inputs with units, its basis and its bound location.
_Avoid_: calc sheet (that is a deliverable), ledger

**Calc sheet**:
A deliverable that lists calculations with their inputs and units, formula, the clause or formula each follows, and result, written from the calculation records.
_Avoid_: calculation record (that is one computed value the harness keeps)

**Takeoff**:
Counting quantities (devices, elements, tags, lengths) from a project's drawing, CAD and model data, taken only from current documents and reconciled against a schedule where there is one.
_Avoid_: estimate, count by eye

**Solver**:
A routine that does arithmetic the model is weak at, such as routing a service around obstacles with clearances or sizing a conductor from a cited table, and states why it stopped.
_Avoid_: tool (the model's tools are the calls it can make), optimizer

**Checklist**:
The separate asks and the exact column, sheet and key names that the harness reads from the instruction.
_Avoid_: requirements (most requirements come from the project documents), manifest (that lists graded paths)

**Register of requirements**:
A deliverable that lists what the work was engineered to, one requirement to a row with its source document and clause. The harness knows one by its columns, not by its file's name.
_Avoid_: document register (the project's files and which are current), checklist (the instruction's asks), constraint list

**Coverage pass**:
Asking the model, once before it finishes, to confirm that a deliverable answers each checklist item.
_Avoid_: review (that is the reviewer pass for memos), coverage audit

**Decision**:
An engineering choice kept with its question, the choice, why, the options it rejects, its sources and the requirements and calculations it feeds. A decision can settle which of two conflicting requirements governs, by the order of precedence or by the model's choice.
_Avoid_: assumption (that is a requirement's status), note

**Decision ledger**:
A trial's decisions, in the order they were made; a failing check points back to the decisions that feed it.
_Avoid_: decision log

**Closure**:
The state in which every hard requirement that still governs, and that can be checked here, passes its check. The final message says whether the work is closed and, when it is not, names each open requirement and why; one with no limit and nothing to check it is named as not checkable. Closure never holds back delivery.
_Avoid_: completion, sign-off

**Sanity bound**:
The usual range of the quantity a deliverable's column or key names, such as 0 to 10 % for a voltage drop. A value outside it is reported as a likely unit slip, not as a failed requirement.
_Avoid_: limit (a limit comes from a requirement), validation range

**Check library**:
The Python package uploaded to the task container whose checks the model's own scripts call. Each result is logged as a checker line, and a line tied to a requirement sets its outcome.
_Avoid_: toolbelt (the folder that holds the uploaded packages), checker script

**Basis-of-design coverage**:
Listing the requirement sentences of the current criteria and specifications whose amounts neither the recorded requirements nor the deliverables state.
_Avoid_: coverage pass (that is about the checklist)

**Source re-check**:
Looking for a confirmed limit where the requirement's source points, the cited page and then the whole of each cited file, in any unit and to the precision each number is written with. A limit no cited file states is a finding that asks for the clause to be read again; it never changes the record. A file that cannot be read whole is not judged.
_Avoid_: source validation, citation check (that finds citations of superseded documents)

**Cross-file disagreement**:
The same named value stated differently in two deliverables, after unit conversion and to the precision of the less precise one. One of them is usually left from an earlier pass.
_Avoid_: inconsistency, conflict (a conflict is between two requirements)

**Reviewer pass**:
At the check stage, the model writes the criteria the grading engineer would use for the task's memo, grades the memo against them and fixes the top misses once. It is a brief in the running conversation, not another model call, and its grade ranks nothing.
_Avoid_: self-review, critique

**Finding**:
Something wrong in a deliverable or a record that the model can act on, reported before it finishes: a hard requirement that is not met, a calculation that differs from the value the deliverable shows, a required name that is missing, a limit its source does not state, a cross-file disagreement, a value outside its sanity bound, or a Python deliverable that will not compile or import in the task container. A requirement that could not be checked is not a finding.
_Avoid_: issue (to issue is to put a candidate at its graded path), error
