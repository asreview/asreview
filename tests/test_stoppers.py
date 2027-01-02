import pandas as pd
import pytest

from asreview.learner import ActiveLearningCycle
from asreview.models.queriers import Random
from asreview.models.stoppers import NConsecutiveIrrelevant
from asreview.models.stoppers import NLabeled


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


@pytest.mark.parametrize("n", [(1, 2), [1, 2]])
def test_n_labeled_pair_as_tuple_or_list(n):
    data = [1, 0, 0, 1, 0]
    assert NLabeled(n).stop(pd.DataFrame({"label": [1, 0]}), data) is False
    assert NLabeled(n).stop(pd.DataFrame({"label": [1, 0, 0]}), data) is True


def test_n_labeled_pair_survives_config_file_round_trip(tmpdir):
    fp = tmpdir / "cycle.json"
    ActiveLearningCycle(querier=Random(), stopper=NLabeled((1, 2))).to_file(fp)
    cycle = ActiveLearningCycle.from_file(fp)

    data = [1, 0, 0, 1, 0]
    assert cycle.stop(pd.DataFrame({"label": [1, 0]}), data) is False
    assert cycle.stop(pd.DataFrame({"label": [1, 0, 0]}), data) is True
