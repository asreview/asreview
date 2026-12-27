import pandas as pd
import pytest

from asreview.models.stoppers import NConsecutiveIrrelevant


@pytest.mark.parametrize(
    "labels,expected",
    [
        ([0], False),
        ([0, 0], True),
        ([1, 0], False),
        ([1, 0, 0], True),
        ([0, 0, 1], False),
    ],
)
def test_n_consecutive_irrelevant(labels, expected):
    results = pd.DataFrame({"label": labels})
    assert NConsecutiveIrrelevant(2).stop(results, [0, 1, 2, 3]) is expected
