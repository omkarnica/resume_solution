from __future__ import annotations

import sys
from pathlib import Path

# Ensure project root is on sys.path for `import main`
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from main import compute_score_and_feedback


def test_scoring_basic_signal():
    base = (
        'Education: B.S. in Computer Science. '
        'Experience: Led a team, built APIs, designed systems, and optimized performance. '
        'Skills: Python, FastAPI, SQL, Docker. '
    )
    text = (base + ' Achieved results and delivered value. ') * 25
    score, feedback = compute_score_and_feedback(text)
    assert 0 <= score <= 100
    assert score >= 60
    assert isinstance(feedback, list)
    assert 1 <= len(feedback) <= 3
