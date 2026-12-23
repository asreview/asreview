import shutil
from datetime import UTC
from datetime import datetime
from pathlib import Path

import jsonschema
import pandas
import pytest

import asreview as asr
from asreview.project.migration import detect_version
from asreview.project.migration.v1v2 import _to_unix_seconds
from asreview.project.schema import SCHEMA


@pytest.fixture
def asreview_v2_project(tmpdir):
    """Fixture to set up a test project for ASReview."""
    test_state_fp = Path("tests", "asreview_files", "asreview-demo-project-v2.asreview")
    tmp_project_path = Path(tmpdir, "asreview-demo-project-v2.asreview")
    shutil.copy(test_state_fp, tmp_project_path)
    return tmp_project_path


def assert_valid_project(project):
    assert detect_version(project.config) == 3
    jsonschema.validate(instance=project.config, schema=SCHEMA)

    with project.db as db:
        db.get_results_table()
        db.get_last_ranking_table()
        db.get_decision_changes()
        assert isinstance(db.input["title"], pandas.Series)
        assert isinstance(db.input["included"], pandas.Series)

    cycle_data = asr.ActiveLearningCycleData(**project.get_model_config())
    cycle = asr.ActiveLearningCycle.from_meta(cycle_data)

    assert isinstance(cycle.classifier.name, str)


def test_project_migration_1_to_3(tmpdir):
    asreview_v1_file = Path(
        "asreview",
        "webapp",
        "tests",
        "asreview-project-file-archive",
        "v1.5",
        "asreview-project-v1-5-startreview.asreview",
    )
    assert asreview_v1_file.exists()
    with open(asreview_v1_file, "rb") as f:
        project = asr.Project.load(f, tmpdir, safe_import=True)
    assert_valid_project(project)

    # Version 1 stores datetime strings, newer versions store Unix seconds. The
    # conversion must not depend on the datetime resolution pandas infers (pandas 3
    # parses to microseconds instead of nanoseconds).
    with project.db as db:
        result_times = db.get_results_table()["time"]
        ranking_times = db.get_last_ranking_table()["time"]

    def unix(*args):
        return pytest.approx(datetime(*args, tzinfo=UTC).timestamp(), abs=1e-3)

    assert result_times.min() == unix(2024, 1, 9, 16, 58, 24, 133515)
    assert result_times.max() == unix(2024, 1, 9, 16, 58, 58, 252752)
    assert ranking_times.min() == unix(2024, 1, 9, 16, 58, 59, 71011)
    assert ranking_times.max() == unix(2024, 1, 9, 16, 58, 59, 71011)


def test_project_migration_2_to_3(tmpdir, asreview_v2_project):
    with open(asreview_v2_project, "rb") as f:
        project = asr.Project.load(f, tmpdir, safe_import=True)
    assert_valid_project(project)


@pytest.mark.parametrize(
    "times",
    [
        # Version 1 left out the fraction if the microseconds were zero
        ["2025-05-06 17:10:24.123456", "2025-05-06 17:10:25"],
        ["2025-05-06 17:10:25", "2025-05-06 17:10:24.123456"],
        # Projects converted from version 0 have 0 as the time of their old labels
        [0, "2025-05-06 17:10:24.123456"],
    ],
)
def test_to_unix_seconds(times):
    expected = {
        0: datetime(1970, 1, 1, tzinfo=UTC),
        "2025-05-06 17:10:24.123456": datetime(
            2025, 5, 6, 17, 10, 24, 123456, tzinfo=UTC
        ),
        "2025-05-06 17:10:25": datetime(2025, 5, 6, 17, 10, 25, tzinfo=UTC),
    }

    result = _to_unix_seconds(pandas.Series(times))

    assert result.tolist() == pytest.approx(
        [expected[time].timestamp() for time in times], abs=1e-6
    )
