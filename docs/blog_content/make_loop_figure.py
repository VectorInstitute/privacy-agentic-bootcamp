"""Render Vector-branded loop figures (2000px wide) matching blog-figures stage-flow styling."""

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

FIG_DIR = Path(__file__).parent / "figures"

# Vector brand tokens (matching blog-figures brands/vector.json)
BG = (255, 255, 255)
CARD_BG = (245, 245, 245)
RULE = (216, 216, 216)
TEXT_PRIMARY = (34, 34, 34)
TEXT_SECONDARY = (102, 102, 102)
ACCENT_PRIMARY = (235, 8, 138)    # #EB088A
ACCENT_SECONDARY = (49, 60, 255)  # #313CFF
ACCENT_SUPPORT = (72, 192, 217)   # #48C0D9
EVIDENCE_MEASURED = (29, 180, 127)  # #1DB47F
EVIDENCE_WARN = (255, 158, 0)       # #FF9E00

FONT_REG_PATH = "/System/Library/Fonts/Supplemental/Arial.ttf"
FONT_BOLD_PATH = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if draw.textlength(cand, font=font) <= max_w:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def draw_arrow_right(draw: ImageDraw.ImageDraw, x0: int, x1: int, y: int, color=RULE, width: int = 4) -> None:
    draw.line((x0, y, x1 - 10, y), fill=color, width=width)
    draw.polygon([(x1, y), (x1 - 14, y - 9), (x1 - 14, y + 9)], fill=color)


def draw_arrow_up(draw: ImageDraw.ImageDraw, x: int, y_tip: int, color=ACCENT_PRIMARY) -> None:
    draw.polygon([(x, y_tip), (x - 13, y_tip + 22), (x + 13, y_tip + 22)], fill=color)


def draw_arrow_down(draw: ImageDraw.ImageDraw, x: int, y_tip: int, color=RULE) -> None:
    draw.polygon([(x, y_tip), (x - 11, y_tip - 18), (x + 11, y_tip - 18)], fill=color)


def build_generation_loop() -> None:
    W, H = 2000, 960
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)

    f_num = ImageFont.truetype(FONT_BOLD_PATH, 38)
    f_label = ImageFont.truetype(FONT_BOLD_PATH, 42)
    f_body = ImageFont.truetype(FONT_REG_PATH, 34)
    f_meta = ImageFont.truetype(FONT_BOLD_PATH, 28)
    f_loop = ImageFont.truetype(FONT_BOLD_PATH, 30)

    stages = [
        ("1", "Define", "Set the downstream task and inventory your seed data.", "Start here"),
        ("2", "Generate", "Choose the method and build a chain of generators.", "1 of 5 steps"),
        ("3", "Filter", "Drop obviously bad samples with automated gates.", "Cheap gate"),
        ("4", "Evaluate", "Score the dataset on the dials your task needs.", "Feeds back"),
        ("5", "Scale", "Generate at volume only after evaluation passes.", "Do this last"),
    ]

    pad_x, top_y, gap, arrow_w = 72, 72, 26, 36
    card_w = (W - 2 * pad_x - (len(stages) - 1) * (gap + arrow_w)) // len(stages)
    card_h = 560
    centers_x: list[int] = []

    for i, (num, label, summary, meta) in enumerate(stages):
        x0 = pad_x + i * (card_w + gap + arrow_w)
        x1, y0, y1 = x0 + card_w, top_y, top_y + card_h
        centers_x.append((x0 + x1) // 2)

        border_col = ACCENT_PRIMARY if i in (1, 3) else RULE
        draw.rounded_rectangle((x0, y0, x1, y1), radius=18, fill=CARD_BG, outline=border_col, width=3 if i in (1, 3) else 2)
        draw.text((x0 + 28, y0 + 28), num, font=f_num, fill=ACCENT_PRIMARY)
        draw.text((x0 + 28, y0 + 82), label, font=f_label, fill=TEXT_PRIMARY)

        ty = y0 + 158
        for line in wrap_text(draw, summary, f_body, card_w - 56):
            draw.text((x0 + 28, ty), line, font=f_body, fill=TEXT_SECONDARY)
            ty += 48

        draw.text((x0 + 28, y1 - 62), meta, font=f_meta, fill=ACCENT_SECONDARY)
        if i < len(stages) - 1:
            draw_arrow_right(draw, x1 + gap // 2, x1 + gap // 2 + arrow_w, y0 + card_h // 2)

    src_x, dst_x, start_y = centers_x[3], centers_x[1], top_y + card_h
    loop_y = start_y + 130
    draw.line((src_x, start_y + 2, src_x, loop_y), fill=ACCENT_PRIMARY, width=5)
    draw.line((src_x, loop_y, dst_x, loop_y), fill=ACCENT_PRIMARY, width=5)
    draw.line((dst_x, loop_y, dst_x, start_y + 16), fill=ACCENT_PRIMARY, width=5)
    draw_arrow_up(draw, dst_x, start_y + 2, ACCENT_PRIMARY)

    loop_text = "Evaluation results feed back into generation"
    tw = draw.textlength(loop_text, font=f_loop)
    draw.text(((src_x + dst_x) // 2 - tw / 2, loop_y + 24), loop_text, font=f_loop, fill=ACCENT_PRIMARY)

    out = FIG_DIR / "generation_loop_with_feedback.png"
    img.save(out)
    print(f"Wrote {out}")


def build_rare_image_loop() -> None:
    W, H = 2000, 920
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)

    f_num = ImageFont.truetype(FONT_BOLD_PATH, 36)
    f_label = ImageFont.truetype(FONT_BOLD_PATH, 40)
    f_body = ImageFont.truetype(FONT_REG_PATH, 32)
    f_meta = ImageFont.truetype(FONT_BOLD_PATH, 26)
    f_loop = ImageFont.truetype(FONT_BOLD_PATH, 30)

    stages = [
        ("1", "Real scene", "Sample an ordinary street photo from Mapillary Vistas.", "Seed photo"),
        ("2", "Edit", "Insert the rare object using FLUX.2 Klein + variation axes.", "Structured prompt"),
        ("3", "Annotate", "Detect and box the inserted object with YOLO-World.", "Auto-label"),
        ("4", "Judge", "Check VLM fidelity, CLIP safe zone, and box placement rules.", "Multi-signal gate"),
    ]

    pad_x, top_y, gap, arrow_w = 72, 72, 24, 34
    outcome_w = 340
    branch_gap = 64
    avail_w = W - 2 * pad_x - outcome_w - branch_gap
    card_w = (avail_w - (len(stages) - 1) * (gap + arrow_w)) // len(stages)
    card_h = 520
    centers_x: list[int] = []

    for i, (num, label, summary, meta) in enumerate(stages):
        x0 = pad_x + i * (card_w + gap + arrow_w)
        x1, y0, y1 = x0 + card_w, top_y, top_y + card_h
        centers_x.append((x0 + x1) // 2)

        border_col = ACCENT_PRIMARY if i in (1, 3) else RULE
        draw.rounded_rectangle((x0, y0, x1, y1), radius=18, fill=CARD_BG, outline=border_col, width=3 if i in (1, 3) else 2)
        draw.text((x0 + 26, y0 + 26), num, font=f_num, fill=ACCENT_PRIMARY)
        draw.text((x0 + 26, y0 + 78), label, font=f_label, fill=TEXT_PRIMARY)

        ty = y0 + 150
        for line in wrap_text(draw, summary, f_body, card_w - 52):
            draw.text((x0 + 26, ty), line, font=f_body, fill=TEXT_SECONDARY)
            ty += 44

        draw.text((x0 + 26, y1 - 56), meta, font=f_meta, fill=ACCENT_SECONDARY)
        if i < len(stages) - 1:
            draw_arrow_right(draw, x1 + gap // 2, x1 + gap // 2 + arrow_w, y0 + card_h // 2)

    # Outcome cards on the right (Accept / Reject)
    judge_x1 = pad_x + (len(stages) - 1) * (card_w + gap + arrow_w) + card_w
    out_x0 = judge_x1 + branch_gap
    out_x1 = W - pad_x
    out_h = 230

    # Accept card
    acc_y0, acc_y1 = top_y, top_y + out_h
    draw.rounded_rectangle((out_x0, acc_y0, out_x1, acc_y1), radius=18, fill=(238, 250, 245), outline=EVIDENCE_MEASURED, width=3)
    draw.text((out_x0 + 26, acc_y0 + 34), "Accept", font=f_label, fill=EVIDENCE_MEASURED)
    ty = acc_y0 + 96
    for line in wrap_text(draw, "Add to synthetic training pool (target: 100/class).", f_body, outcome_w - 52):
        draw.text((out_x0 + 26, ty), line, font=f_body, fill=TEXT_PRIMARY)
        ty += 42

    # Reject card
    rej_y0, rej_y1 = top_y + card_h - out_h, top_y + card_h
    draw.rounded_rectangle((out_x0, rej_y0, out_x1, rej_y1), radius=18, fill=(255, 247, 235), outline=EVIDENCE_WARN, width=3)
    draw.text((out_x0 + 26, rej_y0 + 34), "Reject", font=f_label, fill=(180, 105, 0))
    ty = rej_y0 + 96
    for line in wrap_text(draw, "Drop sample after retry budget is spent.", f_body, outcome_w - 52):
        draw.text((out_x0 + 26, ty), line, font=f_body, fill=TEXT_PRIMARY)
        ty += 42

    # Branch arrows from Judge to Accept & Reject
    mid_branch_x = judge_x1 + branch_gap // 2
    judge_mid_y = top_y + card_h // 2
    acc_mid_y = (acc_y0 + acc_y1) // 2
    rej_mid_y = (rej_y0 + rej_y1) // 2

    draw.line((judge_x1 + 2, judge_mid_y - 30, mid_branch_x, judge_mid_y - 30), fill=EVIDENCE_MEASURED, width=4)
    draw.line((mid_branch_x, judge_mid_y - 30, mid_branch_x, acc_mid_y), fill=EVIDENCE_MEASURED, width=4)
    draw_arrow_right(draw, mid_branch_x, out_x0 - 4, acc_mid_y, color=EVIDENCE_MEASURED, width=4)

    draw.line((judge_x1 + 2, judge_mid_y + 30, mid_branch_x, judge_mid_y + 30), fill=EVIDENCE_WARN, width=4)
    draw.line((mid_branch_x, judge_mid_y + 30, mid_branch_x, rej_mid_y), fill=EVIDENCE_WARN, width=4)
    draw_arrow_right(draw, mid_branch_x, out_x0 - 4, rej_mid_y, color=EVIDENCE_WARN, width=4)

    # Retry loop arrow: Judge (index 3) -> Edit (index 1)
    src_x, dst_x, start_y = centers_x[3], centers_x[1], top_y + card_h
    loop_y = start_y + 130
    draw.line((src_x, start_y + 2, src_x, loop_y), fill=ACCENT_PRIMARY, width=5)
    draw.line((src_x, loop_y, dst_x, loop_y), fill=ACCENT_PRIMARY, width=5)
    draw.line((dst_x, loop_y, dst_x, start_y + 16), fill=ACCENT_PRIMARY, width=5)
    draw_arrow_up(draw, dst_x, start_y + 2, ACCENT_PRIMARY)

    loop_text = "Retry: next prompt variation + new seed"
    tw = draw.textlength(loop_text, font=f_loop)
    draw.text(((src_x + dst_x) // 2 - tw / 2, loop_y + 24), loop_text, font=f_loop, fill=ACCENT_PRIMARY)

    out = FIG_DIR / "rare_image_loop.png"
    img.save(out)
    print(f"Wrote {out}")


def build_slm_data_loop() -> None:
    W, H = 2000, 1180
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)

    f_num = ImageFont.truetype(FONT_BOLD_PATH, 34)
    f_label = ImageFont.truetype(FONT_BOLD_PATH, 38)
    f_body = ImageFont.truetype(FONT_REG_PATH, 30)
    f_meta = ImageFont.truetype(FONT_BOLD_PATH, 25)
    f_loop = ImageFont.truetype(FONT_BOLD_PATH, 30)

    row1 = [
        ("1", "Pick domain", "Choose trusted source documents and scope.", "CFPB + SEC"),
        ("2", "Build test set", "Hold out paragraphs and write failure-mode questions.", "Frozen test"),
        ("3", "Run baseline", "Score the untrained 0.5B student before training.", "Control"),
        ("4", "Judge scores", "Grade every answer on 4 axes with a fixed judge.", "Gemini judge"),
    ]
    row2 = [
        ("5", "Generate data", "Write passage-grounded Q&A pairs and filter them.", "GPT-4o + gate"),
        ("6", "Fine-tune", "Train a 4-bit LoRA adapter on the filtered pairs.", "SFT / DPO"),
        ("7", "Re-run test", "Evaluate the adapted student on the same 60 items.", "Same test"),
        ("8", "Compare scores", "Measure gains by failure mode against baseline.", "Feeds back"),
    ]

    pad_x, top_y, gap, arrow_w = 72, 72, 28, 36
    card_w = (W - 2 * pad_x - 3 * (gap + arrow_w)) // 4
    card_h = 370
    row_gap = 120

    def draw_row(stages, y0, highlight_idxs):
        centers = []
        for i, (num, label, summary, meta) in enumerate(stages):
            x0 = pad_x + i * (card_w + gap + arrow_w)
            x1, y1 = x0 + card_w, y0 + card_h
            centers.append((x0 + x1) // 2)
            hl = i in highlight_idxs
            draw.rounded_rectangle((x0, y0, x1, y1), radius=18, fill=CARD_BG, outline=ACCENT_PRIMARY if hl else RULE, width=3 if hl else 2)
            draw.text((x0 + 26, y0 + 24), num, font=f_num, fill=ACCENT_PRIMARY)
            draw.text((x0 + 26, y0 + 72), label, font=f_label, fill=TEXT_PRIMARY)

            ty = y0 + 136
            for line in wrap_text(draw, summary, f_body, card_w - 52):
                draw.text((x0 + 26, ty), line, font=f_body, fill=TEXT_SECONDARY)
                ty += 42
            draw.text((x0 + 26, y1 - 52), meta, font=f_meta, fill=ACCENT_SECONDARY)

            if i < len(stages) - 1:
                draw_arrow_right(draw, x1 + gap // 2, x1 + gap // 2 + arrow_w, y0 + card_h // 2)
        return centers

    c1 = draw_row(row1, top_y, set())
    row2_y0 = top_y + card_h + row_gap
    c2 = draw_row(row2, row2_y0, {0, 3})

    # Connector from step 4 (right end of row 1) down and left to step 5 (left end of row 2)
    mid_y = top_y + card_h + row_gap // 2
    draw.line((c1[3], top_y + card_h + 2, c1[3], mid_y), fill=RULE, width=4)
    draw.line((c1[3], mid_y, c2[0], mid_y), fill=RULE, width=4)
    draw.line((c2[0], mid_y, c2[0], row2_y0 - 14), fill=RULE, width=4)
    draw_arrow_down(draw, c2[0], row2_y0 - 2, RULE)

    # Feedback arrow from step 8 (Compare scores) back to step 5 (Generate data)
    start_y = row2_y0 + card_h
    loop_y = start_y + 115
    draw.line((c2[3], start_y + 2, c2[3], loop_y), fill=ACCENT_PRIMARY, width=5)
    draw.line((c2[3], loop_y, c2[0], loop_y), fill=ACCENT_PRIMARY, width=5)
    draw.line((c2[0], loop_y, c2[0], start_y + 16), fill=ACCENT_PRIMARY, width=5)
    draw_arrow_up(draw, c2[0], start_y + 2, ACCENT_PRIMARY)

    loop_text = "Target remaining failure modes in the next generation round"
    tw = draw.textlength(loop_text, font=f_loop)
    draw.text(((c2[3] + c2[0]) // 2 - tw / 2, loop_y + 22), loop_text, font=f_loop, fill=ACCENT_PRIMARY)

    out = FIG_DIR / "slm_data_loop.png"
    img.save(out)
    print(f"Wrote {out}")


def build_same_loop_dials() -> None:
    W, H = 2000, 1460
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)

    f_case = ImageFont.truetype(FONT_BOLD_PATH, 36)
    f_dials = ImageFont.truetype(FONT_BOLD_PATH, 28)
    f_step = ImageFont.truetype(FONT_BOLD_PATH, 30)
    f_body = ImageFont.truetype(FONT_REG_PATH, 26)

    cases = [
        (
            "Agent benchmark",
            "Dials: diversity, fidelity, quality",
            [
                ("1. Define", "Benchmark agents offline; no task data."),
                ("2. Generate", "Personas + task types + real DB rows -> LLM."),
                ("3. Filter", "Policy rules, task-type rules, DB replay."),
                ("4. Evaluate", "Outcome scoring: final DB state + replies."),
                ("5. Scale", "Stratified tasks on SaaS billing domain."),
            ],
        ),
        (
            "Tabular synthesis",
            "Dials: utility, fidelity, privacy",
            [
                ("1. Define", "Share and augment a full private bank dataset."),
                ("2. Generate", "TabDDPM & ClavaDDPM trained on real rows."),
                ("3. Filter", "Physical range, type, and precision checks."),
                ("4. Evaluate", "Fidelity metrics, TSTR utility, MIA attacks."),
                ("5. Scale", "Release synthetic tables to collaborators."),
            ],
        ),
        (
            "Rare-case images",
            "Dials: coverage, fidelity, quality",
            [
                ("1. Define", "Improve detector on rare roadside objects."),
                ("2. Generate", "FLUX.2 Klein edits real street scenes."),
                ("3. Filter", "VLM judge, CLIP safe zone, box rules."),
                ("4. Evaluate", "YOLOv8n trained on real vs. real + synth."),
                ("5. Scale", "Generate to 100 accepted images per class."),
            ],
        ),
        (
            "QA for a small model",
            "Dials: quality, coverage, utility",
            [
                ("1. Define", "Frozen failure-mode test set; baseline first."),
                ("2. Generate", "Teacher writes passage-grounded Q&A pairs."),
                ("3. Filter", "Heuristic scripts, then LLM judge cutoff."),
                ("4. Evaluate", "Same 60-item test + paired DPO preference."),
                ("5. Scale", "LoRA SFT + DPO; expand test sets next."),
            ],
        ),
    ]

    pad_x, top_y, gap, arrow_w = 72, 56, 20, 30
    card_w = (W - 2 * pad_x - 4 * (gap + arrow_w)) // 5
    card_h = 220
    row_stride = 340

    for r, (title, dials, steps) in enumerate(cases):
        ry = top_y + r * row_stride
        draw.text((pad_x, ry), title, font=f_case, fill=TEXT_PRIMARY)
        tw = draw.textlength(title, font=f_case)
        draw.text((pad_x + tw + 36, ry + 6), dials, font=f_dials, fill=ACCENT_SECONDARY)

        cy = ry + 56
        for i, (step_label, desc) in enumerate(steps):
            x0 = pad_x + i * (card_w + gap + arrow_w)
            x1, y1 = x0 + card_w, cy + card_h
            hl = i in (1, 3)
            draw.rounded_rectangle((x0, cy, x1, y1), radius=14, fill=CARD_BG, outline=ACCENT_PRIMARY if hl else RULE, width=2)
            draw.text((x0 + 20, cy + 20), step_label, font=f_step, fill=ACCENT_PRIMARY if hl else TEXT_PRIMARY)

            ty = cy + 68
            for line in wrap_text(draw, desc, f_body, card_w - 40):
                draw.text((x0 + 20, ty), line, font=f_body, fill=TEXT_SECONDARY)
                ty += 34

            if i < len(steps) - 1:
                draw_arrow_right(draw, x1 + gap // 2, x1 + gap // 2 + arrow_w, cy + card_h // 2, width=3)

    out = FIG_DIR / "same_loop_dials.png"
    img.save(out)
    print(f"Wrote {out}")


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    build_generation_loop()
    build_rare_image_loop()
    build_slm_data_loop()
    build_same_loop_dials()


if __name__ == "__main__":
    main()
