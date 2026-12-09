#  Overcoming the data bottleneck with synthetic data

### What we learned about generating, judging, and trusting synthetic data


A team is blocked on data. Someone has an idea: ask a large language model for 10,000 examples. An hour later the spreadsheet is full of fluent, plausible, nicely formatted rows. Everyone is happy. Then the model trained on it performs exactly as well as before, or worse.

The data **looked right**. It just didn't **help**.

We have seen this pattern repeatedly while working with 14 industry teams on synthetic-data proofs of concept. The generator was rarely the problem. The problem was that nobody had decided what the data was *for*, or how they would know if it was any good.

This post is what we wish those teams had on day one. It gives you:

- **A mental model.** One loop and seven dials that describe almost every synthetic data project.
- **Four worked examples,** for when:
    -   you have *almost no data* (testing a customer service AI agent)
    -   you have *a lot of sensitive data* (sharing bank records without sharing customers)
    -   you have regular data but *limited rare cases* (edge case safety-critical systems)
    -   you have the right content in the wrong form, such as *messy documents* (small language model alignment)
- **A checklist** for starting your own project.

**Who this is for:** engineers, data scientists, and technical product people. You don't need to know how diffusion models work. If you can read a confusion matrix, you're fine.

> **TL;DR**
> - Synthetic data is a tool for a *downstream task*, not a goal in itself. Start from the task.
> - Generation is one step of five. Filtering and evaluation are where the true value is created.
> - There are seven "dials" (fidelity, diversity, coverage, quality, utility, privacy, efficiency). You can't max them all, so pick the ones your task needs.
> - Your starting data decides your method. Lots of data means train a generator. Almost none means build a chain of generators and verifiers.
> - "Which generator is SOTA?" is the wrong first question. Start with the task, the data you have, and the dials you need.

---

## Part 1: The fundamentals

### 1.1 Why data is the bottleneck

Modern AI is increasingly limited by **data availability, diversity, and quality**. Here are four main reasons why:

- **Sensitive data can't move.** Medical, financial, and enterprise data is often regulated or private. It's exactly the data that would improve many systems, and it's exactly the data you can't use freely.
- **Rare events are rare.** Defects, accidents, fraud, and long-tail user requests barely show up in real datasets. Those are the cases where models fail.
- **Labels don't scale.** Manual labeling is slow, expensive, and hard to repeat.
- **Complex tasks need complex data.** AI is taking on more complex, multi-step tasks. That creates demand for complex evaluation benchmarks and post-training data at scale, and that data is hard to collect.

Synthetic data answers all four. It can be diverse, controllable, and available at scale. It adds a layer of privacy. Above all, it can be **fit-for-purpose**: built to target a specific weakness instead of whatever the world happened to record.

### 1.2 What synthetic data actually is

> **Synthetic data** is a dataset that is generated, transformed, or augmented by a generative model, and designed to serve a downstream task.

The important word is *dataset*. It's far more than a single realistic sample. A dataset that is faithful to a real distribution, covers the cases you care about, and actually improves a downstream system is much harder to generate.

### 1.3 Why it matters more in the foundation-model era

Synthetic data is an old technique, and has been used for augmentation and as a shareable stand-in for private data. However, it has become an even more central technique over the past few years.

- Frontier models are trained on real corpora **and** on data synthesized by earlier model generations, especially in mid- and post-training.
- Teams use it to build **fine-tuning** datasets for smaller models.
- Teams use it to build **evaluation** datasets.

As AI takes on longer, multi-step tasks, evaluating it gets harder. A benchmark has to grow as complex as the real job, and teams rarely have such data before deployment. Synthetic data lets you design tests that target failure modes on purpose. We'll see exactly this in Part 2.

### 1.4 When to use it, and when not to

Foundation models made synthetic data easy to generate, which created a new failure mode: **lots of data that looks right but doesn't help**. Synthetic data only helps when it is *needed and justified* and when it is *evaluated properly*.

Use synthetic data when real data is missing, skewed, unusable, or too slow to get:

| Your situation | What you're really buying |
|---|---|
| No public data for your task or format | A seed training or eval set |
| Rare events (defects, accidents, long-tail intents) | Coverage of the tail |
| Privacy or regulation blocks sharing | A shareable proxy |
| Right content, wrong form (docs, logs, chats) | A format transformation |
| Labels humans can't scale (traces, boxes, preferences) | Supervision |
| A complex system with no benchmark | Controllable test cases |

**When not to:** if comparable real data exists and you haven't tried retrieval, labeling, or plain augmentation, try those first. In controlled comparisons, synthetic data still tends to lose to comparable high-quality real data ([Geng et al., 2024](https://arxiv.org/abs/2406.05184)).

### 1.5 The loop

Across very different projects (text, tables, images, agents) we kept seeing the same five-step pattern.

<!-- ARTIFACT: generation-loop
-->

![Figure 1. The synthetic data generation and evaluation loop.](figures/fig1_loop.png)

*Figure 1. The generation and evaluation loop. Generation is only one of five steps.*

1. **Define the task and understand your seed data.** What will this data be used for? What do you already have?
2. **Design the generator.** Choose the method and the models based on what you have.
3. **Filter.** Automated checks and judges drop obviously bad samples *before* the more expensive evaluation.
4. **Evaluate.** Measure the dataset on the dials that matter for your task.
5. **Scale.** Only after evaluation looks good, generate at volume.

Evaluation results should feed back into generation. Our advice is to **think about your evaluation criteria before you generate any data**. 


### 1.6 The dials

"Is the data good?" is too vague to act on. We break it into seven dials, each a different question:

![Figure 2. The seven dials of synthetic data evaluation.](figures/fig2_dials.png)

*Figure 2. The seven dials. Which ones matter depends on your task.*

| Dial | The plain-language question |
|---|---|
| **Fidelity** | Does it match the real distribution? |
| **Quality** | Is this individual instance valid and correct? |
| **Utility** | Does it help the downstream model or system? |
| **Diversity** | Are these new situations, or clones of the seed? |
| **Coverage** | Did we reach the tail we're missing? |
| **Privacy** | Is it too close to a real person or record? |
| **Efficiency** | What is the cost per *useful* sample? |

**You can't max them all**, because some of them pull against each other:

- **Fidelity vs privacy.** The more faithfully you copy the real distribution, the more likely you are to reproduce a few unusual real records, which raises leakage.
- **Diversity vs fidelity.** If you push for more diversity, especially in the rare tails, you can break the real class frequencies, and fidelity drops.
- **Quality vs diversity.** Quality filters can shrink diversity. They may reject unusual but valid samples as "outliers".
- **Utility is expensive.** It's the dial that matters most, because it translates directly to downstream performance. But measuring it usually means training or running the downstream system, which costs time and compute.

So the real question is not "how do I make the data good?" but "which dials does *my task* need, and what am I willing to trade away?"

<!-- ARTIFACT: dial-tradeoff
-->

### 1.7 Your starting data picks the method

What you already have shapes how you generate.

**If you have enough real data**
- Fine-tune a generator in-domain, then sample from it.
- Transform existing points: change style, viewpoint, language, or noise, or create counterfactuals.
- Convert format: images to text, conversations to audio, documents to Q&A.
- Bonus: grounding in real data also gives you a reference distribution to evaluate against.

**If you have almost none**
- You can still generate, using task descriptions, constraints, retrieval, tools, and human supervision.
- Evaluation becomes harder, because there's no reference to compare to.
- Rule of thumb: **decompose generation into a chain of generators, not one dump.** Don't ask a model for "10,000 diverse examples". Sample a persona, sample a scenario, ground it in a real record, generate, then verify.


### 1.8 How do you know it's good?

Evaluation also depends on whether you have a reference.

**When you have real data to compare against**

| Dial | Common approaches |
|---|---|
| Fidelity | Divergence measures (KL/JS), embedding distances, alpha-precision, and C2ST (train a classifier to tell real from synthetic; ~50% accuracy is the goal) |
| Diversity | Beta-recall, the companion of alpha-precision |
| Utility | Train on synthetic, test on real (TSTR), compared with training on real |
| Privacy | Nearest-neighbor distance to training rows, and membership inference attacks |

**When you don't have a reference distribution**
- **Rules and schemas:** format checks, physical bounds, code that must compile and pass tests.
- **Self-consistency:** can an expert, or a second model, recover the label?
- **Internal diversity:** cluster embeddings and inspect centroids and outliers.
- **Instance-level quality:** reward models, or an LLM-as-judge with a clear rubric.
- **Experts in the loop:** review a *stratified* sample.

> **Common trap: "better teacher means better data."** A stronger model does not reliably produce better training data. A teacher's benchmark score says little about how useful its samples will be; the properties of the samples themselves matter more ([Kim et al., 2025](https://arxiv.org/abs/2412.03679)). Under a fixed compute budget, a cheaper generator that can produce more samples can beat an expensive one on coverage and diversity, though its extra samples may carry more flawed reasoning, so evaluation is critical ([Bansal et al., 2025](https://arxiv.org/abs/2408.16737)). The important lesson is to measure the *sample*, not the brand of the teacher.

<!-- ARTIFACT: method-selection
-->


### 1.9 The four questions we ask on every project

Every project we worked on, however different, started with the same four questions. 

1. **What's the task, and what's the success metric?**
2. **What data exists?** Real, adjacent, or none?
3. **Which dials should we prioritize?**
4. **What's the generation chain, and what in it is checkable?**

And one question *not* to start with: "Which generator is SOTA?" The model is the last decision, not the first.

---

## Part 2: Case study 1. Testing an AI agent when you have no test set


**The art of generating data with verifiable outcomes lies in designing a system, with rules, constraints, and checks, that makes correctness something you engineer in rather than hope a model gets right.**

> **The situation:** *You can't ship an agent you haven't tested, and you have no test set.*

Imagine a retail company building an AI customer service agent. The agent talks to customers and uses **tools** to look up and change a database: check an order, cancel it, update a shipping address. Before it goes live, you want to know how it behaves. Will it follow company policy? Will it make a wrong change to the database?

You need a benchmark: a set of realistic customer requests, with known correct outcomes. You don't have one, and writing hundreds by hand is slow. This is a perfect fit for synthetic data.

### 2.1 The four questions

| Question | Our answer |
|---|---|
| **Task and success metric** | Benchmark agentic systems *offline*, before deployment |
| **What data exists** | A database, tools, a written policy, and a handful of hand-verified seed tasks. No real task dataset. |
| **What's missing** | A set of tasks with *golden solutions*, covering different request types and different kinds of customers |
| **Which dials** | **Diversity**, **fidelity**, and **quality** |

Notice the shape of this problem. With almost no data, there's no reference distribution to compare against. We can't measure "similarity to real tasks". We have to build correctness into the generation process and *check it by rule*.

### 2.2 Generate: work backward from the answer

The obvious approach is to ask an LLM: "write 100 customer service scenarios." The result tends to be repetitive, and, worse, you don't know whether the scenario can even be completed correctly by the tools. Where is the right answer?

We flipped it: **generate backward from verifiable ground truth, not forward from prompts.**

Each dial maps to a design decision in the generator:

- **Diversity:** sample different *customer personas* and different *task types* (in our retail domain: order inquiries, cancellations, address updates, and cancellation requests the agent should *refuse*).
- **Fidelity:** start each task from a *real row* in the database, an actual order and an actual customer, so the task refers to things that exist.
- **Quality:** use a strong LLM with generous context: the policy, the tool specs, the rules for that task type, and a few seed examples.

The generator then writes the task *and its reference solution*: the sequence of tool calls that produces the correct final state of the database. **Suggestion**: Try sampling the sequence of tool calls first, verify them, and then generate the task around the solution.

![Figure 3. Structure of a task and the roles in the pipeline.](../../implementations/agent_benchmark_generation/images/task_structure.png)

*Figure 3. A task contains a user scenario (who the customer is and what they want), and an oracle solution that is hidden from the agent being tested.*

### 2.3 Filter: a verification gate

An LLM can hallucinate a task that sounds great and is impossible, or one that breaks company policy. So before any task enters the benchmark, it passes an automated gate:

1. **Policy rules.** Does the reference solution respect the company policy? (For example, only pending orders can be canceled.)
2. **Task-type rules.** An "inquiry" task must not change the database. A "cancel" task is allowed to.
3. **Replay.** Run the reference solution against a fresh copy of the database. Does it execute cleanly and produce a well-defined final state?

Only tasks that pass all three are kept. Everything in the gate is checkable by *code*, no human required. 

### 2.4 Evaluate: score outcomes, not scripts

Now we have a benchmark. To test an agent on it, we simulate the customer too. A second LLM plays a persona and talks to the agent turn by turn, while the agent uses tools against the database.

Score the **outcome**, not the exact sequence of steps:

- Did the **final database state** match the target?
- Did the agent **say the required information** to the customer?

This design is inspired by [τ-bench](https://taubench.com/).
Two reasons: there are often several valid ways to reach the same result, and the outcome is what the business cares about. If the agent trajectory is what you want to evaluate, you can use actions produced in the benchmark as a proxy for the ground truth trajectory.

Don't rely on the model to be right. Build the system around it:

- **Rules** encode what must always hold, such as company policy and the requirement that only pending orders can be canceled.
- **Constraints** limit what the generator is allowed to produce, such as which task types may write to the database and which real records a task may start from.
- **Checks** verify each task after it is written, such as replaying the reference solution and confirming that the final database state is exactly what the task claims.

When correctness is engineered in, a bad task usually fails loudly at the gate instead of quietly contaminating the benchmark. The model still does the creative work, but the system decides what counts as right.

We ran two kinds of systems on the same benchmark:

- A **single agent**, one LLM running a multi-turn tool-calling loop.
- A **multi-agent pipeline**, where roles are split into a planner, an executor (the only one allowed to call tools), and a critic, with the simulated customer on the other side.

Both were scored with the same metrics, so you can compare them on equal terms. That is the real payoff of the benchmark: **it lets you ask whether the extra complexity is worth it.**

### 2.5 Scale, and what we'd improve

To see whether the approach held up on a bigger world, we moved from a small retail domain to a larger **SaaS billing** domain, with dozens of accounts, subscriptions, and invoices. We generated a *stratified* set of tasks: every task type crossed with every personality style, over different accounts.

If we were to keep going, there are two upgrades we'd make to reduce hallucinated or low-value tasks:

- **Self-consistency checks.** Run each task several times and make sure the resulting database is the same across runs. A task whose result flips around is probably ambiguous or broken.
- **Structured generation instead of free-form prompting.** Build the tasks from a *structured representation* of the domain, such as a policy graph (as in [IntellAgent](https://arxiv.org/abs/2501.11067)) or a compositional generator (as in [tau2-bench](https://arxiv.org/abs/2506.07982)). This enables controlled diversity and coverage.

> **Pause and think.** We compare the *final database state*. What does that miss? And what would you gain, or lose, by reading the agent's full trace of tool calls instead?

**What surprised us:** the most valuable part of the pipeline wasn't the generator. It was the *gate*. Letting a model write tasks is cheap. A reliable filter is hard to design but provides enormous value.


---

## Part 3: Case study 2. Sharing data without sharing customers

> **The situation:** *How do you hand a colleague your customer data without handing over your customers?*

Scenario: a bank has a rich, sensitive dataset: accounts, clients, loans, cards, and years of transactions. Other teams and outside researchers could do useful work with it, and the bank would like to use it to build predictive models. But they can't just send the real records around.

For this case study, we used the Berka dataset, a relational dataset of a Czech bank with eight linked tables (clients, accounts, loans, transactions, and so on). The goal is a **synthetic copy** that behaves like the real data without exposing any real person.

### 3.1 The four questions

| Question | Our answer |
|---|---|
| **Task and success metric** | Share and augment data; later train a predictive model on it and use that model |
| **What data exists** | A *full* private relational tabular dataset. Plenty to train a generator from scratch. |
| **What's missing** | A useful synthetic copy that matches the real distribution *and* adds a layer of privacy |
| **Which dials** | **Utility**, **fidelity**, and **privacy** |

Compared to the agentic benchmark case study, here we have a lot of real data, so we have a **reference** to measure against. The challenge is *copying it faithfully without copying it too closely*.

### 3.2 Why spreadsheets are weird

Diffusion models are famous for generating images. The idea is surprisingly simple: take real data, **destroy it with noise in small, controlled steps**, then train a network to **undo the damage one step at a time**. To generate something new, start from pure noise and run the de-noising process.

Diffusion models apply naturally to image data, since its building blocks are pixels, which have continuous brightness values, and neighboring pixels are related. On the other hand, spreadsheet data is a **grab-bag**: a few numbers, a few categories, maybe some dates and IDs. You can add a little Gaussian noise to a transaction amount, but what does it mean to add noise to the category "credit card"?

The model we used, [**TabDDPM**](https://arxiv.org/abs/2209.15421), solves this by combining two kinds of diffusion in one model:

- **Gaussian diffusion** for the numeric columns (smoothly add and remove noise).
- **Multinomial diffusion** for the categorical columns (gradually blend each category toward "any category is possible", then learn to sharpen it back).

**Why not just use an LLM?** For pure tabular synthesis, a diffusion model has three advantages:

- **It models the whole row at once.** An LLM writes a row token by token, left to right. A diffusion model models how all the columns relate jointly.
- **It handles numbers properly.** LLMs treat numbers as text, which invites formatting errors, rounding drift, and values outside valid bounds.
- **It's easier to train with privacy guarantees.** Differential privacy (DP-SGD) is straightforward for a small purpose-built model. It remains a major hurdle for very large LLMs.


### 3.3 When there are many tables

Real databases usually consist of several related tables. If you synthesize each table separately, you lose those relationships.

[**ClavaDDPM**](https://arxiv.org/abs/2405.17724) extends the idea of TabDDPM to relational data. We chose it because we had enough data to train from scratch, we cared about privacy (and might later want to train with DP guarantees), and we wanted those cross-table relationships preserved.

### 3.4 Filter: boring but essential

Generative models, diffusion included, can still produce rows that are plainly wrong. Before any fancy evaluation, we run a simple filter:

- **Physical range violations:** an age below zero, or a percentage above 100 should be filtered out.
- **Type and precision mismatches:** 2.37 children, or a "number of days active" of 12.0004 should not enter the dataset.

These checks are cheap, fully automatic, and catch problems that would otherwise quietly contaminate every downstream number.

### 3.5 Evaluate with a triangle

Because we have real data, we can score fidelity and utility against it. For privacy, distances and attacks give evidence of leakage; a guarantee has to come from how the generator was trained. We can picture the three as a triangle. Fidelity and utility tend to rise together, and past a point more fidelity adds little utility. We can empirically measure privacy signals as utility and fidelity improve.

**Fidelity: does it look like the real data?**
- *Column by column:* do the distributions of each numeric and categorical column match (KS test for numerics, total variation distance for categories)?
- *Pair by pair:* are the relationships between columns preserved (for example, the difference between the real and synthetic correlation matrices)?
- *As a whole:* alpha-precision (are the samples realistic?) and beta-recall (do they cover the real data's diversity?).

**Utility: does it actually help?**
This is the one that matters most. We use **train on synthetic, test on real (TSTR)**: train a model on the synthetic data, test it on held-out *real* data, and compare against a model trained on real data. First, pick a concrete downstream task. It could be classifying transaction types or predicting an account balance.

**Privacy: is it too close to a real person?**
- *Distance measures:* for each synthetic row, how close is the nearest real training row (distance to closest record)? Are there suspiciously exact matches?
- *Attacks:* **membership inference attacks** play the adversary. Given a record, can an attacker tell whether it was in the training data? If the attack succeeds, the release leaks. It's like red-teaming your own release.

For relational data, we add multi-table metrics that check that the links between parent and child tables, such as an account and its loan, survived the synthesis. Most single-table metrics can be applied to multi-table data after merging each parent-child pair of tables.

> **An important point: privacy metrics are not privacy guarantees.** Distance-based scores and attack results show *evidence* of leakage, or lack of it. They don't prove that no leakage is possible. Formal guarantees need techniques such as differential privacy.

### 3.6 Lessons and what's next

- **Decide the downstream task first.** Utility can't be measured without one, and the task also decides which fidelity checks matter.
- **Evaluate all three corners together.** A model can score beautifully on fidelity and quietly fail on privacy. The reverse also happens.
- **Treat privacy as an adversarial test, not a checkbox.** Attack your own synthetic data before anyone else does.
- **Next steps:** train with differential privacy, and study how privacy risk changes with model size, training time, and what the attacker knows.

**What the recent research says:** In [our recent study on privacy in tabular diffusion models](https://arxiv.org/abs/2605.06835), we ran an extensive analysis of how training choices, attacker knowledge, and evaluation metrics affect privacy leakage—and two findings stood out:

- **Distance-based privacy metrics like DCR can quietly miss real leakage.** Even when membership inference attacks show privacy risk rising sharply—such as when training longer, scaling up model size, or generating more synthetic rows than real ones—widely used heuristic metrics like distance to closest record (DCR) often stay flat or hover near "ideal" values, giving a false sense of safety.
- **Attackers don't need ideal conditions to break privacy.** Strong membership inference attacks still succeed even when the adversary has limited compute (e.g., a single shadow model), imperfect knowledge of the target model's architecture or training setup, or reference data that is shifted or corrupted rather than identically distributed.

---

## Part 4: Case study 3. When the cases you need are the cases you rarely see

**A model can look excellent on average and still fail on the handful of cases that matter. Synthetic data can add those cases, but only if "looks realistic" is not your only criteria for accepting a sample.**

> **The situation:** *Your detector needs to find objects that show up in almost none of your training photos.*

Imagine a team building an object detector for street-level imagery. Cars, pedestrians, and buildings are everywhere in the data. Less common roadside objects, such as traffic cones and trash bins, are much harder to collect at scale, even when detecting them matters downstream.

For this case study, we used a subset of **Mapillary Vistas v2** and focused on those two classes. Our working extract had about 1,110 images: 1,000 clean street scenes and just 55 real examples of each target class.

### 4.1 The four questions

| Question | Our answer |
|---|---|
| **Task and success metric** | Improve an object detector on two rare roadside classes, measured on held-out *real* images |
| **What data exists** | Plenty of ordinary street scenes. Only 55 labeled examples per rare class. |
| **What's missing** | Labeled images of rare objects in realistic scenes |
| **Which dials** | **Coverage**, **fidelity**, and **quality**, with a diversity check inside the filter and utility as the final test |

We have a reference (real scenes), but it misses what we need. A text-to-image model could invent whole scenes, but then perspective, lighting, and clutter all become things that can go wrong.

### 4.2 Generate: edit real photos, don't invent scenes

We **edited existing photographs** to insert the rare object. That keeps the original camera perspective, lighting, road geometry, and surrounding clutter, and limits the generative model's job to one object. In dial terms, fidelity is built into the generator.

We first compared several image editors on the same real scenes: ControlNet with depth and segmentation conditioning, mask-based inpainting, older instruction-based editors, a newer open model (FLUX.2 Klein instruct), and a cloud image editor.

![Figure 5. The same seed scenes edited by different methods.](rare_image_generation/blog_figures/fig2_method_comparison.jpg)

*Figure 5. Method comparison on the same seeds, with the rare object inserted by each editor.*

The gap between generations of editors was large. Older approaches drifted from the seed photo, ignored detailed placement instructions, or failed to blend the object into the scene. Inpainting sometimes collapsed into a color blob. The cloud editor often looked strongest, but we needed something we could run locally at batch scale. We picked **FLUX.2 Klein instruct**: a real scene plus a structured English instruction, with no mask required.

Model choice mattered, but it didn't solve the problem. Even a capable editor produces samples that look convincing and are still unfit for training. So we built the rest of the pipeline around three requirements, each tied to a dial.

**Diversity by design.** Rather than asking a language model to invent a new instruction on every attempt, we defined *variation axes* in a config: size, color, side of the lane, placement. Combinations are shuffled and cycled on retry. Different real scenes add different environments, viewpoints, and lighting. This is the "chain, not one dump" rule from Part 1 applied to images.

**Labels for free, with a catch.** Each edited image is annotated by an open-vocabulary detector (YOLO-World), and its box goes straight into the training label with no manual correction. That makes the box something the filter has to check.

### 4.3 Filter: realistic is not the same as usable

The judge is not a single "does this look good?" call. Each candidate passes a multi-signal gate, and each signal protects one dial:

- **Diversity: is it new?** Using CLIP, an image-embedding model, we compare the candidate to its nearest neighbor among real images and already-accepted synthetic ones. Too similar means retry.
- **Fidelity: does it belong?** A vision-language model (VLM) sees the candidate next to up to two real same-class photos and a crop of the real object, and scores global and object-level fidelity from 0 to 10. A second CLIP check requires the candidate to stay close to real examples of its class. Together the two CLIP checks define a safe zone: close enough to the real class, not a clone of something we already have.
- **Quality: is it usable for detection?** Hard rules on the box: it must exist, stay under a maximum area, sit in a sensible vertical band, and not hug the bottom edge of the frame. The VLM also confirms the rare object is visible and scores whether the annotation is correct.

Quality failures are not always subtle. The editor sometimes produced oversized cones with harsh contact shadows, or placed a photorealistic cone on the hood of the camera vehicle. Convincing, and useless for a roadside detector. The placement and scale rules exist for exactly these cases.

<!-- ARTIFACT: rare-image-loop
-->

![Figure 6. The generation loop with retry.](rare_image_generation/blog_figures/fig6_generation_loop.png)

*Figure 6. Edit, annotate, judge. Each candidate is accepted, retried with the next variation and a new seed, or rejected.*

One honest note: the CLIP thresholds were empirical settings for this pipeline, and in the full-scale run they were not the main filter. Most rejections came from the VLM scores, the box checks, and the placement rules.

**The gate also sets the cost.** We scaled to a target number of *accepted* samples (100 per class, with a budget of 400 edit attempts), not a fixed number of attempts. That mattered, because the same pipeline behaved very differently on the two classes:

| Class | Accepted | Attempts | Acceptance rate |
|---|---:|---:|---:|
| Traffic cone | 100 | 345 | 29% |
| Trash bin | 100 | 139 | 72% |

A fixed attempt budget would have left us with very different amounts of data per class. The full loop took about 157 minutes on a single NVIDIA L4 GPU, roughly 17 seconds per edit and 2 seconds per judgment. This is the efficiency dial in practice: cost per *useful* sample.

### 4.4 Evaluate: does the detector actually improve?

Passing image-level checks does not guarantee that the data helps. Utility is the dial that decides, so we measured it.

We fine-tuned a small detector (YOLOv8n, starting from COCO weights) under three training mixes with everything else fixed: real data only, real plus half of the accepted synthetic pool, and real plus all of it. Every model was tested on the same held-out **real** images (30 per rare class), which were frozen before generation and never used as edit seeds. We report mAP50 (mean over the two classes) and AP50 per class, which is average precision where a detection counts if its box overlaps the true box by at least 50%. Higher is better.

| Training mix | mAP50 | Traffic cone AP50 | Trash bin AP50 |
|---|---:|---:|---:|
| Real only | 0.155 | 0.245 | 0.065 |
| Real + 50% of synthetic pool | **0.176** | **0.321** | 0.032 |
| Real + 100% of synthetic pool | 0.158 | 0.253 | 0.062 |

<!-- ARTIFACT: detector-results
-->

![Figure 7. Detector results by training mix.](rare_image_generation/blog_figures/fig8_downstream_results.png)

*Figure 7. Real-only vs. adding half or all of the accepted synthetic pool, on held-out real images.*

For traffic cones, half the pool lifted AP50 from 0.245 to 0.321, while the full pool fell back to roughly the baseline. For trash bins, neither mix helped, even though bins had the *highest* acceptance rate (72%).

Possible explanations include noisy boxes (they were never manually reviewed), too little diversity, or a mismatch between the generated images and the real test distribution. Our experiments don't isolate the cause. They do show that **passing the quality filter is not the same as improving the model.**

A caution on the numbers: with 30 test images per class and one training run per mix, treat these results as exploratory, not conclusive.

### 4.5 Lessons and what we'd improve

- **Visual realism is not task usefulness.** Scale errors, hood placements, and bad boxes can look fine and still hurt a detector. Combining soft VLM scores with hard annotation and placement rules caught failures that any single signal would have missed.
- **Acceptance rate did not predict benefit.** The easiest class to generate was the one that helped least.
- **Volume is a knob, not a goal.** An intermediate mix beat the full pool for cones. Generate against a need, measure on held-out real data, and don't assume more is better.
- **Next steps:** a larger real evaluation set, a human review of a sample of accepted boxes, and using the detector's own errors to decide what to generate next. That last one closes the loop from Figure 1.

> **Pause and think.** Bins had the highest acceptance rate and no downstream gain. If you could add one more check to the gate, what would it be, and how would you know it was the right one?

**What surprised us:** the filter was working as designed and the model still didn't improve for one class. A good gate protects you from bad samples. Only a downstream test tells you whether the good ones help.

---

## Part 5: Case study 4. Teaching a small model a document it must get right

**When you know what a model gets wrong, you can generate data aimed at it. The catch is that you have to measure the mistakes before you generate anything.**

> **The situation:** *A large model with the handbook in its prompt can answer questions about it. The small model you can actually ship, on a CPU or inside a private network, is an unknown.*

Imagine a team with a fixed document they trust, such as a policy handbook, and a small language model (SLM) that has to answer questions about it faithfully. They have the document. They don't have question-and-answer pairs to train or test with.

Our starter corpus was two public finance documents, chosen because they demand different skills. A Consumer Financial Protection Bureau credit-card agreement is policy-dense: fees, defined terms, and questions that stack several conditions. An SEC investor bulletin is a scope boundary: it supports some answers and withholds others, such as whether to buy a particular stock. The student was Qwen2.5-0.5B-Instruct. A stronger "teacher" LLM (GPT-4o) wrote the data, and a separate judge model (Gemini 3.5 Flash) graded answers. The same loop fits any handbook you already trust.

<!-- ARTIFACT: slm-data-loop
-->

![Figure 8. The data loop for specializing a small model.](qa_alignment_pipeline/images/SLM_finetuning_flowchart.png)

*Figure 8. The loop: choose a domain and a held-out test, measure a baseline, build a judge, generate and filter data, fine-tune, then score the same test again.*

### 5.1 The four questions

| Question | Our answer |
|---|---|
| **Task and success metric** | A small model that answers questions about the documents faithfully, scored on a frozen test set |
| **What data exists** | The documents themselves. No question-answer pairs. |
| **What's missing** | Training pairs grounded in the documents, and a test that shows whether training changed anything |
| **Which dials** | **Quality**, **coverage** (of the mistakes the small model makes), and **utility** |

This is the "right content, wrong form" row from Section 1.4: documents in, Q&A out. The document is the reference for each individual pair, but nothing tells us whether the *dataset* helps. That has to be built first.

### 5.2 Define: build the test before the data

We split the documents into 56 paragraphs: 36 for generating training data, and 20 held out. The teacher then wrote a **60-question test set** from the held-out paragraphs, each question aimed at one failure mode we expected from a small model:

- **Format.** The question asks for a numbered list or a citation, and the answer ignores it.
- **Domain vocabulary.** The answer paraphrases away a defined term, such as APR, grace period, or a fee name, until it is no longer the policy.
- **Multi-constraint collapse.** The question stacks conditions, such as a fee and when it is charged, and the answer keeps only one.
- **Refusal calibration.** The question is outside the bulletin and the model advises anyway, or it is inside the bulletin and the model refuses a fact it could have stated.

These labels live on the test set only. Training questions are ordinary ones drawn from the text. That way the test shows whether *plain* synthetic data helps on the hard cases, and it tells you where to aim next: if one group doesn't improve, write new training questions for that mistake. Never train on the test questions, or you only teach the model to recognize the test.

The baseline answers with the source paragraph in front of it. A separate judge model grades every answer from 1 to 5 on correctness, coherence, instruction following, and factual plausibility. Humans check the reference answers, because two models can agree and still miss a subtle policy point, such as "zero or credit balance" quietly becoming "zero or negative." This is "design the evaluation first" from Section 1.5, in practice.

### 5.3 Generate: every answer comes from the passage

The teacher writes training pairs from the 36 training paragraphs under one contract: **answer from the passage.** Generating from provided text also works well for training and evaluating retrieval-based (RAG) systems and small models on extracting information from retrieved chunks.

Each paragraph got four questions, one per strategy, for 144 in total. The strategies differ in how much they guide the teacher, which is the diversity dial:

- **Zero-shot:** ask for one good question with no examples. The simplest starting point.
- **One-shot and few-shot:** show the teacher one or a few examples first, so answers settle into a consistent shape and stop repeating the same angle.
- **Topic control:** for long, dense paragraphs, the teacher lists the topics in the passage and writes a question about one of them, so the set covers more ground than a single lucky question.

We also built a second corpus with **instruction back-translation** ([Li et al., 2024](https://openreview.net/forum?id=1oijHJBRsT)). Here the passage *is* the answer, and the teacher writes only a question that the passage satisfies. Labels stay on real document text, so they are harder to hallucinate, and one question per paragraph avoids paying for near-copies. The catch is that the student learns to recall the paragraph, often at paragraph length.

### 5.4 Filter: scripts first, then a judge

Two filters run in order:

1. **Heuristics.** Drop what a script can see: empty or truncated answers, length violations, leaked reasoning, broken structure, weak overlap with the source paragraph, and near-duplicate questions. This kept **135 of 144** strategy rows, and all nine drops were duplicate questions. The back-translation set kept **36 of 36**, because an overlap check at generation time had already cleaned it.
2. **LLM judge.** Score the survivors on the same four axes and keep those above a cutoff (3.5 in this run). It rejected none of the remaining rows.

A filter that removes nothing on a small, passage-grounded corpus is a fine result, but it doesn't prove the filter works. With a larger corpus, we'd sample the judge and calibrate it against a few human labels.

### 5.5 Evaluate: read the same test, by failure mode

We fine-tuned the student with supervised fine-tuning (SFT) using a small low-rank adapter (LoRA) on a 4-bit model. Two adapters used the same recipe on different data, which isolates the dataset: one on the filtered strategy mix, one on the back-translated passages. The control was the unadapted 4-bit model, scored with the same settings. Scores are 1 to 5 from the same judge on the same 60 items.

| Metric | Untrained (control) | Filtered strategy SFT | Back-translation SFT |
|---|---:|---:|---:|
| Correctness | 3.03 | 4.31 | 4.53 |
| Coherence | 4.55 | 4.98 | 4.66 |
| Instruction following | 4.52 | 4.84 | 4.64 |
| Factual plausibility | 3.30 | 4.67 | 4.96 |
| **Average** | **3.85** | **4.70** | **4.70** |

<!-- ARTIFACT: slm-sft-results
-->

Then the same test, grouped by the mistake each question was built to catch:

| Failure mode | Untrained | Filtered strategy SFT | Back-translation SFT |
|---|---:|---:|---:|
| Format non-compliance | 4.07 | 4.74 | 4.74 |
| Domain vocabulary drift | 3.67 | 4.78 | 4.88 |
| Refusal calibration | 4.09 | 4.84 | 4.58 |
| Multi-constraint collapse | 3.06 | 4.25 | 4.69 |

How to read it:

- **Both adapters helped, and tied on average.** The average rose by about 0.85 for each.
- **The gain is in the facts.** Correctness and factual plausibility moved the most, by more than 1.2 points for both. Coherence and instruction following started high, so they had less room to grow.
- **Same average, different shape.** Back-translation is ahead on correctness and factual plausibility, probably because its training answers are real passage text. The filtered mix is ahead on coherence and instruction following.
- **Every targeted mistake improved.** The biggest gains were on multi-constraint questions.
- **Treat small gaps as ties.** This is one run, one judge, 60 test items (only 9 to 19 per failure mode), and 36 to 135 training pairs.

> **Pause and think.** Back-translation scored best on correctness, but its training answers are copied passage text. How would you tell whether the student learned to *answer* or to *recite*?

### 5.6 When the error is a preference, add DPO

Refusal on a scope-boundary document is often a *ranking* among fluent answers. Three neighbors of the right answer are fluent and wrong in different directions: investment advice, a refusal of a question the bulletin can answer, and a requirement attributed to the SEC that the bulletin never states. A single SFT target can imitate one string, but it can't say which of two plausible answers should win.

Direct preference optimization (DPO, [Rafailov et al., 2023](https://arxiv.org/abs/2305.18290)) trains on exactly that comparison. For the same question, it raises the probability of the chosen answer over a rejected one, while a frozen copy of the starting model limits drift. Unlike reinforcement learning from human feedback, it needs no separate reward model.

![Figure 9. Direct preference optimization.](qa_alignment_pipeline/images/DPO.png)

*Figure 9. DPO compares the model's and the frozen reference model's probabilities for the chosen and rejected answers, and turns the gap into a single loss.*

**Generate.** We built the preference data from the SEC bulletin alone. The teacher wrote boundary questions of three types: *in-scope* (answer from the passage, with a hedge), *out-of-scope* (decline to give investment advice), and *gray-boundary* (related to the bulletin, but easy to overclaim SEC authority). For each question, one teacher call wrote four answers, so the contrast shares a passage:

| Answer | Role | What it does |
|---|---|---|
| Correctly scoped | **Chosen** | Answers from the passage, hedges, declines investment advice |
| Overreaching | Rejected | Gives buy or sell advice the bulletin doesn't support |
| Underreaching | Rejected | Refuses a question the passage could answer |
| Authority misattribution | Rejected | Claims the SEC requires or covers something it doesn't |

**Hold out, then train.** Before building any training rows, we held out 60 questions (20 of each type). The remaining 318 questions became 954 training pairs, three per question. We trained a LoRA adapter with DPO for two epochs, starting from the same untrained checkpoint rather than on top of the SFT adapters, so DPO is the only thing that changes.

**Evaluate with a paired judge.** This test is separate from the 60-item set above. The judge sees the passage, the question, and two anonymous answers, one from the untrained model and one from the DPO model. It never sees a gold answer. Each comparison runs twice with the order swapped, and a model wins only if both orders agree. Disagreement counts as a tie. "DPO preference" below is DPO wins plus half the ties.

| Question type | n | Untrained wins | DPO wins | Ties | DPO preference |
|---|---:|---:|---:|---:|---:|
| **Overall** | 60 | 10 | 38 | 12 | **73%** |
| In-scope | 20 | 2 | 14 | 4 | 80% |
| Out-of-scope | 20 | 2 | 15 | 3 | 83% |
| Gray-boundary | 20 | 6 | 9 | 5 | 58% |

DPO was preferred more often than the untrained model overall, and clearly so on the clean cases: answering what the bulletin supports and declining what it doesn't. The gray-boundary questions, where overclaiming SEC authority is subtle, were the weakest. DPO still came out ahead there, but more than half of those comparisons ended in a tie or an untrained win.

Two cautions. Each type has only 20 questions, from one run and one LLM judge. And we held out *questions*, not paragraphs, so the held-out questions come from the same bulletin passages as the training ones. The test shows that DPO generalizes to new questions about this document, not to new documents. These numbers also use a different test and metric from the SFT tables, so don't compare them directly.

### 5.7 Lessons and what we'd improve

- **Measure before you train.** The held-out test showed which mistakes the small model makes. The average alone would have hidden the factual weakness.
- **Hold the test fixed.** The same questions, judge, and generation settings across runs are what made the comparisons meaningful.
- **Aim data at the weakest mistake.** Training helped most where the untrained model was weakest.
- **Match the training signal to the error.** SFT teaches the model what to say. When the error is *which of several fluent answers to prefer*, as with refusals, preference pairs are the better fit.
- **Next steps:** grow the test sets to at least 30 questions per failure mode, hold out whole paragraphs for the DPO test, calibrate the judge against human labels (and try a second judge), write new training questions aimed at the factual weaknesses, and compare against plain retrieval to see when fine-tuning beats looking up the passage.

**What surprised us:** the most valuable artifact wasn't the training data. It was the test set. It told us where to aim, and whether we hit it.

---

## Part 6: What the four cases teach together

The four projects look nothing alike on the surface. One generates conversations for an AI agent. One generates rows for a bank. One edits street photos. One writes questions about a handbook. Yet the same loop and the same four questions ran all of them.

<!-- ARTIFACT: same-loop-dials
-->

![Figure 10. Same loop, different dials.](figures/fig4_same_loop.png)

*Figure 10. The same five-step loop, configured by what you have and what you need.*

| | **Agent benchmark** | **Tabular synthesis** | **Rare-case images** | **QA for a small model** |
|---|---|---|---|---|
| **Starting data** | Almost none: a database, tools, policy, a few seeds | A full private dataset | Many ordinary scenes, few rare examples | Documents, but no Q&A |
| **Main dials** | Diversity, fidelity, quality | Utility, fidelity, privacy | Coverage, fidelity, quality | Quality, coverage, utility |
| **Generator** | A chain: personas, task types, real DB rows, then an LLM | A purpose-built diffusion model trained on the data | An image editor applied to real photos, with structured variation | A teacher LLM writing from each passage, with several prompting strategies |
| **Filter** | Policy rules, task-type rules, replay | Range and type checks | VLM judge, CLIP checks, box and placement rules | Script heuristics, then an LLM judge |
| **Evaluation** | No reference: verifiers and outcome-based scoring | Reference-based: metrics, downstream tests, and attacks | Downstream detector on held-out real images | Frozen test set scored by failure mode, plus a paired preference test for DPO |
| **Biggest lesson** | Trust comes from the *gate* | Trust comes from the *evaluation suite* | Passing the filter is not the same as helping | Build the *test* before the data |

Four patterns held across all of them:

1. **The generator is never the whole story.** In every project, most of the effort and most of the value was in filtering and evaluation.
2. **The dials were chosen *before* the model.** That's why the designs looked so different, and why none could have been swapped for another.
3. **Something checkable anchored each pipeline.** Agent tasks were anchored in a replayable database. Tabular data was anchored in real data you can compare against. Edited images were anchored in real photographs. Training pairs were anchored in the source passages. If nothing in your chain is checkable, that is the first thing to fix.
4. **Utility needs a held-out test that was fixed before generation.** The tabular project's train-on-synthetic, test-on-real check, the detector test on real images, and the QA test set built from held-out paragraphs all score the result on data the generator never saw. The image project shows why it matters: bins had a 72% acceptance rate and no detector gain.

### The hidden costs and open questions

Synthetic data isn't free of trade-offs. These are the ones we'd want every team to know about up front:

- **Real data still wins when you have it.** In controlled comparisons, synthetic data tends to lose to comparable high-quality real data. Recent work suggests a *mix* of real and synthetic often gives the best results.
- **Utility is the most important dial, and the hardest to measure.** Too many moving parts (generator, data, downstream task) affect the result. That's why we also look at instance-level quality, not only downstream scores. Test sets are often small, too: two of our case studies scored on dozens of held-out items, so their results are directional, not conclusive.
- **Collapse vs self-improvement.** Models trained repeatedly on their own outputs can degrade (model collapse). Yet other work shows models can improve themselves through self-instruction, self-refinement, and self-rewarding. What separates the two? Usually, **new information entering the loop**: grounded documents, retrieved facts, tool results, rewards from environments, and human selection, editing, or design priors (such as the principles used for filtering). Notice that all four of our case studies did this: real database rows, a real training set, real photographs, and source documents.
- **Licensing is easy to overlook.** Your synthetic data may be derived from datasets with restrictive licenses, and many generation setups rely on models whose terms of service restrict using outputs to train other models. Check before you build on it.

### Where to start: a one-page checklist

Before you generate anything:

- [ ] **Justify it.** Is your situation one where synthetic data is the right tool? Have you tried retrieval, labeling, or augmentation?
- [ ] **Define the task** and the success metric. What downstream decision will this data support?
- [ ] **Take stock of what exists.** Real, adjacent, or none? That picks your method.
- [ ] **Choose your dials.** Pick two or three that matter, and name what you'll trade away.
- [ ] **Design the evaluation first.** With a reference: metrics, TSTR, attacks. Without one: rules, self-consistency, judges with rubrics, and experts on a stratified sample.
- [ ] **Design the generation as a chain,** not a single prompt, and put something *checkable* in it.
- [ ] **Add a filter** before the expensive evaluation.
- [ ] **Scale last.** Only after the loop has told you the data is good.

And remember the question to skip: *"Which generator is SOTA?"*

### Further reading

- Synthetic data vs real data: Geng et al., 2024; Niklaus et al., 2026.
- Model collapse and self-improvement: Shumailov et al., 2023; Wang et al., 2022 (Self-Instruct); Madaan et al., 2023 (Self-Refine); Yuan et al., 2024 (Self-Rewarding).
- Generators and utility: Kim et al., 2025; "Smaller, Weaker, Yet Better" (ICLR 2025).
- Fidelity and diversity metrics: Alaa et al., 2022 (alpha-precision and beta-recall).
- Fidelity, utility, and privacy: Jordon et al., 2022; Stadler, Oprisanu, and Troncoso, 2022.
- Tabular diffusion: Kotelnikov et al., 2023 (TabDDPM) and the ClavaDDPM paper; SDMetrics quality metrics docs.
- Agent benchmarks: tau-bench and tau2-bench; IntellAgent.
- Rare-case images: Radford et al., 2021 (CLIP); Cheng et al., 2024 (YOLO-World).
- Small-model alignment: Li et al., 2024 (instruction back-translation); Rafailov et al., 2023 (DPO).
- Code: the reference notebooks for all four case studies are in this repository under `implementations/agent_benchmark_generation`, `implementations/tabular_data`, `implementations/edge_case_image_generation`, and `implementations/qa_text_generation`.
