#!/usr/bin/env python3
"""Generate the standalone AI Security handbook mindmap (.excalidraw).

Layout: classic two-sided radial mindmap centered on "AI Security":
  - Left side:  How AI & ML Work (Foundations & Math, Classic ML, Deep Learning & GenAI)
  - Right side: AI Security (Data Attacks, Evasion, LLM Attacks, App/System/MCP, Defenses, Privacy)

Run:
    python3 scripts/figures/ai_security_mindmap.py
Then export to SVG + PNG preview:
    node scripts/figures/export_excalidraw.mjs \
        public/images/ai-security/ai-security-mindmap.excalidraw \
        public/images/ai-security/ai-security-mindmap.svg \
        /tmp/ai-security-mindmap-preview.png
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_PATH = ROOT / "public" / "images" / "ai-security" / "ai-security-mindmap.excalidraw"


# ---------------------------------------------------------------------------
# Deterministic Excalidraw element helpers
# ---------------------------------------------------------------------------

class Scene:
    def __init__(self) -> None:
        self.elements: list[dict] = []
        self._counter = 0

    def _next_id(self, prefix: str) -> str:
        self._counter += 1
        return f"{prefix}_{self._counter}"

    def _seed(self, key: str) -> int:
        return int(hashlib.md5(key.encode("utf-8")).hexdigest()[:8], 16) % 2_000_000_000

    def rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        *,
        bg: str,
        stroke: str,
        stroke_width: float = 2,
        stroke_style: str = "solid",
        roughness: int = 1,
        rounded: bool = True,
    ) -> dict:
        eid = self._next_id("r")
        el = {
            "id": eid,
            "type": "rectangle",
            "x": round(x, 2),
            "y": round(y, 2),
            "width": round(w, 2),
            "height": round(h, 2),
            "angle": 0,
            "strokeColor": stroke,
            "backgroundColor": bg,
            "fillStyle": "solid",
            "strokeWidth": stroke_width,
            "strokeStyle": stroke_style,
            "roughness": roughness,
            "opacity": 100,
            "groupIds": [],
            "frameId": None,
            "roundness": {"type": 3} if rounded else None,
            "seed": self._seed(eid),
            "version": 1,
            "versionNonce": self._seed(eid + "_v"),
            "isDeleted": False,
            "boundElements": [],
            "updated": 1,
            "link": None,
            "locked": False,
        }
        self.elements.append(el)
        return el

    def text(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        content: str,
        *,
        font_family: int = 6,  # 5 = Excalifont, 6 = Nunito
        font_size: float = 16,
        color: str = "#1e1e1e",
        align: str = "left",
        line_height: float = 1.25,
    ) -> dict:
        eid = self._next_id("t")
        el = {
            "id": eid,
            "type": "text",
            "x": round(x, 2),
            "y": round(y, 2),
            "width": round(w, 2),
            "height": round(h, 2),
            "angle": 0,
            "strokeColor": color,
            "backgroundColor": "transparent",
            "fillStyle": "solid",
            "strokeWidth": 1,
            "strokeStyle": "solid",
            "roughness": 0,
            "opacity": 100,
            "groupIds": [],
            "frameId": None,
            "roundness": None,
            "seed": self._seed(eid),
            "version": 1,
            "versionNonce": self._seed(eid + "_v"),
            "isDeleted": False,
            "boundElements": [],
            "updated": 1,
            "link": None,
            "locked": False,
            "text": content,
            "fontSize": font_size,
            "fontFamily": font_family,
            "textAlign": align,
            "verticalAlign": "top",
            "containerId": None,
            "originalText": content,
            "autoResize": False,
            "lineHeight": line_height,
        }
        self.elements.append(el)
        return el

    def curve(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        *,
        stroke: str,
        stroke_width: float = 2.0,
        bend: float = 0.5,
    ) -> dict:
        """Draw a smooth 3-point organic mindmap branch from (x1,y1) to (x2,y2)."""
        eid = self._next_id("l")
        dx = x2 - x1
        dy = y2 - y1
        # Control point sits horizontally between start/end, biased vertically toward end
        mx = dx * bend
        my = dy * 0.88 if abs(dy) > 8 else dy * 0.5
        points = [[0, 0], [round(mx, 2), round(my, 2)], [round(dx, 2), round(dy, 2)]]
        el = {
            "id": eid,
            "type": "line",
            "x": round(x1, 2),
            "y": round(y1, 2),
            "width": round(abs(dx), 2),
            "height": round(abs(dy), 2),
            "angle": 0,
            "strokeColor": stroke,
            "backgroundColor": "transparent",
            "fillStyle": "solid",
            "strokeWidth": stroke_width,
            "strokeStyle": "solid",
            "roughness": 1,
            "opacity": 100,
            "groupIds": [],
            "frameId": None,
            "roundness": {"type": 2},
            "seed": self._seed(eid),
            "version": 1,
            "versionNonce": self._seed(eid + "_v"),
            "isDeleted": False,
            "boundElements": [],
            "updated": 1,
            "link": None,
            "locked": False,
            "points": points,
            "lastCommittedPoint": None,
            "startBinding": None,
            "endBinding": None,
            "startArrowhead": None,
            "endArrowhead": None,
        }
        self.elements.append(el)
        return el

    def to_json(self) -> dict:
        return {
            "type": "excalidraw",
            "version": 2,
            "source": "novaden-blog",
            "elements": self.elements,
            "appState": {
                "viewBackgroundColor": "#ffffff",
                "gridSize": None,
            },
            "files": {},
        }


# ---------------------------------------------------------------------------
# Text measurement & wrapping (conservative so text never clips or overflows)
# ---------------------------------------------------------------------------

def wrap_text(text: str, max_chars: int) -> list[str]:
    words = text.split(" ")
    lines: list[str] = []
    cur = ""
    for w in words:
        if not cur:
            cur = w
        elif len(cur) + 1 + len(w) <= max_chars:
            cur += " " + w
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def estimate_text_width(lines: list[str], font_size: float, font_family: int) -> float:
    # Excalifont is slightly wider than Nunito
    char_ratio = 0.62 if font_family == 5 else 0.56
    longest = max((len(line) for line in lines), default=1)
    return longest * font_size * char_ratio


# ---------------------------------------------------------------------------
# Mindmap data structures
# ---------------------------------------------------------------------------

@dataclass
class TopicNode:
    title: str
    leaves: list[str]
    subtitle: str = ""


@dataclass
class Branch:
    title: str
    tag: str
    stroke: str
    fill_light: str
    topics: list[TopicNode]


# ---------------------------------------------------------------------------
# Content: Standalone AI Security Handbook Mindmap
# ---------------------------------------------------------------------------

LEFT_BRANCHES: list[Branch] = [
    Branch(
        title="Foundations & Math",
        tag="Building blocks",
        stroke="#1971c2",
        fill_light="#e7f5ff",
        topics=[
            TopicNode(
                title="AI, ML & Deep Learning",
                leaves=[
                    "AI: software that acts intelligently; ML: learning rules from data instead of hardcoding; Deep Learning: multi-layer neural nets",
                    "Weights (parameters): the internal numbers a model tunes during training to turn inputs into predictions",
                    "Training: adjusting weights on data to shrink mistakes; Inference: running new inputs through those fixed weights",
                    "Discriminative models predict a label or number (spam or price); Generative models create new text or images",
                ],
            ),
            TopicNode(
                title="Core Math Toolkit",
                leaves=[
                    "Vectors & matrices: lists and grids of numbers; a dot product multiplies matching entries and sums them to score an input",
                    "Norms measure change size: L0 = items changed, L1 = sum of changes, L2 = straight-line distance, L-inf = largest single change",
                    "Sigmoid turns a score into a 0 to 1 probability (2 classes); Softmax splits multiple scores to sum to 1; argmax picks the top class",
                    "Loss measures how wrong a prediction is: MSE (squared error for numbers) and Log / Cross-Entropy (penalizes confident wrong guesses)",
                ],
            ),
            TopicNode(
                title="Data & Text Prep",
                leaves=[
                    "Preprocessing: clean bad rows, turn categories into numbers, scale ranges, and split train/val/test without test data leaking in",
                    "Text cleanup & tokens: strip noise, split text into words/pieces (tokens), drop filler words (stop words), trim words to roots (stem/lemma)",
                    "Bag of Words counts how often each word (or n-gram phrase) appears; TF-IDF downweights common words so rare, telling words stand out",
                    "Lab stack: Jupyter (interactive notebooks), scikit-learn (classic ML models), PyTorch (neural networks on GPU)",
                ],
            ),
        ],
    ),
    Branch(
        title="Classic Machine Learning",
        tag="Paradigms & models",
        stroke="#0c8599",
        fill_light="#e3fafc",
        topics=[
            TopicNode(
                title="Supervised Learning",
                leaves=[
                    "Learns from labeled examples (input features + known answers) so it can predict answers on unseen data",
                    "Metrics: Accuracy (% right), Precision (% of flags truly bad), Recall (% of all bad caught), F1 (balance of precision and recall)",
                    "Overfitting: memorizing training noise so new data fails (also leaks privacy); Underfitting: too simple to learn the pattern",
                    "Curbing overfitting: cross-validation (test across several splits) and L1/L2 regularization (penalize overly large weights)",
                ],
            ),
            TopicNode(
                title="Classic Algorithms",
                leaves=[
                    "Linear Regression fits a straight line to predict a number; Logistic Regression passes a weighted sum through a sigmoid for class probability",
                    "Decision Trees split data with yes/no questions (scored by Gini or entropy); Random Forests average many trees trained on random slices",
                    "Naive Bayes scores classes by multiplying word frequencies (assuming words are independent): fast, but fooled by adding benign 'good words'",
                    "SVMs draw the boundary with the widest gap (margin) between classes; C trades gap width vs. errors; kernels (RBF) bend curved boundaries",
                ],
            ),
            TopicNode(
                title="Unsupervised & RL",
                leaves=[
                    "Unsupervised (no labels): K-Means groups similar rows into clusters; PCA compresses many features into fewer; Anomaly Detection flags outliers",
                    "Reinforcement Learning: an agent learns by trial and error to maximize rewards (Q-Learning learns the best move; SARSA learns from moves taken)",
                ],
            ),
        ],
    ),
    Branch(
        title="Deep Learning & GenAI",
        tag="Neural architectures",
        stroke="#5f3dc4",
        fill_light="#f3f0ff",
        topics=[
            TopicNode(
                title="Neural Networks",
                leaves=[
                    "Layers multiply inputs by weights, add a bias, and apply ReLU (zeroes negatives to learn curves); final raw scores (logits) feed softmax",
                    "Training loop: forward pass, compute loss, trace how each weight caused the error (backpropagation), nudge weights by a learning rate step",
                    "Train vs. eval mode: training disables random neurons (dropout) to curb memorizing; eval turns it off. Save weights as safetensors, not pickle",
                ],
            ),
            TopicNode(
                title="CNNs & Transfer Learning",
                leaves=[
                    "CNNs slide small filter grids over images (or malware bytes as grayscale) to spot edges and shapes; pooling shrinks the grid",
                    "ResNet adds shortcut (skip) connections so very deep networks still train cleanly without fading gradients",
                    "Transfer Learning reuses a pretrained network: freeze early general layers and retrain only the final layer for a new task",
                ],
            ),
            TopicNode(
                title="LLMs & Diffusion",
                leaves=[
                    "LLMs predict the next word piece (token) using attention, which weighs which earlier words in the prompt matter most",
                    "Diffusion models create images by starting from random static and repeatedly removing noise guided by a text prompt",
                    "Core security shift: developer instructions and untrusted user or external text travel in the exact same text stream",
                ],
            ),
        ],
    ),
]

RIGHT_BRANCHES: list[Branch] = [
    Branch(
        title="Data & Poisoning Attacks",
        tag="Training time",
        stroke="#e8590c",
        fill_light="#fff4e6",
        topics=[
            TopicNode(
                title="Pipeline & Frameworks",
                leaves=[
                    "6 ML lifecycle stages: Collect, Store, Process, Train, Deploy, Monitor; an attacker can tamper with data or artifacts at any stage",
                    "Security frameworks: OWASP Top 10 for ML, OWASP Top 10 for LLMs, and Google SAIF (Secure AI Framework)",
                ],
            ),
            TopicNode(
                title="Label Flipping & Clean-Label",
                leaves=[
                    "Label flipping alters training labels: random flips lower confidence; targeted flips near the boundary shift where the model draws the line",
                    "Clean-label poisoning keeps every label truthful, but crafts inputs whose internal features mimic a target class to pull the boundary",
                ],
            ),
            TopicNode(
                title="Trojans / Backdoors",
                leaves=[
                    "Hides a secret trigger (pixel pattern, sticker, phrase) in training data so normal inputs work fine, but the trigger forces a chosen output",
                    "Measured by Clean Accuracy (normal inputs) vs. Attack Success Rate (trigger works); backdoors can survive transfer learning",
                ],
            ),
        ],
    ),
    Branch(
        title="Evasion Attacks",
        tag="Inference time",
        stroke="#c92a2a",
        fill_light="#fff5f5",
        topics=[
            TopicNode(
                title="Query & Model-Agnostic",
                leaves=[
                    "Tweaks an input at prediction time so the model misclassifies it, without ever changing the model's weights",
                    "Good word attack adds benign words to spam to fool Naive Bayes; black-box search finds working tweaks over an API under a query budget",
                ],
            ),
            TopicNode(
                title="Gradient Evasion (Norms)",
                leaves=[
                    "Traces the loss gradient back to the INPUT pixels (not the weights) to see which tiny nudges push the prediction over the boundary",
                    "FGSM (1 step) & I-FGSM (multi-step): nudge every pixel by a tiny capped amount (limits L-inf, the max change on any single pixel)",
                    "DeepFool: repeatedly steps toward the closest competing class boundary to find the smallest overall change (minimizes L2 distance)",
                    "ElasticNet (EAD) blends L1 + L2 to change only a few pixels cleanly; JSMA ranks pixels by per-class gradients (Jacobian) to edit the fewest (L0)",
                ],
            ),
        ],
    ),
    Branch(
        title="LLM Attacks",
        tag="Inference time",
        stroke="#a61e4d",
        fill_light="#fff0f6",
        topics=[
            TopicNode(
                title="Recon & Red Team Tools",
                leaves=[
                    "Recon maps which model sits behind an app (e.g. LLMmap fingerprinting), how prompts are built, what tools exist, and what filters block output",
                    "Testing tools: garak (automated LLM vulnerability scanner), PyRIT (multi-turn red-teaming framework), ART (attack/defense library for classic ML)",
                ],
            ),
            TopicNode(
                title="Prompt Injection",
                leaves=[
                    "Direct: user crafts input to override developer rules or leak the hidden system prompt (via roleplay, translation, summaries, or encodings)",
                    "Indirect: attacker hides malicious instructions inside web pages, documents, or emails that the LLM fetches and reads",
                ],
            ),
            TopicNode(
                title="Jailbreaking",
                leaves=[
                    "Bypasses built-in safety refusals using personas (DAN), fictional framing, split/encoded words (token smuggling), or crafted suffixes",
                    "Difference from prompt injection: jailbreaking breaks the model's safety policy; prompt injection hijacks the app developer's instructions",
                ],
            ),
        ],
    ),
    Branch(
        title="App, System & MCP",
        tag="Surrounding stack",
        stroke="#495057",
        fill_light="#f1f3f5",
        topics=[
            TopicNode(
                title="Model & Compute Abuse",
                leaves=[
                    "Model Extraction (Reverse Engineering): query a public prediction API and train a clone model on its answers to copy its logic",
                    "Denial of ML Service: exhaust expensive GPU compute using huge prompts, long outputs, or crafted 'sponge' inputs that slow inference",
                ],
            ),
            TopicNode(
                title="Tools, Agents & MCP",
                leaves=[
                    "Rogue actions: prompt injection plus weak tool permissions makes an LLM call APIs, databases, or commands with attacker arguments",
                    "MCP (Model Context Protocol, JSON-RPC tool bridge): malicious servers, hidden instructions in tool descriptions (tool poisoning), silent post-approval swaps (rug pulls), and one tool overriding another (tool shadowing)",
                ],
            ),
            TopicNode(
                title="Storage & Deployment",
                leaves=[
                    "Infrastructure flaws: public data buckets, keeping excess sensitive data, swapping deployed model files, or compromising GPU hosts",
                    "Unsafe model files: Python pickle runs arbitrary code when loaded; attackers can even hide executable payloads inside weight bytes",
                ],
            ),
        ],
    ),
    Branch(
        title="AI Defenses",
        tag="Layered controls",
        stroke="#2f9e44",
        fill_light="#ebfbee",
        topics=[
            TopicNode(
                title="Runtime LLM Guardrails",
                leaves=[
                    "Fast-fail checks on inputs and outputs: cheap character/Unicode normalization first, then regex/PII/schema rules, then AI classifiers or an LLM judge",
                    "Test guardrails with cover tasks and encoded outputs; treat them as one layer alongside least-privilege tools, not a standalone wall",
                ],
            ),
            TopicNode(
                title="Adversarial Training",
                leaves=[
                    "Generates adversarial examples (FGSM or multi-step PGD) inside the training loop so classifiers learn to classify perturbed inputs right",
                    "Watch for gradient masking: broken or flat gradients make a model look robust to weak attacks while still failing stronger ones",
                ],
            ),
            TopicNode(
                title="Adversarial Tuning (LLMs)",
                leaves=[
                    "Safety fine-tuning teaches an LLM to refuse attacks (SFT on refusal pairs, or preference tuning like DPO/RLHF; LoRA/QLoRA tunes small adapters)",
                    "Evaluate on unseen jailbreaks while tracking over-refusal (blocking harmless prompts) and general task usefulness",
                ],
            ),
        ],
    ),
    Branch(
        title="AI Privacy",
        tag="Training data leakage",
        stroke="#862e9c",
        fill_light="#f8f0fc",
        topics=[
            TopicNode(
                title="Privacy Attacks",
                leaves=[
                    "Membership Inference checks if a record was in the training set (Shadow Model Attack trains clone models to spot the confidence gap)",
                    "Attribute Inference guesses hidden fields; Model Inversion reconstructs typical class inputs; Data Extraction pulls memorized text verbatim",
                    "Why models leak: overfitting and memorization make training examples produce noticeably sharper confidence scores than unseen data",
                ],
            ),
            TopicNode(
                title="Privacy Defenses",
                leaves=[
                    "Differential Privacy mathematically caps how much any single record can change a model, set by privacy budget epsilon (lower = stricter) and delta",
                    "DP-SGD caps each example's gradient (clipping) and adds random Gaussian noise at every training step, trading some accuracy for privacy",
                    "PATE splits private data across separate teacher models, adds noise to their majority vote, and trains a public student on those noisy labels",
                ],
            ),
        ],
    ),
]


# ---------------------------------------------------------------------------
# Layout engine
# ---------------------------------------------------------------------------

LEAF_FONT_SIZE = 15.0
LEAF_LINE_HEIGHT = 1.25
LEAF_MAX_CHARS = 76
LEAF_WIDTH = 635.0
LEAF_GAP = 12.0

TOPIC_FONT_SIZE = 18.0
TOPIC_PAD_X = 16.0
TOPIC_PAD_Y = 10.0
TOPIC_WIDTH = 245.0
TOPIC_GAP = 18.0

BRANCH_FONT_SIZE = 20.0
BRANCH_TAG_SIZE = 13.5
BRANCH_WIDTH = 290.0
BRANCH_HEIGHT = 64.0
BRANCH_GAP = 34.0

# Horizontal spacing from center (x = 0)
CENTER_W = 320.0
CENTER_H = 128.0
GAP_CENTER_TO_BRANCH = 135.0
GAP_BRANCH_TO_TOPIC = 82.0
GAP_TOPIC_TO_LEAF = 62.0


@dataclass
class LaidOutLeaf:
    lines: list[str]
    height: float
    y_top: float = 0.0
    y_mid: float = 0.0


@dataclass
class LaidOutTopic:
    node: TopicNode
    box_h: float
    leaves: list[LaidOutLeaf]
    total_h: float
    y_top: float = 0.0
    y_mid: float = 0.0


@dataclass
class LaidOutBranch:
    branch: Branch
    topics: list[LaidOutTopic]
    total_h: float
    y_top: float = 0.0
    y_mid: float = 0.0


def measure_side(
    branches: list[Branch],
    *,
    branch_gap: float = BRANCH_GAP,
    topic_gap: float = TOPIC_GAP,
) -> tuple[list[LaidOutBranch], float]:
    laid_branches: list[LaidOutBranch] = []
    for br in branches:
        laid_topics: list[LaidOutTopic] = []
        for tp in br.topics:
            laid_leaves: list[LaidOutLeaf] = []
            for leaf_text in tp.leaves:
                lines = wrap_text(leaf_text, LEAF_MAX_CHARS)
                lh = len(lines) * LEAF_FONT_SIZE * LEAF_LINE_HEIGHT
                laid_leaves.append(LaidOutLeaf(lines=lines, height=lh))
            leaves_total_h = (
                sum(lf.height for lf in laid_leaves)
                + LEAF_GAP * max(0, len(laid_leaves) - 1)
            )
            title_lines = wrap_text(tp.title, 22)
            box_h = max(46.0, len(title_lines) * TOPIC_FONT_SIZE * 1.25 + 2 * TOPIC_PAD_Y)
            topic_total_h = max(box_h, leaves_total_h)
            laid_topics.append(
                LaidOutTopic(
                    node=tp,
                    box_h=box_h,
                    leaves=laid_leaves,
                    total_h=topic_total_h,
                )
            )
        topics_total_h = (
            sum(t.total_h for t in laid_topics)
            + topic_gap * max(0, len(laid_topics) - 1)
        )
        branch_total_h = max(BRANCH_HEIGHT, topics_total_h)
        laid_branches.append(
            LaidOutBranch(
                branch=br,
                topics=laid_topics,
                total_h=branch_total_h,
            )
        )

    side_total_h = (
        sum(b.total_h for b in laid_branches)
        + branch_gap * max(0, len(laid_branches) - 1)
    )

    # Assign vertical coordinates centered around y = 0
    cur_y = -side_total_h / 2.0
    for lb in laid_branches:
        lb.y_top = cur_y
        lb.y_mid = cur_y + lb.total_h / 2.0

        topics_span = (
            sum(t.total_h for t in lb.topics)
            + topic_gap * max(0, len(lb.topics) - 1)
        )
        ty = lb.y_mid - topics_span / 2.0
        for lt in lb.topics:
            lt.y_top = ty
            lt.y_mid = ty + lt.total_h / 2.0

            leaves_span = (
                sum(lf.height for lf in lt.leaves)
                + LEAF_GAP * max(0, len(lt.leaves) - 1)
            )
            ly = lt.y_mid - leaves_span / 2.0
            for lf in lt.leaves:
                lf.y_top = ly
                lf.y_mid = ly + lf.height / 2.0
                ly += lf.height + LEAF_GAP

            ty += lt.total_h + topic_gap

        cur_y += lb.total_h + branch_gap

    return laid_branches, side_total_h


def draw_side(scene: Scene, laid_branches: list[LaidOutBranch], direction: int) -> None:
    """direction = -1 for left side, +1 for right side."""
    # Column X boundaries
    center_edge_x = direction * (CENTER_W / 2.0)

    if direction == 1:
        branch_x = center_edge_x + GAP_CENTER_TO_BRANCH
        branch_in_x = branch_x
        branch_out_x = branch_x + BRANCH_WIDTH

        topic_x = branch_out_x + GAP_BRANCH_TO_TOPIC
        topic_in_x = topic_x
        topic_out_x = topic_x + TOPIC_WIDTH

        leaf_x = topic_out_x + GAP_TOPIC_TO_LEAF
        leaf_anchor_x = leaf_x - 10.0
        leaf_align = "left"
    else:
        branch_out_x = center_edge_x - GAP_CENTER_TO_BRANCH - BRANCH_WIDTH
        branch_x = branch_out_x
        branch_in_x = branch_x + BRANCH_WIDTH

        topic_out_x = branch_out_x - GAP_BRANCH_TO_TOPIC - TOPIC_WIDTH
        topic_x = topic_out_x
        topic_in_x = topic_x + TOPIC_WIDTH

        leaf_x = topic_out_x - GAP_TOPIC_TO_LEAF - LEAF_WIDTH
        leaf_anchor_x = leaf_x + LEAF_WIDTH + 10.0
        leaf_align = "right"

    # First pass: draw curves underneath boxes so strokes join cleanly
    for lb in laid_branches:
        br = lb.branch
        # Center -> Branch
        scene.curve(
            center_edge_x,
            0.0,
            branch_in_x,
            lb.y_mid,
            stroke=br.stroke,
            stroke_width=3.6,
            bend=0.45,
        )
        for lt in lb.topics:
            # Branch -> Topic
            scene.curve(
                branch_out_x,
                lb.y_mid,
                topic_in_x,
                lt.y_mid,
                stroke=br.stroke,
                stroke_width=2.4,
                bend=0.5,
            )
            for lf in lt.leaves:
                # Topic -> Leaf
                scene.curve(
                    topic_out_x,
                    lt.y_mid,
                    leaf_anchor_x,
                    lf.y_mid,
                    stroke=br.stroke,
                    stroke_width=1.4,
                    bend=0.5,
                )

    # Second pass: draw boxes and text on top
    for lb in laid_branches:
        br = lb.branch
        by = lb.y_mid - BRANCH_HEIGHT / 2.0
        scene.rect(
            branch_x,
            by,
            BRANCH_WIDTH,
            BRANCH_HEIGHT,
            bg=br.stroke,
            stroke=br.stroke,
            stroke_width=2,
        )
        scene.text(
            branch_x + 10,
            by + 9,
            BRANCH_WIDTH - 20,
            28,
            br.title,
            font_family=5,
            font_size=BRANCH_FONT_SIZE,
            color="#ffffff",
            align="center",
        )
        scene.text(
            branch_x + 10,
            by + 37,
            BRANCH_WIDTH - 20,
            19,
            br.tag,
            font_family=6,
            font_size=BRANCH_TAG_SIZE,
            color="#f8f9fa",
            align="center",
        )

        for lt in lb.topics:
            ty = lt.y_mid - lt.box_h / 2.0
            scene.rect(
                topic_x,
                ty,
                TOPIC_WIDTH,
                lt.box_h,
                bg=br.fill_light,
                stroke=br.stroke,
                stroke_width=1.8,
            )
            title_lines = wrap_text(lt.node.title, 22)
            text_h = len(title_lines) * TOPIC_FONT_SIZE * 1.25
            scene.text(
                topic_x + 10,
                ty + (lt.box_h - text_h) / 2.0,
                TOPIC_WIDTH - 20,
                text_h,
                "\n".join(title_lines),
                font_family=5,
                font_size=TOPIC_FONT_SIZE,
                color=br.stroke,
                align="center",
            )

            for lf in lt.leaves:
                scene.text(
                    leaf_x,
                    lf.y_top,
                    LEAF_WIDTH,
                    lf.height,
                    "\n".join(lf.lines),
                    font_family=6,
                    font_size=LEAF_FONT_SIZE,
                    color="#212529",
                    align=leaf_align,
                    line_height=LEAF_LINE_HEIGHT,
                )


def draw_center_and_legend(scene: Scene, left_h: float, right_h: float) -> None:
    # Side banners aligned over each side's horizontal span
    side_span = GAP_CENTER_TO_BRANCH + BRANCH_WIDTH + GAP_BRANCH_TO_TOPIC + TOPIC_WIDTH + GAP_TOPIC_TO_LEAF + LEAF_WIDTH
    left_center_x = -(CENTER_W / 2.0 + side_span / 2.0)
    right_center_x = CENTER_W / 2.0 + side_span / 2.0
    banner_w = 720.0

    scene.text(
        left_center_x - banner_w / 2.0,
        -left_h / 2.0 - 68.0,
        banner_w,
        36,
        "HOW AI & ML WORK",
        font_family=5,
        font_size=26,
        color="#1971c2",
        align="center",
    )
    scene.text(
        right_center_x - banner_w / 2.0,
        -right_h / 2.0 - 68.0,
        banner_w,
        36,
        "AI SECURITY: ATTACKS, DEFENSES & PRIVACY",
        font_family=5,
        font_size=26,
        color="#c92a2a",
        align="center",
    )

    # Center hub box
    cx = -CENTER_W / 2.0
    cy = -CENTER_H / 2.0
    scene.rect(
        cx,
        cy,
        CENTER_W,
        CENTER_H,
        bg="#1e1e1e",
        stroke="#1e1e1e",
        stroke_width=2.5,
    )
    scene.text(
        cx + 16,
        cy + 18,
        CENTER_W - 32,
        42,
        "AI Security",
        font_family=5,
        font_size=34,
        color="#ffffff",
        align="center",
    )
    scene.text(
        cx + 18,
        cy + 64,
        CENTER_W - 36,
        52,
        "Standalone concept map\nLeft: how models work\nRight: attacks, defenses, privacy",
        font_family=6,
        font_size=14.5,
        color="#dee2e6",
        align="center",
        line_height=1.25,
    )

    # Compact "Connecting the Dots" key card below center hub
    key_w = 310.0
    key_h = 204.0
    kx = -key_w / 2.0
    ky = CENTER_H / 2.0 + 48.0
    scene.rect(
        kx,
        ky,
        key_w,
        key_h,
        bg="#f8f9fa",
        stroke="#868e96",
        stroke_width=1.5,
        stroke_style="dashed",
    )
    scene.text(
        kx + 14,
        ky + 12,
        key_w - 28,
        24,
        "Connecting the Dots",
        font_family=5,
        font_size=18,
        color="#343a40",
        align="center",
    )
    key_body = (
        "Training time: Poisoning, Trojans,\n"
        "  Adv. Training, DP-SGD, PATE\n"
        "Inference time: Evasion, Prompt Inj.,\n"
        "  Jailbreaks, Guardrails, Extraction\n"
        "Overfitting drives Privacy leakage\n"
        "Norms (L0/L1/L2/L-inf) shape Evasion"
    )
    scene.text(
        kx + 16,
        ky + 44,
        key_w - 32,
        150,
        key_body,
        font_family=6,
        font_size=13.5,
        color="#495057",
        align="left",
        line_height=1.32,
    )


def main() -> None:
    scene = Scene()
    # Give the 3 left branches slightly more breathing room so both sides balance nicely
    left_laid, left_h = measure_side(LEFT_BRANCHES, branch_gap=86.0, topic_gap=30.0)
    right_laid, right_h = measure_side(RIGHT_BRANCHES, branch_gap=34.0, topic_gap=18.0)

    draw_side(scene, left_laid, direction=-1)
    draw_side(scene, right_laid, direction=1)
    draw_center_and_legend(scene, left_h, right_h)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(scene.to_json(), indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({len(scene.elements)} elements, left_h={left_h:.0f}, right_h={right_h:.0f})")


if __name__ == "__main__":
    main()
