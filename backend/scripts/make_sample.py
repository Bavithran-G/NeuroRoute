"""Generates the bundled demo document. The paper is SYNTHETIC: written for the
NeuroRoute demo, describing no real study, authors or results."""
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

OUT = Path(__file__).resolve().parents[1] / "data" / "samples"

TITLE = "Contrastive Pitch-Contour Embeddings for Raga Identification in Low-Resource Settings"
NOTE = "SYNTHETIC DEMO DOCUMENT — written for the NeuroRoute demonstration. It describes no real study; all numbers are illustrative."

SECTIONS = [
    ("Abstract", [
        "Automatic raga identification remains difficult when labelled recordings are scarce. "
        "In this paper we propose PCE-Net, a contrastive learning framework that learns embeddings directly from tonic-normalised pitch contours. "
        "We introduce a phrase-level augmentation scheme that preserves characteristic melodic movements while varying tempo and ornamentation. "
        "Results show that PCE-Net achieves 81.4% top-1 accuracy on a 40-raga benchmark using only 20 minutes of audio per raga."
    ]),
    ("Introduction", [
        "Ragas are melodic frameworks defined by scale, characteristic phrases and ornamentation, so identification requires more than pitch-class statistics. "
        "Prior systems rely on large annotated corpora that exist for only a handful of traditions.",
        "Our main contribution is a training objective that treats two renditions of the same phrase as positive pairs, which lets the model exploit unlabelled concert audio. "
        "We also release a cleaned annotation file of 1,200 phrase boundaries to support reproducibility. "
        "Finally, we present an analysis of which melodic movements the embeddings attend to.",
    ]),
    ("Methods", [
        "Audio is converted to pitch contours with a standard predominant-melody extractor and normalised to the tonic estimated per recording. "
        "Contours are segmented into phrases of two to six seconds using silence and energy cues.",
        "The encoder is a four-layer temporal convolutional network followed by attention pooling. "
        "We train with an InfoNCE loss on phrase pairs and fine-tune a linear classifier on the labelled subset. "
        "The dataset combines 40 ragas with 20 minutes of labelled audio each, recorded by 18 vocalists.",
    ]),
    ("Experiments", [
        "We compare against a pitch-class distribution baseline, a recurrent network trained from scratch, and a self-supervised audio model fine-tuned on the same labels. "
        "All models use the same train and test split, which separates performers to avoid singer identity leakage.",
    ]),
    ("Results", [
        "PCE-Net outperforms the strongest baseline by 9.2 percentage points in top-1 accuracy. "
        "The improvement is largest for ragas that share a scale but differ in characteristic phrases, where the pitch-class baseline confuses them frequently. "
        "Ablations show that removing the phrase-level augmentation reduces accuracy by 5.1 points.",
        "Embedding visualisations show that ragas sharing ascending and descending movements form adjacent clusters.",
    ]),
    ("Discussion", [
        "The approach depends on reliable tonic estimation; when the tonic estimate drifts, contour normalisation fails and accuracy drops sharply. "
        "However, our test recordings were all studio-quality, so robustness to concert noise and audience sounds remains unclear. "
        "Instrumental renditions were not evaluated, and it is not yet known whether the embeddings transfer to instruments with different ornamentation.",
        "The 18 vocalists come from a single teaching lineage, which may bias the learned phrase representations toward one stylistic school.",
    ]),
    ("Limitations", [
        "The benchmark covers only 40 ragas, a small fraction of those performed, and the selection favours commonly taught ragas. "
        "Phrase boundaries were annotated by two annotators without measuring inter-annotator agreement.",
    ]),
    ("Conclusion", [
        "We presented PCE-Net, a contrastive framework for raga identification under limited supervision. "
        "In future work we plan to extend the method to instrumental music and to evaluate it on live concert recordings.",
    ]),
    ("References", [
        "[1] Placeholder reference A. Synthetic citation for demonstration. "
        "[2] Placeholder reference B. Synthetic citation for demonstration.",
    ]),
]


def plain_text() -> str:
    parts = [TITLE, NOTE, ""]
    for h, paras in SECTIONS:
        parts += [h, *paras, ""]
    return "\n".join(parts)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "synthetic_raga_paper.txt").write_text(plain_text(), encoding="utf-8")
    styles = getSampleStyleSheet()
    story = [Paragraph(TITLE, styles["Title"]), Paragraph(f"<i>{NOTE}</i>", styles["Normal"]), Spacer(1, 12)]
    for h, paras in SECTIONS:
        story.append(Paragraph(h, styles["Heading2"]))
        for p in paras:
            story += [Paragraph(p, styles["BodyText"]), Spacer(1, 6)]
    doc = SimpleDocTemplate(str(OUT / "synthetic_raga_paper.pdf"), pagesize=A4, title=TITLE, author="NeuroRoute demo (synthetic)")
    doc.build(story)
    csv = ["month,active_users,sessions,avg_session_min,errors"]
    import math
    import random

    random.seed(7)
    for i in range(24):
        users = 1200 + 85 * i + random.randint(-60, 60)
        sess = int(users * (2.1 + 0.02 * i) + random.randint(-90, 90))
        errs = max(0, int(40 - i + random.randint(-5, 5)))
        if i == 17:
            errs = 140  # deliberate outlier for anomaly detection
        csv.append(f"2024-{(i % 12) + 1:02d}-01".replace("2024", str(2024 + i // 12)) + f",{users},{sess},{11 + 2 * math.sin(i / 3):.2f},{errs}")
    (OUT / "synthetic_product_metrics.csv").write_text("\n".join(csv) + "\n", encoding="utf-8")
    print("wrote samples to", OUT)


if __name__ == "__main__":
    main()
