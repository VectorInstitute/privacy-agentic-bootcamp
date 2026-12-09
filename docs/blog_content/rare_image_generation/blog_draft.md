# Novelty, Fidelity, and Usability: Building a Synthetic Data Pipeline for Rare Cases

A practical exploration of modern image editing models, automated quality control, and the impact of synthetic data on computer vision.

## Contents

1. The Challenge of Rare Cases in Computer Vision
2. Exploring Modern Image Editing Models
3. Designing a Synthetic Data Generation Pipeline
   - Novelty
   - Fidelity
   - Usability
   - The Generation Loop
4. Scaling Synthetic Data Generation
5. Evaluating the Impact of Synthetic Data
   - Dataset and Experimental Setup
   - Performance Results
   - Analysis
6. Challenges, Limitations, and Lessons Learned
7. Conclusion and Future Directions

---

## 1. The Challenge of Rare Cases in Computer Vision

In street-level imagery, common objects such as cars, pedestrians, and buildings are easy to find in large numbers. Less common roadside objects, such as traffic cones and trash bins, can be much harder to collect at scale—even when detecting them matters for a downstream application.

We explored whether image editing models could help fill these gaps by inserting rare objects into existing street scenes. Using a subset of **Mapillary Vistas v2**, we built a Vector Institute synthetic-data bootcamp reference implementation focused on two classes: traffic cones and trash bins. The working extract contained approximately 1,110 images: 1,000 clean scene photographs and 55 real examples of each target class.

![Figure 1. Real Mapillary seed scenes used as edit inputs.](blog_figures/fig1_seed_scenes.jpg)

*Figure 1. Real Mapillary seed scenes used as edit inputs.*

Rather than generate entire scenes from text, we **edited existing photographs**. This preserved the original camera perspective, lighting, road geometry, and surrounding clutter, while limiting the generative model’s task to inserting a target object.

But producing a convincing image was only the first challenge. A synthetic object could look realistic and still be misplaced, incorrectly annotated, or unhelpful for training. We therefore built a pipeline to evaluate generated samples along three dimensions: **novelty, fidelity, and usability**.

## 2. Exploring Modern Image Editing Models

Before building the full pipeline, we compared several editors on the same real seed scenes:

- ControlNet with depth and segmentation conditioning
- Mask-based inpainting
- Older instruction-based and Stable Diffusion 1.5-style editors
- FLUX.2 Klein instruct
- A cloud image editor (Nano Banana 2 / Gemini image via the Vector proxy)

Some methods also relied on structure maps extracted from the seed photo. Depth and segmentation conditioned ControlNet and helped place inpaint masks; they were **not** sent to the judge later.

![Figure 2. Depth and segmentation maps extracted from a seed scene.](blog_figures/fig2b_structure_maps.jpg)

*Figure 2. Depth and segmentation maps extracted from a seed scene (conditioning for some editors, not judge inputs).*

The quality gap between generations of editors was substantial. Older approaches were not unusable, but they more often drifted from the seed photo, struggled with detailed placement instructions, or failed to integrate the inserted object into the scene. Inpaint could collapse into a colour blob; Klein sometimes overshot scale and shadow; the cloud editor often looked stronger visually—but production still needed a path we could run locally at batch scale.

![Figure 3. Method comparison across four anomalies on the same seeds.](blog_figures/fig2_method_comparison.jpg)

*Figure 3. Method comparison (ControlNet, inpaint, Klein, cloud editor) on the same seeds.*

We selected **FLUX.2 Klein instruct** as the production default: a real scene plus a structured English instruction, with no mask required on the default path. We evaluated **Nano Banana 2** as an alternative image editor, but did not use it in the production generation path. Separately, we used **Gemini 3 Flash Preview** (`gemini-3-flash-preview`) through the Vector proxy as the vision-language model that **judges** generated samples—not as an editor.

Model choice mattered, but it did not solve the synthetic-data problem. Even a capable editor can produce samples that look convincing and are still unsuitable for training. The rest of the pipeline was built around three requirements.

## 3. Designing a Synthetic Data Generation Pipeline

A useful synthetic dataset has to satisfy several requirements at once. We treated them as three complementary principles.

![Figure 4. Novelty, fidelity, and usability.](blog_figures/fig3_three_pillars.png)

*Figure 4. Three requirements for useful synthetic training images.*

### 3.1 Novelty

Generated samples should add information, not near-duplicates of what the dataset already contains.

**Variation in input scenes.** Different real photographs provided different environments, viewpoints, and lighting.

**Structured prompt variation.** Rather than asking a language model to invent a new instruction on every attempt, we defined variation axes in an anomaly configuration—attributes such as size, colour, side of the lane, and placement. Combinations were shuffled and cycled on retry.

We also used negative prompt text to discourage known failure modes (for example, placing a cone on the camera-car hood). These were prompt-level constraints, not a bank of negative reference images. The editors we tried did not respond reliably to negative conditioning, so negative reference images were not part of the implemented pipeline.

**Embedding-based novelty filtering.** Using CLIP (`openai/clip-vit-base-patch32`), each candidate was compared to the nearest neighbour in the combined set of real images and already-accepted synthetic images. Cosine similarity above **0.94** triggered a retry. These cutoffs are empirical settings for this workshop pipeline, not universal CLIP recommendations.

### 3.2 Fidelity

Novelty alone is not enough. Synthetic images should still belong to the real-world distribution they are meant to augment.

Editing real photographs was the first fidelity mechanism. We also attached **positive reference images** to the judge: up to two full real same-class photographs and one ground-truth crop of the rare object when labels were available. The VLM scored global and object-level fidelity against those references on a **0–10** scale. If either score fell below **5.5**, the sample was retried.

A second CLIP constraint required cosine similarity of at least **0.58** to the nearest real same-class image.

Together, the two CLIP thresholds define a conceptual safe zone. A candidate must remain sufficiently similar to real examples of its class while avoiding excessive similarity to images already in the dataset. **Because the two checks use different reference sets, the thresholds act as complementary constraints rather than boundaries on a single shared score.**

![Figure 5. CLIP constraints as complementary checks.](blog_figures/fig4_clip_safezone.png)

*Figure 5. Fidelity and novelty checks use different reference sets (empirical workshop thresholds).*

In the published full-scale run, those embedding thresholds were **not** the primary acceptance filters. Most practical filtering came from the VLM scores, bounding-box checks, and placement constraints.

### 3.3 Usability

For object detection, a realistic-looking object is not enough. It must be present, boxed, and placed in a way that matches the task.

We annotated generated images with **YOLO-World** (`yolov8s-worldv2`) using class-specific open-vocabulary queries. When a candidate passed the hard gates, that proposed box was written into the training label **directly**—there was no manual box correction pass. The VLM scored annotation correctness on a 0–10 scale; it did **not** rewrite coordinates.

Hard gates included:

- Require a target-class bounding box (batch path).
- Cap maximum box area.
- Constrain the vertical band of the box centre.
- Reject boxes whose bottom edge sits too close to the bottom of the frame—a common signature of “hood paste.”
- Confirm via the VLM that the intended rare object is visible (`edge_case_present`).

Usability failures are not always subtle. Klein sometimes produced oversized cones with harsh contact shadows, or placed a photorealistic cone on the hood of the camera vehicle—convincing, and useless for a roadside detector. Placement and scale gates exist for those cases.

### 3.4 The Generation Loop

The three principles were wired into a single loop:

1. **Edit** — Klein receives a real scene and a structured instruction from the variation axes.
2. **Annotate** — YOLO-World proposes a bounding box for the target class.
3. **Judge** — a multi-signal filter evaluates fidelity, novelty, annotation, and placement.
4. **Decide** — accept, retry with the next variation and a new seed, or reject.

![Figure 6. Generation loop with retry.](blog_figures/fig6_generation_loop.png)

*Figure 6. Edit → annotate → multi-signal judge → accept / retry / reject.*

The judge was not a single “does this look good?” call. **`gemini-3-flash-preview`** (via the Vector proxy) returned structured JSON scores—overall quality, global and object fidelity, annotation correctness, and whether the rare object was present—given the candidate and up to two full plus one crop positive references. Acceptance required an overall score of at least **7** and a present edge case; fidelity scores below **5.5** forced a retry. Soft scores sat alongside CLIP thresholds and hard box/placement checks.

| Role | Model / tool |
|---|---|
| Editor (production) | FLUX.2 Klein instruct |
| Editor (comparison only) | Nano Banana 2 / Gemini image |
| Annotator | YOLO-World `yolov8s-worldv2` |
| Judge VLM | `gemini-3-flash-preview` (0–10 JSON scores) |
| Embedding gates | CLIP ViT-B/32 (≥0.58 to real; ≤0.94 to real∪accepted) |
| Downstream detector | YOLOv8n (COCO → fine-tune) |

## 4. Scaling Synthetic Data Generation

We scaled to a target number of **accepted** samples rather than a fixed number of generation attempts: **100 accepted images per class**, with a safety budget of **400 edit attempts per class**.

The extract has about 1,000 scene photos; after the real holdout, clean train scenes feed a **pool of up to 300** seeds per class. Unused scenes were preferred; a scene was reused only if the pool ran out. The first round requested about 10% more fresh scenes than the acceptance target. Later rounds were sized from the observed acceptance rate, filling first with retries, then with new scenes.

In the published full-scale run, the pool never ran out. Traffic cones used **291** distinct scenes and trash bins **117**, with no reuse—not because the pools differed in size, but because the run **stops drawing new scenes once the accepted target is hit**, and bins reached 100 accepts much sooner.

![Figure 7. Class counts before vs after adding accepted synth.](blog_figures/fig5_class_balance.png)

*Figure 7. Train real (25 + 25 rare) vs real + 100 accepted synth per class. Detector training later caps empty scenes at 150.*

| Class | Target | Accepted | Attempts | Retries | Rejects | Acceptance rate |
|---|---:|---:|---:|---:|---:|---:|
| Traffic cone | 100 | 100 | 345 | 179 | 66 | 29.0% |
| Trash bin | 100 | 100 | 139 | 30 | 9 | 71.9% |
| **Total** | | **200** | **484** | **209** | **75** | **41.3%** |

![Figure 8. Attempts vs accepted yield by class.](blog_figures/fig7_acceptance_by_class.png)

*Figure 8. Same pipeline, very different generation cost per class.*

The difference also affected the cost of building each class’s synthetic pool. Reaching 100 accepted cone images required **345** attempts, compared with **139** for bins. A fixed generation budget would have produced very different dataset sizes across the two classes. Scaling around accepted samples rather than raw attempts was a response to that variation.

Wall-clock time for the full batch loop (edit, annotate, judge, including retries) was approximately **157 minutes** on a single NVIDIA L4—about **17 seconds per edit** and **2 seconds per judgement**.

## 5. Evaluating the Impact of Synthetic Data

Passing image-level checks does not guarantee that synthetic data helps a detector.

### 5.1 Dataset and Experimental Setup

We fine-tuned **YOLOv8n** from COCO-pretrained weights under three training mixes, with hyperparameters held fixed:

| Mix | Real train images | Synthetic added | Total train images |
|---|---:|---:|---:|
| Real only | 200 | 0 | 200 |
| Real + 50% of synth pool | 200 | 100 (50 per class) | 300 |
| Real + 100% of synth pool | 200 | 200 (100 per class) | 400 |

The 200 real train images are the rare-class train hold-ins (25 cones + 25 bins) plus **150** empty scene backgrounds (capped from a larger scene pool with seed 42). “50% of the synthetic pool” means the **first 50 usable accepted images per class in manifest order**, not a fresh random draw and not “synthetic is half of the combined set.”

Evaluation used the same held-out **real** test set: **30 images per rare class** (plus scene backgrounds; 150 images total), frozen before synthesis and never edited. Held-out test images were not used as edit seeds. We report mAP50 (mean over the two rare classes) and per-class AP50. Each mix was trained **once** (seed 42); with a small test set, treat differences as exploratory.

### 5.2 Performance Results

| Training configuration | mAP50 | Traffic cone AP50 | Trash bin AP50 |
|---|---:|---:|---:|
| Real only | 0.155 | 0.245 | 0.065 |
| Real + 50% of synthetic pool | **0.176** | **0.321** | 0.032 |
| Real + 100% of synthetic pool | 0.158 | 0.253 | 0.062 |

![Figure 9. Downstream mix comparison on held-out real test.](blog_figures/fig8_downstream_results.png)

*Figure 9. Real-only vs +50% vs +100% of the accepted synthetic pool (held-out real test).*

For traffic cones, adding half of the accepted synthetic pool increased AP50 from 0.245 to 0.321. Adding the full pool reduced it to 0.253, close to the real-only baseline. For trash bins, neither synthetic-data configuration produced an improvement.

Qualitatively, some held-out scenes gain a detection only after synth is added; many others look unchanged across mixes—consistent with a modest, class-specific effect rather than a uniform lift.

![Figure 10. Qualitative examples on held-out real images.](blog_figures/fig9_detector_gallery.jpg)

*Figure 10. Same real test images under real-only, +50% synth, and +100% synth checkpoints (three illustrative scenes).*

### 5.3 Analysis

These results suggest that the **composition** of a synthetic dataset can matter as much as its size. However, with only 30 real test images per class and a single training run per mix, the results should be treated as exploratory rather than conclusive.

For bins, a high generation acceptance rate (72%) did not translate into detector gains. Possible explanations include annotation noise (open-vocab boxes were not manually reviewed), insufficient diversity, or a mismatch between generated examples and the real test distribution. Image-level filters may also miss properties the detector needs. The experiments do not isolate the cause; they do show that **passing the quality filter is not the same as improving the model**.

## 6. Challenges, Limitations, and Lessons Learned

Three broader lessons:

1. **Visual realism is not task usefulness.** Scale errors, hood-paste placements, and bad boxes can look fine and still hurt a detector. Multi-signal filtering—VLM scores plus hard annotation and placement gates—caught failure modes that any one signal would miss.
2. **Class-dependent pipelines are the rule, not the exception.** The same loop yielded 29% acceptance for cones and 72% for bins, and downstream gains appeared for only one class. Acceptance rate did not predict detector benefit.
3. **Synthetic volume is a knob, not a goal.** An intermediate mix beat the full pool for cones. Generate against a need, measure on held-out real data, and do not assume monotonic improvement.

Limitations worth stating clearly:

- Held-out test set: **30 real images per rare class**; single train per mix.
- CLIP thresholds are empirical proxies; they were not the primary filter in the published run.
- No negative reference images; no human review of accepted boxes.
- Full-loop cost ≈ **157 min** on 1×L4 for 484 attempts; low-acceptance classes dominate wall-clock.

## 7. Conclusion and Future Directions

This work explored a practical approach to augmenting rare object classes in street-level imagery: editing existing photographs with modern image editors, then filtering the results through automated annotation and quality checks.

The experiments also show why generation quality cannot be judged in isolation. Although the pipeline produced 200 accepted images, downstream results varied by class and synthetic-data volume. Traffic cone detection improved with an intermediate synthetic-data mix, while trash bin detection did not. Generating more images was not, by itself, a guarantee of better detection.

The next step is to connect generation more closely to downstream model performance: expanding real evaluation sets, improving class-specific quality checks, and using detector errors to guide which examples should be generated next.
