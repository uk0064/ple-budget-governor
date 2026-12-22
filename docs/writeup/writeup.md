# Most zeros are missing files

Code: [github.com/uk0064/ple-budget-governor](https://github.com/uk0064/ple-budget-governor)

**16 of the baseline’s 17 zero scores came from missing deliverables.** The remaining zero came from an evaluator failure. In one trial, the agent calculated how far a foundation would settle, spent 38 calls on Word formatting and setup, and ran out of money before assembling its memo. The grader had nothing to read.

We added a budget governor to Google’s `custom-openai` sample. It asks for a working draft by 25% of the budget and gives the agent time to check and revise it. **On the 17 tasks with scores for both the sample and our frozen harness, mean score rose from 0.081 to 0.214 while mean spend fell from $2.56 to $2.32.** In an earlier harness trial, the agent delivered the foundation memo, then revised it. The rewrite kept the calculation but weakened a restriction on construction.

## 1. What we measured

Gemini 3.8 Flash generated the exported files. Both systems used a $2.75 target per task, the same retry controls and competition token prices. We used Claude Opus 5.5 through our own API key wherever grading required a model judge. For Stage 2 we selected `google-cloud/gemini-4-neon` with a $10 default budget. Our cloud projects lacked access, so we have no Neon task results. The competition allows dev artifacts generated on another model when the writeup names that model and the judge, as this paragraph does.

**Current export.** We froze the harness settings and ran 18 tasks. All 18 produced deliverables, 15 earned points and the mean score was **0.211**. Counting the 11 unexported tasks as zero gives **0.131 over 29** using local grades. The baseline had one evaluator failure among those 18, leaving 17 matched tasks.

| Comparison | Tasks | Sample | Harness | Mean change (95% interval) |
| --- | ---: | ---: | ---: | ---: |
| Frozen harness, matched | 17 | 0.081 | 0.214 | +0.133 (+0.040 to +0.264) |
| Held out of tuning, within those 17 | 8 | 0.101 | 0.180 | +0.079 (+0.004 to +0.169) |
| Historical comparison | 29 | 0.123 | 0.223 | +0.100 (+0.033 to +0.186) |

Every frozen trial left its deliverable; the sample did on 7 of the 17 matched tasks. A delivered file cost $2.32 with the harness and $6.21 with the sample.

**Historical comparison.** When credit ran short, we supplemented the 18 frozen runs with 11 earlier full-budget trials. We ranked earlier runs by the fewest differences in enabled features, breaking ties by recency. Scores played no role in that ranking. Six came from a run one switch away from the frozen settings and five from runs five switches away. For the 29-task mean, the unmeasured baseline trial counts as zero.

**How much did one big win matter?** On the 17 matched tasks, the harness improved eight scores, tied seven (one moved by 0.0002) and lost two. A site model went from 0 to 1. Excluding that task reduces the mean gain from +0.133 to +0.079.

Scores range from 0 to 1. We resampled paired task differences 10,000 times. The intervals describe variation across tasks. They exclude run-to-run variation on the same task. The baseline used dataset revision `9ca4de83` and the frozen runs used `cff3e546`. We left the eight held-out graders unopened. One judge graded every rubric task. We have no uncapped run; uncapped Flash entries on the public dev board score 0.19 to 0.30 at $2.06 to $3.56 a task.

## 2. Where the zeros came from

![Figure 1. Outcomes on 29 dev tasks for the baseline, historical harness and current export.](breakdown.png)

We checked the paths listed by the evaluation kit. For whole-folder grading, we checked for the requested deliverables so helper scripts alone could not count as delivery. Twelve of the 16 missing-file trials logged a budget stop. The cause of the other four is less certain.

The largest gain came on the 15 tasks with automated checks, including three that also use a judge. In the historical comparison, the baseline earned points on two and the harness on ten. The other five harness trials produced files that earned zero. A valid file can still contain a failed design.

## 3. How the governor works

![Figure 2. The governor schedules drafts and checks around the sample’s model and tool loop.](architecture.png)

The governor compares the fractions of time and money spent and uses the larger one. Each tool result shows the budget used. The agent gets a brief when it enters a new stage.

- **Draft.** The harness extracts requested paths from the instruction. At 20% it asks for working files. Reminders start at 25% if drafts are missing. The harness can also send a premature final answer back for more work.
- **Revise.** The harness tracks content changes and flags a draft that sits unchanged for 15% of the budget. It defers conversation summaries while waiting for a first draft, subject to a context limit, and saves trimmed tool outputs for later lookup.
- **Check and issue.** The harness reads files back, checks that they parse and reports missing or broken outputs. At 95% it closes tools to reserve room for the summary. A single model call can overshoot the target.

## 4. Which changes helped?

We compared earlier configurations on the same eight measurable tasks from a nine-task suite. Six used automated checks. Switches let us disable individual interventions without changing the agent loop.

| Configuration | Mean score | Deliveries on six tasks with checks |
| --- | ---: | ---: |
| Sample | 0.052 | 0/6 |
| Governor and engineering records, two runs | 0.136, 0.112 | 6/6 both times |
| Governor off | 0.083 | 0/6 |
| Records off, two versions | 0.156, 0.149 | 6/6 both times |
| Records and standstill reminders off | 0.133 | 6/6 |

Turning off the governor eliminated delivery on all six. The first version without the requirements register and calculation tools gained +0.104 over the sample (+0.034 to +0.180). We left those tools off. The two runs with records differed by 0.024, so small score differences deserve caution.

Adding more tools also had a cost. On 12 tasks, enabling all 78 features available at the time raised mean spend from $2.42 to $2.57 and reduced mean score from 0.227 to 0.198. In one failure, our audit mistook a filename pattern for two required files. The agent created the extra files in four of five trials.

The eight-task suite favors tasks where the sample struggled. On the five rubric tasks in the 12-task comparison where the sample earned points, the earlier harness averaged **0.053 less** (−0.150 to +0.018). We looked at what changed during revision.

## 5. The calculation survived revision. The decision changed.

In `footing-settlement-verification`, a reviewer must assess foundation movement before a planned concrete pour. In our earlier trial (`core-v2-no-domain`), both agents spotted that the original calculation omitted the slow compression of clay under load.

| Engineering step | Sample | Earlier harness |
| --- | --- | --- |
| Establish the design basis | Read the project record and computed settlement | Found the omitted clay calculation by 10% of budget |
| Prepare a reviewable memo | Tested document styles and built separate modules | Wrote a complete draft at 34% |
| Check and issue | Budget expired before assembly. Score 0 | Reached the check stage at 72%, rewrote at 88%. Score 0.274 |

The draft added 5.12 inches of long-term settlement to 0.90 inches of immediate movement. **6.02 inches exceeded the project’s 1-inch limit.** The draft cited a requirement to hold added loads on the affected block pending written disposition.

The rewrite kept the arithmetic but dropped that citation. It assigned the pour to another block without showing where that location came from. It then proposed allowing the pour if an engineer confirmed that no load would transfer to the affected block.

A licensed engineer reviewing the memo would trace the pour on the drawings, check which foundations carry the load and keep the hold explicit until the responsible engineer resolves the uncertainty. Our file audit could verify that the memo opened. It could not detect that change in judgment.

## 6. What we tried next

**Preserving evidence.** We reviewed 42 trials before opening any graders. On six tasks, retaining source text cut quotations we could not match to a source from 20/35 to 9/42. Mean score barely moved (0.350 to 0.349). Adding a separate fact check reduced unmatched quotations to 0/9 but raised mean spend from $2.07 to $2.65 and scored 0.344. We kept source retention alone.

![Figure 3. Across six rubric tasks, an average of 52% of available points went unearned in every run.](repeat.png)

**Repeated errors.** We then examined the 21 open tasks’ graders. Across six rubric tasks with 3–10 positive-scoring, full-budget runs each under different settings, 73% of 169 criteria received the same verdict every time. The harness earned 74% of the points on criteria worth 1–2 points each, but just 16% on those worth 9–10. One reviewer classified the losses. Reporting gaps in the record and carrying a finding through to a decision each accounted for about a quarter of lost points. Wrong values accounted for 7%.

**Independent review.** We gave a second conversation the task and draft without the author’s reasoning. It changed one of 11 graded files. The mean gain of +0.006 (−0.001 to +0.015) fell below our preset +0.020 threshold, so we disabled it. This reviewer and one audit warning were the only additions after grader inspection. Neither incorporates grader content.

## 7. How much more does a larger budget buy?

![Figure 4. Flash scores against actual mean token cost at three budget targets on the same 12 tasks.](budget.png)

We ran the earlier records-off harness once at each target on 12 tasks. Doubling the target from $1.38 to $2.75 changed the six automated-check scores by **+0.001** on average (−0.043 to +0.036). The six rubric scores rose **+0.064** (+0.017 to +0.102).

In hindsight, using half the budget for checks and the full budget for rubrics would have cost **$1.82 instead of $2.42** per task, with nearly identical mean scores (0.226 versus 0.227). The trade-off for that 25% saving was one fewer deliverable (11/12 versus 12/12). The harness cannot reliably identify the grading method in advance, so we kept the full budget.

## 8. Two models, two ways to stop early

We compared Gemini 3.8 Flash and gpt-oss 120B on the same 12 tasks with and without the earlier harness. Engineering records were off. The budgets differ by model. Costs exclude judging.

| Model and budget | Agent | Mean score | Delivered | Mean token cost |
| --- | --- | ---: | ---: | ---: |
| Flash, $2.75 | Sample | 0.182 | 5/12 | $2.56 |
| Flash, $2.75 | Harness | 0.227 | 12/12 | $2.42 |
| gpt-oss 120B, $0.20 | Sample | 0.000 | 0/12 | $0.0033 |
| gpt-oss 120B, $0.20 | Harness | 0.024 | 3/12 | $0.0405 |

Both models delivered more often. Flash spent less with the governor. The gpt-oss sample typically stopped after a few calls, leaving almost its entire budget unused. Getting it to continue increased spend.

Across all 14 matched gpt-oss tasks, delivery rose from 0 to 5 and mean score from 0 to 0.034 (+0.009 to +0.067). All nine remaining failures exhausted the three chances to resume work. Flash never hit that limit in 108 trials. The frozen harness allows up to 12 additional returns before the draft deadline. We have yet to measure that change on gpt-oss. Our remaining credit covered only a partial second-model comparison. Nothing in the governor names a model: it schedules by the share of money and time used, and per-model settings come from a measured profile.

The footing memo suggests what to check next. **When an agent lifts a hold, can it point to the new evidence that justifies the change?**
