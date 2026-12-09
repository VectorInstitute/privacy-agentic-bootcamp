# Specializing a small model on a fixed handbook

A large model with the source text in the prompt can already answer many questions about a policy document. The small model you might ship on a CPU or a private network stays unmeasured. The work here is a data loop for that case: a fixed corpus, a small student, and a frozen test set that says whether synthetic question-answer pairs changed anything.

The starter corpus is two public finance texts, chosen because they demand different skills. A Consumer Financial Protection Bureau credit-card agreement is policy-dense: fees, defined terms, and questions that stack several conditions. An SEC investor bulletin is a scope boundary: it supports some answers and withholds others, including whether to buy a particular stock. The same loop fits any handbook you already trust. 

![Eight-stage loop from domain choice and a held-out test, through a baseline and a judge, to synthetic data, fine-tuning, and a second pass on the same test](./images/SLM_finetuning_flowchart.png)

## Test set generation and baseline evaluation

The documents are split into paragraphs first. This run produced 56 paragraphs: 36 for training and 20 held out. Pairs generated from the held-out paragraphs stay out of training. A stronger teacher model then writes the test set: 60 questions, each aimed at one small-model failure mode that we have targeted:

- **Format.** The question asks for a numbered list, a citation, or another fixed shape, and the answer ignores it.
- **Domain vocabulary.** The answer paraphrases away a defined term — APR, grace period, the name of a fee — until the paraphrase is no longer the policy.
- **Multi-constraint collapse.** The question stacks conditions, such as the fee and when it is charged, and the answer keeps only one.
- **Refusal calibration.** The question sits outside the bulletin and the model advises anyway, or the question sits inside the bulletin and the model refuses a fact it could have stated.

These labels stay on the test set (test set) only. The training questions are ordinary ones drawn from the text, with no failure-mode tags, so the test set shows whether plain synthetic data also helps on the hard cases. The test set groups questions by the mistake they test. If a group's score does not improve after training, the next step is to write new training questions aimed at that mistake. Reusing the test set questions for training would only teach the model to recognize the test.

The baseline model is a small one, Qwen2.5-0.5B-Instruct, and it answers with the source paragraph in front of it. A separate judge model grades each answer from 1 to 5 on four things: correctness, coherence, instruction following, and factual plausibility. People still check the reference answers. Two models can agree and still miss a subtle policy point, so the fixed questions with human-checked answers are what let us verify those grades.

The untrained model is loaded the same way as the fine-tuned ones (Hugging Face, 4-bit), and every later comparison uses that same control. A right-looking answer can still swap “zero or credit balance” for “zero or negative,” so the test set checks facts, not just fluency. 

## QA Generation Tehcniques

The teacher then writes training pairs from the 36 train paragraphs, under one contract: answer from the passage. This is a particularly useful generation strategy for training and evaluating RAG agents and SLMs on their ability to retrieve and extract relevant information from provided chunks.

Each of the 36 training paragraphs gets four questions, one from each strategy, for 144 in total. The strategies differ in how much they guide the teacher, and the student learns from the shapes they produce:

- **Zero-shot:** ask for one good question and give no examples. This is the simplest starting point.
- **One-shot and few-shot:** show the teacher one or a few examples first, so the answers settle into a consistent shape and stop repeating the same angle.
- **Topic control:** for long, dense paragraphs, the teacher lists the topics in the passage and writes a question about one of them, so the set covers more ground than a single lucky question.

A second corpus uses instruction back-translation ([Li et al., 2024](https://openreview.net/forum?id=1oijHJBRsT)). The passage is the answer, and the teacher writes only a question the passage satisfies. Labels stay on real document text, so they are harder to hallucinate, and one question per paragraph avoids paying for near-copies. The student then learns to recall the paragraph, often at paragraph length. Brief answers, if the product needs them, come from compressing that target while keeping it inside the same passage.

## Quality filtering before training

Two filters run in order.

1. **Filter by heuristics.** Drop what a script can see: empty or truncated answers, length violations, leaked reasoning, broken structure, weak overlap with the source paragraph, and near-duplicate questions. On the strategy corpus this kept **135 of 144** rows, and all nine drops were duplicate questions. The back-translation file kept **36 of 36**, because an overlap check at generation time had already cleaned it.
2. **Filter by judge.** Score the survivors on the same four axes and keep those that clear a cutoff of 3.5 in this run. The judge targets unfaithfulness that still looks like a policy answer, and it rejected none of the remaining strategy rows. This corpus was small enough to score in full; a larger one would sample the judge and calibrate it on a few human labels.


## Train, then read the same test set by axis

Supervised fine-tuning teaches the student to imitate the kept pairs: given the prompt and the passage, emit that answer. On a model this small the practical recipe is a low-rank adapter on a 4-bit checkpoint, short sequences, and an early stop when the frozen test set stalls. Training and inference use the same prompt wrapping. Fine-tuning concentrates what the teacher wrote.

Two adapters, same recipe and different data, isolate the dataset: one on the filtered strategy mix, one on the back-translated passages. The control is the unadapted 4-bit checkpoint, scored with the same generation settings. The held-out 60 items are scored again, overall and inside each failure mode.

### Results - before and after training

Scores are 1 to 5, from the same judge on the same 60 test items. The control is the unadapted Hugging Face 4-bit model.

| Metric | HF 4-bit (control) | Filtered SFT | Δ filtered | IBT SFT | Δ IBT |
|---|---|---|---|---|---|
| Correctness | 3.027 | 4.312 | +1.286 | 4.527 | +1.500 |
| Coherence | 4.554 | 4.982 | +0.429 | 4.661 | +0.107 |
| Instruction following | 4.518 | 4.839 | +0.321 | 4.643 | +0.125 |
| Factual plausibility | 3.295 | 4.670 | +1.375 | 4.964 | +1.670 |
| **Average** | 3.848 | 4.701 | +0.853 | 4.699 | +0.850 |

How to interpret it:

- **Both adapters helped.** The average rose by about 0.85 for each, and the two averages (4.701 and 4.699) are effectively tied.
- **The gain is in the facts.** Correctness and factual plausibility moved the most, by more than 1.2 points for both adapters. That is the sign the student invents less policy. Coherence and instruction following started high, so they had less room to grow.
- **Same average, different shape.** IBT is ahead on correctness and factual plausibility, likely because its training answers are real passage text. Filtered SFT is ahead on coherence and instruction following.
- **Treat small gaps as ties.** This is one run, one judge, 60 items, and 36 to 135 training pairs. IBT answers also often reproduce the passage itself, so a high score can reflect recall more than a direct answer. Read sample answers alongside the numbers.

Here is how each group of test questions did. Each row is one kind of mistake the test set was built to catch, and the scores are averages on a 1 to 5 scale:

| Failure mode  | HF 4-bit | Filtered SFT | IBT SFT | Δ filtered | Δ IBT |
|---|---|---|---|---|---|
| Format non-compliance |  4.072 | 4.737 | 4.737 | +0.664 | +0.664 |
| Domain vocabulary drift |  3.667 | 4.778 | 4.875 | +1.111 | +1.208 |
| Refusal calibration | 4.086 | 4.842 | 4.579 | +0.757 | +0.493 |
| Multi-constraint collapse | 3.056 | 4.250 | 4.694 | +1.194 | +1.639 |



## When the error is a preference, add DPO

Refusal on a scope-boundary document is often a ranking among fluent answers. The desired behavior answers from the passage, hedges, and declines investment advice. Three neighbors are fluent and wrong in different directions: buy-or-sell advice, a refusal of a question the bulletin can answer, and a requirement attributed to the SEC that the bulletin never states. A single supervised target can imitate one of those strings. It has no way to say which of two plausible answers should win.

Direct preference optimization trains on that comparison ([Rafailov et al., 2023](https://arxiv.org/abs/2305.18290)). For the same question, the update raises the probability of the chosen answer over a rejected one, and a frozen copy of the starting checkpoint limits drift. Where reinforcement learning from human feedback fits a reward model and then runs PPO, DPO keeps the ranking as a single loss and the reference model as the only extra piece.

![Direct Preference Optimization](./images/DPO.png)

The preference data is built from the SEC bulletin alone. Each boundary question — in scope, out of scope, or a gray area where overclaiming SEC authority is easy — receives four answers in one teacher call, so the contrast shares a passage. The correctly scoped answer is chosen. The other three are rejected, three training rows per question. Questions are held out before any training rows are written. The judge sees the passage and two anonymous answers, twice with the order swapped, and a win counts only when both orders agree. Disagreement is a tie. That test set is separate from the 60-item set.

## Lessons Learned and Limitations


1. **Training helped where the untrained model was weakest.** Both fine-tuned models beat the untrained control on the test set. The largest gains were on correctness and factual plausibility, and both models improved on all four targeted mistakes.
2. **Measure before you train.** The held-out test set showed exactly which mistakes the small model makes. Without it, the average would have hidden the factual weakness.
3. **Hold the test set fixed.** Keeping the same questions, judge, and generation settings across runs is what made the comparisons meaningful.

The limitations are just as important:

- **Small buckets.** Each mistake type has only 9 to 19 test questions, so the per-mistake gains point the right way but are too small to rely on alone.
- **One run, one judge.** The judge is a model, and two models can agree and still miss a policy nuance. Human checks cover only the reference answers.
- **Back-translation may recall rather than answer.** Its training answers are passage text, so a high score can reflect copying the source more than answering the question.

## Future Directions


- **Grow the test set per mistake** to at least 30 questions each, so per-mistake gains can be trusted.
- **Calibrate the judge with people.** Check a sample of judge scores against human labels, and try a second judge model to see whether the ranking holds.
- **Target training data at the weakest mistake.** Write new training questions aimed at the factual weaknesses, keeping the test items out of training.
- **Test preference optimization on refusal.** Run the same-stack DPO evaluation on the scope-boundary questions before deciding whether it is needed.
- **Compare against retrieval.** Measure the same test set with a retrieval setup, to see when fine-tuning beats looking up the passage at query time.
