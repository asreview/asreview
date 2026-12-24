import pandas as pd
import pytest

from asreview.models.stoppers import NConsecutiveIrrelevant


@pytest.mark.parametrize(
    "labels, expected",
    [([0], False), ([0, 0], True), ([1, 0], False), ([1, 0, 0], True)],
)
def test_consecutive_irrelevant_boundary(labels, expected):
    results = pd.DataFrame({"label": labels})
    assert NConsecutiveIrrelevant(2).stop(results, range(5)) is expected
