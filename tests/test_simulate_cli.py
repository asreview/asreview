import json
from dataclasses import asdict
from pathlib import Path

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

import asreview as asr
from asreview.simulation.cli import _cli_simulate


def test_dataset_not_found(tmp_project):
    argv = f"does_not.exist -o {tmp_project}".split()
    with pytest.raises(ValueError):
        _cli_simulate(argv)


def test_no_output(demo_data_path):
    _cli_simulate([str(demo_data_path)])


def test_simulate_review_finished(tmpdir, demo_data_path, tmp_project):
    _cli_simulate(f"{demo_data_path} -o {tmp_project}".split())

    Path(tmpdir, "test").mkdir(parents=True)
    project = asr.Project.load(tmp_project, Path(tmpdir, "test"))
    assert project.config["review"]["status"] == "finished"


def test_prior_idx(tmp_project, demo_data_path, tmpdir):
    argv = f"{demo_data_path} -o {tmp_project} --prior-idx 0 9".split()
    _cli_simulate(argv)

    with asr.Project.load(tmp_project, tmpdir).db as db:
        results_table = db.get_results_table()

    assert results_table["record_id"].head(2).to_list() == [0, 9]
    assert results_table["querier"][:1].isnull().all()
    assert results_table["querier"][2:].notnull().all()


def test_prior_record_ids(tmp_project, demo_data_path, tmpdir):
    argv = f"{demo_data_path} -o {tmp_project} --prior-record-id 0 9".split()
    _cli_simulate(argv)

    with asr.Project.load(tmp_project, tmpdir).db as db:
        results_table = db.get_results_table()

    assert results_table["record_id"].head(2).to_list() == [0, 9]
    assert results_table["querier"][:1].isnull().all()
    assert results_table["querier"][2:].notnull().all()


def test_n_prior_included(tmp_project, demo_data_path, tmpdir):
    argv = f"{demo_data_path} -o {tmp_project} --n-prior-included 2 --prior-seed 535".split()
    _cli_simulate(argv)

    with asr.Project.load(tmp_project, tmpdir).db as db:
        result = db.get_results_table(["label", "querier"])

    prior_included = result["label"] & (result["querier"].isnull())
    assert sum(prior_included) >= 2


def test_n_prior_excluded(tmp_project, demo_data_path, tmpdir):
    argv = f"{demo_data_path} -o {tmp_project} --n-prior-excluded 2 --prior-seed 535".split()
    _cli_simulate(argv)

    with asr.Project.load(tmp_project, tmpdir).db as db:
        result = db.get_results_table(["label", "querier"])

    prior_excluded = ~result["label"] & (result["querier"].isnull())
    assert sum(prior_excluded) >= 2


def test_no_seed(tmpdir, demo_data_path):
    for i in range(10):
        project_fp = Path(tmpdir, f"tmp_state_{i}.asreview")

        argv = (
            f"{demo_data_path} -o {project_fp} -c nb -q max -e tfidf "
            f"--n-prior-excluded 1 --n-prior-included 1 --n-stop 4".split()
        )
        _cli_simulate(argv)
        with asr.Project.load(project_fp, tmpdir).db as db:
            priors = db.get_priors()

    assert len(priors) == 2


@pytest.mark.parametrize("seed", [(535), (165), (42)])
def test_model_and_prior_seed(tmpdir, seed, demo_data_path):
    project1_fp = Path(tmpdir, "tmp_state1.asreview")
    project2_fp = Path(tmpdir, "tmp_state2.asreview")

    # run the simulations
    _cli_simulate(
        f"{demo_data_path} -o {project1_fp} -c rf -e tfidf -q max --prior-seed {seed}"
        f" --seed {seed}"
        f" --n-prior-excluded 1 --n-prior-included 1".split()
    )
    _cli_simulate(
        f"{demo_data_path} -o {project2_fp} -c rf -e tfidf -q max --prior-seed {seed}"
        f" --seed {seed}"
        f" --n-prior-excluded 1 --n-prior-included 1".split()
    )

    # open the results database and extract the priors
    with asr.Project.load(project1_fp, tmpdir).db as db1:
        record_table1 = db1.get_results_table().drop("time", axis=1)

    with asr.Project.load(project2_fp, tmpdir).db as db2:
        record_table2 = db2.get_results_table().drop("time", axis=1)

    assert_frame_equal(record_table1, record_table2)


@pytest.mark.parametrize("model", ["logistic", "nb", "rf", "svm"])
def test_models(model, tmpdir, demo_data_path, tmp_project):
    _cli_simulate(
        f"{demo_data_path} -o {tmp_project} -c {model}".split()
        + ["-e", "tfidf", "-q", "max", "-b", "balanced"]
    )

    with asr.Project.load(tmp_project, tmpdir).db as db:
        results = db.get_results_table()

    assert all(results["classifier"][10:] == model)
    assert all(results["balancer"][10:] == "balanced")
    assert all(results["feature_extractor"][10:] == "tfidf")
    assert all(results["querier"][10:] == "max")


def test_n_query_with_ai_preset(tmp_project, demo_data_path, tmpdir):
    argv = (
        f"{demo_data_path} -o {tmp_project} --prior-idx 0 9 --ai elas_u4 "
        "--n-query 3 --n-stop 11"
    ).split()
    _cli_simulate(argv)

    with asr.Project.load(tmp_project, tmpdir).db as db:
        results = db.get_results_table()

    assert results["training_set"][2:].to_list() == [2, 2, 2, 5, 5, 5, 8, 8, 8]


def test_no_balancing(tmp_project, demo_data_path, tmpdir):
    argv = f"{demo_data_path} -o {tmp_project} -c nb -q max -e tfidf".split()
    _cli_simulate(argv)

    with asr.Project.load(tmp_project, tmpdir).db as db:
        results_balance_strategies = db.get_results_table()["balancer"]
        last_ranking_balance_strategies = db.get_last_ranking_table()["balancer"]

    assert results_balance_strategies.isnull().all()
    assert last_ranking_balance_strategies.isnull().all()


def test_number_records_found(tmp_project, demo_data_path, tmpdir):
    _cli_simulate(
        f"{demo_data_path} -o {tmp_project} --n-stop 15"
        " --prior-idx 0 9 --seed 535".split()
    )

    with asr.Project.load(tmp_project, tmpdir).db as db:
        assert db.get_results_table("label")["label"].sum() == 9
        assert db.get_results_table("label").shape[0] == 15
        assert db.get_results_table().shape[0] == 15
        assert db.get_results_table()["label"].head(2).sum() == 1


def test_n_stop_min(tmp_project, demo_data_path, tmpdir):
    argv = f"{demo_data_path} -o {tmp_project} --prior-idx 0 9 --seed 535".split()
    _cli_simulate(argv)

    with asr.Project.load(tmp_project, tmpdir).db as db:
        assert db.get_results_table("label")["label"].sum() == 10
        assert len(db.get_results_table("label")) == 46


def test_n_stop_all(tmp_project, tmpdir):
    argv = (
        "synergy:Sep_2021",
        "-o",
        f"{tmp_project}",
        "--n-stop",
        "-1",
        "--prior-idx",
        "116",
        "10",
        "--seed",
        "101",
    )
    _cli_simulate(argv)

    with asr.Project.load(tmp_project, tmpdir).db as db:
        assert db.get_results_table("label")["label"].sum() == 28
        assert len(db.get_results_table("label")) == 147


def test_project_already_exists_error(tmp_project, demo_data_path):
    argv = f"{demo_data_path} -o {tmp_project} --n-stop 100 --seed 535".split()
    _cli_simulate(argv)

    with pytest.raises(ValueError):
        # Simulate 100 queries in two steps of 50.
        argv = f"{demo_data_path} -o {tmp_project} --n-stop 50 --seed 535".split()
        _cli_simulate(argv)


def test_cycle_config(tmpdir, demo_data_path, tmp_project):
    cycle_meta = asr.ActiveLearningCycleData(
        querier="max",
        classifier="nb",
        balancer="balanced",
        feature_extractor="tfidf",
        classifier_param={"alpha": 5},
    )

    fp_cycle = Path(tmpdir, "cycle.json")

    with open(fp_cycle, "w") as f:
        json.dump(asdict(cycle_meta), f)

    _cli_simulate(f"{demo_data_path} -o {tmp_project} --config-file {fp_cycle}".split())

    with asr.Project.load(tmp_project, tmpdir).db as db:
        results = db.get_results_table()

    assert all(results["classifier"][10:] == "nb")
    assert all(results["balancer"][10:] == "balanced")
    assert all(results["feature_extractor"][10:] == "tfidf")
    assert all(results["querier"][10:] == "max")

    # todo save and test for params in simulation


def test_cycle_config_toml(tmpdir, demo_data_path, tmp_project):
    fp_cycle = Path(tmpdir, "cycle.toml")
    fp_cycle.write_text(
        """\
querier = "max"
classifier = "nb"
balancer = "balanced"
feature_extractor = "tfidf"

[classifier_param]
alpha = 5
"""
    )

    _cli_simulate(f"{demo_data_path} -o {tmp_project} --config-file {fp_cycle}".split())

    with asr.Project.load(tmp_project, tmpdir).db as db:
        results = db.get_results_table()

    recorded = results[results["classifier"].notna()]
    assert not recorded.empty
    assert all(recorded["classifier"] == "nb")
    assert all(recorded["balancer"] == "balanced")
    assert all(recorded["feature_extractor"] == "tfidf")
    assert all(recorded["querier"] == "max")


def test_grouped_priors_with_conflicting_labels(tmp_path, tmp_project):
    data_path = tmp_path / "conflicting.csv"
    data_path.write_text(
        "title,abstract,included\n"
        "Repeated title,Same abstract,0\n"
        "Repeated title,Same abstract,1\n"
        "Another title,Other abstract,0\n"
    )
    argv = (
        f"{data_path} -o {tmp_project} --group-similar-records "
        "--n-prior-included 1 --n-prior-excluded 1 --prior-seed 1"
    ).split()
    with pytest.warns(UserWarning, match="conflicting labels"):
        _cli_simulate(argv)

    with asr.Project.load(tmp_project, tmp_path).db as db:
        assert db.input["included"].tolist() == [0, 1, 0]
        results = db.get_results_table(groups=True).sort_values("record_id")
        assert results["record_id"].tolist() == [0, 1, 2]
        assert results["label"].tolist() == [1, 1, 0]
        assert results["querier"].isna().all()


def test_grouped_records(tmp_path, demo_data, tmp_project, tmpdir):
    data_path = tmp_path / "duplicate_data.csv"
    duplicate_demo_data = pd.concat([demo_data, demo_data])
    duplicate_demo_data.to_csv(data_path, index=False)

    argv = f"{data_path} -o {tmp_project} --group-similar-records".split()
    _cli_simulate(argv)

    with asr.Project.load(tmp_project, tmpdir).db as db:
        results = pd.read_sql_query("SELECT * FROM results", db._conn)

    # Every record is duplicated exactly once. So after every labeling action, the data
    # of a single duplicate record is added to the state file as well. The duplicate
    # record will have record_id equal to the normal record_id + 100.
    for i in range(0, len(results), 2):
        pair = results.iloc[i : i + 2]
        ids = sorted(pair["record_id"].to_list())
        assert ids[1] == ids[0] + 100
        assert pair["label"].iloc[0] == pair["label"].iloc[1]
