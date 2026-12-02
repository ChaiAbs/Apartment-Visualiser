"""Claude Vision scores render candidates against the plan's room list."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from pydantic import BaseModel

from app.ai.claude import extract, image_block


class CandidateScore(BaseModel):
    candidate: int
    structural: int
    hallucinations: int
    notes: str


class Scores(BaseModel):
    scores: list[CandidateScore]


def score_renders(paths: list[Path], rooms: list[dict], clean_plan: Path | None = None) -> list[dict]:
    """
    Returns one score per candidate, in order. The best one is picked in code
    (highest total, then fewest invented elements), not by the model.
    """
    counts = Counter(r["name"] for r in rooms)
    room_list = ", ".join(f"{n}x {name}" for name, n in counts.items())

    content: list[dict] = []
    if clean_plan:
        content += [{"type": "text", "text": "Reference floor plan:"}, image_block(clean_plan)]
    for i, p in enumerate(paths, 1):
        content += [{"type": "text", "text": f"Candidate {i}:"}, image_block(p)]
    content.append({"type": "text", "text": f"""You are checking AI-generated renders of a floor plan.

The plan has EXACTLY these rooms: {room_list}.

Score every candidate (numbered 1 to {len(paths)}) from 0 to 10 on:
- structural: every listed room is present, separate and in the right place. Minus 2 for each missing, merged, moved or resized room.
- hallucinations: nothing exists that is not on the plan (extra rooms, walls or enclosed spaces). Minus 3 for each invented or merged element. 10 means nothing invented.
Keep notes to one short sentence."""})

    result = extract(Scores, content)
    by_id = {s.candidate: s for s in result.scores}
    out = []
    for i in range(1, len(paths) + 1):
        s = by_id.get(i)
        structural = max(0, min(10, s.structural)) if s else 0
        halluc = max(0, min(10, s.hallucinations)) if s else 0
        out.append({"structural": structural, "hallucinations": halluc,
                    "total": structural + halluc, "notes": s.notes if s else "Not scored"})
    return out


def best_index(scores: list[dict]) -> int:
    return max(range(len(scores)), key=lambda i: (scores[i]["total"], scores[i]["hallucinations"]))
