import json
import sqlite3
from pathlib import Path

import pandas as pd
import pytest

import asreview as asr
from asreview.data.loader import load_records
from asreview.data.record import Record
from asreview.database.database import CURRENT_DATABASE_VERSION
from asreview.database.database import REQUIRED_TABLES


def assert_state(db, state, columns):
    # The database returns missing text values as None. pandas 3 would build
    # the expected frame with NaN in text columns, so keep it as object.
    pd.testing.assert_frame_equal(
        db.get_results_table(columns=columns, pending=True, groups=True),
        pd.DataFrame(state, columns=columns, dtype=object),
        check_dtype=False,
    )


def assert_changes_state(db, state):
    columns = ["record_id", "label", "user_id"]
    pd.testing.assert_frame_equal(
        db.get_decision_changes()[columns],
        pd.DataFrame(
            state,
            columns=columns,
        ),
        check_dtype=False,
    )


@pytest.fixture
def db(tmpdir):
    with asr.Database(Path(tmpdir, "test.db")) as db:
        db.create_tables()
        yield db


@pytest.fixture
def db_with_data(db):
    records = [
        Record(0, "foo"),
        Record(1, "foo"),
        Record(2, "foo"),
        Record(3, "foo"),
        Record(4, "foo"),
        Record(5, "foo"),
        Record(6, "foo"),
        Record(7, "foo"),
        Record(8, "foo"),
        Record(9, "foo"),
        Record(10, "foo"),
        Record(11, "foo"),
    ]
    db.input.add_records(records)
    db.input.set_groups(
        [(0, 0), (0, 1), (3, 3), (3, 4), (6, 6), (6, 7), (9, 9), (9, 10)]
    )
    # Priors:
    # Record id 0 is in group with 1
    # Record id 2 is not in group.
    db.label_record(0, 0)
    db.label_record(2, 1)
    # Labeled:
    # Record id 5 is top ranked and not in group.
    # Record id 4 is top ranked and in group with 3.
    db.add_last_ranking(
        [5, 4, 3, 6, 7, 8, 11, 9, 10], "nb", "max", "balanced", "tfidf", 2
    )
    db.query_top_ranked()
    db.label_record(5, 0)
    db.query_top_ranked()
    db.label_record(4, 1)
    # Pending:
    # Record id 6 is top ranked and in group with 7
    # Record id 8 is top ranked and not in group.
    db.query_top_ranked(user_id=1)
    db.query_top_ranked(user_id=2)
    # Unlabeled:
    # Record id 11 is top ranked and not in group.
    # Record id 9 is top ranked and in group with 10.
    return db


def test_results_manual_close(tmpdir):
    """Test that calling close() explicitly works."""
    fp = Path(tmpdir, "test.db")
    db = asr.Database(fp)
    db.create_tables()
    conn = db._conn
    db.close()
    with pytest.raises(
        sqlite3.ProgrammingError, match="Cannot operate on a closed database"
    ):
        conn.execute("SELECT 1")


def test_results_close_before_conn_created(tmpdir):
    fp = Path(tmpdir, "test.db")
    db = asr.Database(fp)
    db.close()


def test_results_closes_connection_on_exit(tmpdir):
    """Test that results closes the SQLite connection when exiting context."""
    fp = Path(tmpdir, "test.db")
    with asr.Database(fp) as db:
        db.create_tables()
        conn = db._conn
    with pytest.raises(
        sqlite3.ProgrammingError, match="Cannot operate on a closed database"
    ):
        conn.execute("SELECT 1")


def test_results_closes_on_exception(tmpdir):
    """Test that Database closes connection even when exception occurs."""
    fp = Path(tmpdir, "test.db")

    with pytest.raises(ValueError), asr.Database(fp) as db:
        db.create_tables()
        conn = db._conn
        raise ValueError("Something went wrong")
    with pytest.raises(
        sqlite3.ProgrammingError, match="Cannot operate on a closed database"
    ):
        conn.execute("SELECT 1")


def test_read_only(tmpdir, asreview_test_project):
    fp = Path(tmpdir, "test.db")
    with asr.Database(fp, read_only=True) as db:
        with pytest.raises(sqlite3.OperationalError):
            db.create_tables()
        with pytest.raises(sqlite3.OperationalError):
            db.user_version = 16843
    assert not fp.is_file()

    data_fp = Path("tests", "demo_data", "generic.csv")
    records = load_records(data_fp, dataset_id="foo")
    with asr.Database(asreview_test_project.db_path, read_only=True) as db:
        with pytest.raises(sqlite3.OperationalError):
            db.query_top_ranked()
        with pytest.raises(sqlite3.OperationalError):
            db.input.add_records(records)
        db.get_last_ranking_table()
        db.input.get_records([0, 1])
        _ = db.user_version


def test_create_tables(tmpdir):
    """Test that all database tables are created and version is set."""
    fp = Path(tmpdir, "test.db")
    with asr.Database(fp) as db:
        db.create_tables()
        assert db.user_version == CURRENT_DATABASE_VERSION
        db._is_valid()

    with sqlite3.connect(str(fp)) as conn:
        cur = conn.cursor()
        table_names = cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table';"
        ).fetchall()

    table_names = {tup[0] for tup in table_names}
    assert set(REQUIRED_TABLES).issubset(set(table_names))
    assert Record.__tablename__ in table_names


def test_in_memory():
    with asr.Database(":memory:") as db:
        db.create_tables()
        db._is_valid()
        assert db.input.is_empty()
        db.input.add_records(
            [
                Record(dataset_row=0, dataset_id="foo"),
                Record(dataset_row=1, dataset_id="foo"),
            ]
        )
        assert len(db.input) == 2
        db.label_record(1, 0)
        assert len(db.get_results_table()) == 1
        db.label_record(0, 1)
        assert len(db.get_results_table()) == 2
        db.label_record(0, 0)
        assert len(db.get_results_table()) == 2


def test_add_extra_column(db):
    """Check if state still works with extra colums added to tables."""
    con = db._conn
    cur = con.cursor()
    cur.execute("ALTER TABLE last_ranking ADD COLUMN test_lr INTEGER;")
    cur.execute("ALTER TABLE results ADD COLUMN test_res INTEGER;")
    con.commit()

    records = [
        Record(0, "foo"),
        Record(1, "foo"),
        Record(2, "foo"),
    ]
    db.input.add_records(records)
    ranking = [1, 2, 0]
    classifier = "nb"
    querier = "max"
    balancer = "balanced"
    feature_extractor = "tfidf"
    training_set = 2

    db.add_last_ranking(
        ranking,
        classifier,
        querier,
        balancer,
        feature_extractor,
        training_set,
    )

    top_ranked = db.query_top_ranked()["record_id"]

    assert isinstance(top_ranked, pd.Series)
    assert len(top_ranked) == 1


def test_open_db_missing_file_ro(tmpdir):
    project_path = Path(tmpdir, "dir", "test.db")
    with pytest.raises(FileNotFoundError), asr.open_db(project_path, read_only=True):
        pass

    assert not project_path.exists()
    assert not project_path.parent.exists()


def test_open_db_missing_file_rw(tmpdir):
    project_path = Path(tmpdir, "dir", "test.db")
    with asr.open_db(project_path) as db:
        db._is_valid()

    assert project_path.parent.is_dir()
    assert project_path.is_file()


def test_label_record(db):
    records = [
        Record(0, "foo"),
        Record(1, "foo"),
        Record(2, "foo"),
        Record(3, "foo"),
        Record(4, "foo"),
        Record(5, "foo"),
        Record(6, "foo"),
    ]
    db.input.add_records(records)
    groups = [(0, 0), (0, 1), (0, 2), (3, 3), (3, 4)]
    db.input.set_groups(groups)
    con = db._conn
    cur = con.cursor()
    cur.executemany(
        """INSERT INTO results(record_id, classifier, querier, balancer,
        feature_extractor, training_set) VALUES (:record_id, :classifier, :querier,
        :balancer, :feature_extractor, :training_set)""",
        (
            {
                "record_id": 0,
                "classifier": "c0",
                "querier": "q0",
                "balancer": "b0",
                "feature_extractor": "f0",
                "training_set": 40,
            },
            {
                "record_id": 5,
                "classifier": "c5",
                "querier": "q5",
                "balancer": "b5",
                "feature_extractor": "f5",
                "training_set": 45,
            },
        ),
    )
    con.commit()
    state = [
        [0, None, None, None, "c0", "q0", "b0", "f0", 40],
        [5, None, None, None, "c5", "q5", "b5", "f5", 45],
    ]
    columns = [
        "record_id",
        "label",
        "tags",
        "user_id",
        "classifier",
        "querier",
        "balancer",
        "feature_extractor",
        "training_set",
    ]

    # record_id 0 is grouped and in the table. The existing record is updated, the new
    # records are added with model information of the existing.
    db.label_record(0, 1, "foo", 2)
    state[0] = [0, 1, "foo", 2, "c0", "q0", "b0", "f0", 40]
    state.append([1, 1, "foo", 2, "c0", "q0", "b0", "f0", 40])
    state.append([2, 1, "foo", 2, "c0", "q0", "b0", "f0", 40])
    assert_state(db, state, columns)

    # record_id 3 is grouped but not in the table. The records are added without model
    # information.
    db.label_record(3, 0)
    state.append([3, 0, None, None, None, None, None, None, None])
    state.append([4, 0, None, None, None, None, None, None, None])
    assert_state(db, state, columns)

    # record_id 5 is not in a group, but in the table already, so is updated.
    db.label_record(5, 0)
    state[1] = [5, 0, None, None, "c5", "q5", "b5", "f5", 45]
    assert_state(db, state, columns)

    # record_id 6 is not grouped and not in the table. It's added without model info.
    db.label_record(6, 1, "tag", 3)
    state.append([6, 1, "tag", 3, None, None, None, None, None])
    assert_state(db, state, columns)


def test_query_top_ranked(db):
    records = [
        Record(0, "foo"),
        Record(1, "foo"),
        Record(2, "foo"),
        Record(3, "foo"),
        Record(4, "foo"),
        Record(5, "foo"),
    ]
    db.input.add_records(records)
    groups = [(0, 0), (0, 1), (3, 3), (3, 4)]
    db.input.set_groups(groups)
    db.add_last_ranking([5, 0, 2, 1, 4, 3], "nb", "max", "balanced", "tfidf", 42)

    columns = [
        "record_id",
        "label",
        "user_id",
        "classifier",
        "querier",
        "balancer",
        "feature_extractor",
        "training_set",
    ]
    state = []

    # record_id 5 is the top ranked and is not grouped.
    pending = db.query_top_ranked()
    state.append([5, None, None, "nb", "max", "balanced", "tfidf", 42])
    assert_state(db, state, columns)
    assert pending["record_id"].to_list() == [5]

    # record_id 0 is the top ranked not in results. It's grouped with record_id 1.
    pending = db.query_top_ranked(2)
    state.append([0, None, 2, "nb", "max", "balanced", "tfidf", 42])
    state.append([1, None, 2, "nb", "max", "balanced", "tfidf", 42])
    assert_state(db, state, columns)
    # Pending only returns 0 since the previous record was not for user id = 2
    assert pending["record_id"].to_list() == [0]

    # record_id 2 is the top ranked not in results. It's not grouped.
    pending = db.query_top_ranked()
    state.append([2, None, None, "nb", "max", "balanced", "tfidf", 42])
    assert_state(db, state, columns)
    assert pending["record_id"].to_list() == [5, 0, 2]

    # record_id 4 is the top ranked not in results. It's grouped with record_id 3.
    # The grouped records end up in the results table in the same order as they are in
    # the records table, to 3 comes before 4.
    pending = db.query_top_ranked(3)
    state.append([3, None, 3, "nb", "max", "balanced", "tfidf", 42])
    state.append([4, None, 3, "nb", "max", "balanced", "tfidf", 42])
    assert_state(db, state, columns)
    assert pending["record_id"].to_list() == [3]


def test_update(db):
    records = [
        Record(0, "foo"),
        Record(1, "foo"),
        Record(2, "foo"),
    ]
    db.input.add_records(records)
    groups = [(0, 0), (0, 1)]
    db.input.set_groups(groups)
    db.label_record(record_id=0, label=0, tags="foo", user_id=0)
    db.label_record(record_id=2, label=1, tags="bar", user_id=1)

    state = [[0, 0, "foo", 0], [1, 0, "foo", 0], [2, 1, "bar", 1]]
    changes_state = []
    # Update everything, grouped record.
    db.update_result(record_id=0, label=1, tags="foofoo", user_id=2)
    state[0] = [0, 1, "foofoo", 2]
    state[1] = [1, 1, "foofoo", 2]
    assert_state(db, state, columns=["record_id", "label", "tags", "user_id"])
    changes_state.append([0, 0, 0])
    changes_state.append([1, 0, 0])
    assert_changes_state(db, changes_state)

    # Update everything, non-grouped record.
    db.update_result(record_id=2, label=0, tags="barbar", user_id=3)
    state[2] = [2, 0, "barbar", 3]
    assert_state(db, state, columns=["record_id", "label", "tags", "user_id"])
    changes_state.append([2, 1, 1])
    assert_changes_state(db, changes_state)

    # Update only label
    db.update_result(record_id=1, label=0)
    state[0] = [0, 0, "foofoo", 2]
    state[1] = [1, 0, "foofoo", 2]
    assert_state(db, state, columns=["record_id", "label", "tags", "user_id"])
    changes_state.append([0, 1, 2])
    changes_state.append([1, 1, 2])
    assert_changes_state(db, changes_state)

    # Update only tags
    db.update_result(record_id=2, tags="barbarbar")
    state[2] = [2, 0, "barbarbar", 3]
    assert_state(db, state, columns=["record_id", "label", "tags", "user_id"])
    assert_changes_state(db, changes_state)

    # Update tags check user_id is not changed.
    db.update_result(record_id=0, tags="foofoofoo", user_id=4)
    state[0] = [0, 0, "foofoofoo", 2]
    state[1] = [1, 0, "foofoofoo", 2]
    assert_state(db, state, columns=["record_id", "label", "tags", "user_id"])
    assert_changes_state(db, changes_state)


def test_update_note(db):
    records = [
        Record(0, "foo"),
        Record(1, "foo"),
        Record(2, "foo"),
    ]
    db.input.add_records(records)
    db.input.set_groups([(0, 0), (0, 1)])
    db.label_record(0, 0)
    db.label_record(2, 1)

    db.update_note(0, "note0")
    assert db.get_results_table(columns=["note"], groups=True)["note"].replace(
        [pd.NA], None
    ).to_list() == ["note0", "note0", None]
    assert db.get_decision_changes().empty

    db.update_note(2, "note2")
    assert db.get_results_table(columns=["note"], groups=True)["note"].replace(
        [pd.NA], None
    ).to_list() == ["note0", "note0", "note2"]
    assert db.get_decision_changes().empty

    db.update_note(1, None)
    assert db.get_results_table(columns=["note"], groups=True)["note"].replace(
        [pd.NA], None
    ).to_list() == [None, None, "note2"]
    assert db.get_decision_changes().empty


def test_delete_labeling_data(db):
    records = [
        Record(0, "foo"),
        Record(1, "foo"),
        Record(2, "foo"),
        Record(3, "foo"),
        Record(4, "foo"),
    ]
    db.input.add_records(records)
    groups = [(0, 0), (0, 1), (3, 3), (3, 4)]
    db.input.set_groups(groups)
    db.label_record(record_id=0, label=0)
    db.label_record(record_id=2, label=1)
    db.label_record(record_id=3, label=0)
    assert_changes_state(db, [])

    db.delete_result(0)
    assert_state(db, state=[[2, 1], [3, 0], [4, 0]], columns=["record_id", "label"])
    assert_changes_state(db, [[0, 0, None], [1, 0, None]])
    db.delete_result(2)
    assert_state(db, state=[[3, 0], [4, 0]], columns=["record_id", "label"])
    assert_changes_state(db, [[0, 0, None], [1, 0, None], [2, 1, None]])
    db.delete_result(4)
    assert_state(db, state=[], columns=["record_id", "label"])
    assert_changes_state(
        db, [[0, 0, None], [1, 0, None], [2, 1, None], [3, 0, None], [4, 0, None]]
    )


def test_get_results_table_columns(db_with_data):
    assert list(
        db_with_data.get_results_table(columns=["querier", "training_set"]).columns
    ) == [
        "querier",
        "training_set",
    ]


@pytest.mark.parametrize(
    "kwargs,expected",
    [
        # Default: priors=True, pending=False, grouped=False
        ({}, [0, 2, 5, 3]),
        # priors=False, pending=False, grouped=False
        ({"priors": False}, [5, 3]),
        # priors=True, pending=True, grouped=False
        ({"pending": True}, [0, 2, 5, 3, 6, 8]),
        # priors=False, pending=True, grouped=False
        ({"priors": False, "pending": True}, [5, 3, 6, 8]),
        # priors=True, pending=False, grouped=True
        ({"groups": True}, [0, 1, 2, 5, 3, 4]),
        # priors=False, pending=False, grouped=True
        ({"priors": False, "groups": True}, [5, 3, 4]),
        # priors=True, pending=True, grouped=True
        ({"pending": True, "groups": True}, [0, 1, 2, 5, 3, 4, 6, 7, 8]),
        # priors=False, pending=True, grouped=True
        ({"priors": False, "pending": True, "groups": True}, [5, 3, 4, 6, 7, 8]),
    ],
)
def test_get_results_table(db_with_data, kwargs, expected):
    assert (
        db_with_data.get_results_table(["record_id"], **kwargs)["record_id"].to_list()
        == expected
    )


def test_get_priors(db_with_data):
    assert db_with_data.get_priors()["record_id"].to_list() == [0, 2]


def test_get_pool(db_with_data):
    assert db_with_data.get_pool().to_list() == [11, 9]


def test_get_unlabeled(db_with_data):
    # By default, returns only group representatives.
    assert db_with_data.get_unlabeled().to_list() == [6, 8, 11, 9]
    # With groups=True, returns all records in each unlabeled group.
    assert db_with_data.get_unlabeled(groups=True).to_list() == [6, 7, 8, 11, 9, 10]


def test_get_pending(db_with_data):
    assert db_with_data.get_pending()["record_id"].to_list() == [6, 8]
    assert db_with_data.get_pending(user_id=1)["record_id"].to_list() == [6]
    assert db_with_data.get_pending(user_id=2)["record_id"].to_list() == [8]
    assert db_with_data.get_pending(user_id=3)["record_id"].to_list() == []


def test_results_missing_text_values_are_none(db_with_data):
    # Priors have no classifier while labeled records do. pandas 3 reads such
    # a mixed text column with NaN for the missing values, which is not valid
    # JSON and breaks the API responses.
    db_with_data.update_note(5, "a note")
    db_with_data.update_result(5, label=0, tags=[{"id": "t", "values": []}])
    frames = [
        db_with_data.get_results_table(),
        db_with_data.get_results_table(columns=["record_id", "classifier", "note"]),
        db_with_data.get_priors(),
        db_with_data.get_pending(),
        db_with_data.get_results_record(0),
    ]
    for df in frames:
        json.dumps(df.to_dict("records"), allow_nan=False)

    priors = db_with_data.get_priors()
    assert priors["classifier"].to_list() == [None, None]
    assert priors["tags"].to_list() == [None, None]


def test_exist_new_labeled_records(db):
    records = [
        Record(0, "foo"),
        Record(1, "foo"),
        Record(2, "foo"),
        Record(3, "foo"),
        Record(4, "foo"),
        Record(5, "foo"),
    ]
    db.input.add_records(records)
    db.input.set_groups([(0, 0), (0, 1), (3, 3), (3, 4)])
    assert not db.exist_new_labeled_records
    db.label_record(0, 1)
    db.label_record(5, 0)
    assert db.exist_new_labeled_records
    db.add_last_ranking([3, 4, 2], "nb", "max", "balanced", "tfidf", 2)
    assert not db.exist_new_labeled_records
    db.label_record(2, 1)
    assert db.exist_new_labeled_records
    db.add_last_ranking([3, 4], "nb", "max", "balanced", "tfidf", 3)
    assert not db.exist_new_labeled_records
    db.label_record(4, 0)
    assert db.exist_new_labeled_records


def test_last_ranking_self_heal_missing_table(db):
    """A lost last_ranking table is recreated instead of crashing reads/writes.

    An interrupted write could previously drop the table without recreating it,
    leaving every reader crashing with "no such table: last_ranking".
    """
    records = [Record(0, "foo"), Record(1, "foo"), Record(2, "foo")]
    db.input.add_records(records)

    # Simulate the broken state: the table was dropped but never recreated.
    db._conn.execute("DROP TABLE last_ranking")
    db._conn.commit()

    # Reads recover gracefully instead of raising "no such table".
    assert db.get_last_ranking_table().empty
    assert not db.exist_new_labeled_records

    # The next training round repopulates the table.
    db.add_last_ranking([2, 0, 1], "nb", "max", "balanced", "tfidf", 2)
    assert db.get_last_ranking_table()["record_id"].to_list() == [2, 0, 1]


def test_add_last_ranking_int64_record_ids_stored_as_integer(db):
    """A pandas Int64 ranking must be stored as INTEGER, not a raw-bytes BLOB.

    ``_fill_last_ranking`` reads the record_id column back from the store, which
    is a nullable pandas ``Int64`` Series, and passes its ``.values`` to
    ``add_last_ranking``. ``_write_last_ranking`` then iterates that column with
    ``itertuples``, which yields ``numpy.int64`` scalars for an ``Int64`` column
    (unlike a plain numpy ``int64`` column, which yields Python ``int``). Without
    the numpy sqlite3 adapters registered in ``asreview.database.store``, sqlite3
    falls back to the buffer protocol and writes each scalar as 8 raw bytes,
    silently corrupting the record_id/ranking columns. The other
    ``add_last_ranking`` tests all pass plain Python lists, so they never exercise
    this path.
    """
    records = [Record(0, "foo"), Record(1, "foo"), Record(2, "foo")]
    db.input.add_records(records)

    # Same path as _fill_last_ranking: record_id read back as a nullable Int64
    # Series whose .values yields numpy.int64 scalars via itertuples.
    ranked_record_ids = db.input["record_id"].values
    assert db.input["record_id"].dtype == "Int64"
    db.add_last_ranking(ranked_record_ids, None, "top_down", None, None)

    # The stored columns must have INTEGER affinity, not BLOB.
    stored_types = db._conn.execute(
        "SELECT typeof(record_id), typeof(ranking) FROM last_ranking"
    ).fetchall()
    assert all(types == ("integer", "integer") for types in stored_types)

    # And the values must round-trip instead of coming back as raw bytes.
    table = db.get_last_ranking_table()
    assert table["record_id"].to_list() == [0, 1, 2]
    assert db.query_top_ranked()["record_id"].to_list() == [0]


def test_add_last_ranking_lock_keeps_previous_ranking(db):
    """A locked database rolls back, leaving the previous ranking intact.

    The write must never leave the table dropped: if the lock can't be acquired,
    the transaction rolls back and the previously stored ranking survives.
    """
    records = [Record(0, "foo"), Record(1, "foo"), Record(2, "foo")]
    db.input.add_records(records)
    db.add_last_ranking([2, 0, 1], "nb", "max", "balanced", "tfidf", 2)
    assert db.get_last_ranking_table()["record_id"].to_list() == [2, 0, 1]

    # Hold a write lock from a second connection so the write below can't proceed.
    blocker = sqlite3.connect(str(db.fp))
    blocker.execute("BEGIN IMMEDIATE")
    try:
        # Fail fast instead of waiting the default 5s busy-timeout.
        db._conn.execute("PRAGMA busy_timeout = 100")
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            db.add_last_ranking([0, 1, 2], "nb", "max", "balanced", "tfidf", 3)
    finally:
        blocker.rollback()
        blocker.close()

    # The table still exists with the previous ranking (rollback, not a drop).
    assert db.get_last_ranking_table()["record_id"].to_list() == [2, 0, 1]


def _downgrade_decision_changes(db_path):
    """Replace the decision_changes table with the old v2 schema.

    Old v2 projects had (record_id, new_label, time) instead of the current
    (record_id, label, time, user_id).
    """
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("DROP TRIGGER IF EXISTS trg_results_delete")
    cur.execute("DROP TRIGGER IF EXISTS trg_results_label_update")
    cur.execute("DROP TABLE decision_changes")
    cur.execute(
        """CREATE TABLE decision_changes
        (record_id INTEGER, new_label INTEGER, time FLOAT)"""
    )
    cur.execute("INSERT INTO decision_changes VALUES (1, 0, 100.0)")
    conn.commit()
    conn.close()


def test_fix_old_v2_decision_changes_schema(tmpdir):
    """Opening a database with old v2 decision_changes schema fixes it."""
    db_path = Path(tmpdir, "test.db")

    with asr.Database(db_path) as db:
        db.create_tables()
    _downgrade_decision_changes(db_path)

    with asr.Database(db_path) as db:
        db._is_valid()

        cur = db._conn.cursor()
        columns = [row[1] for row in cur.execute("PRAGMA table_info(decision_changes)")]
        assert "label" in columns
        assert "new_label" not in columns
        assert "user_id" in columns

        # Verify existing data was preserved
        rows = cur.execute(
            "SELECT record_id, label, time, user_id FROM decision_changes"
        ).fetchall()
        assert rows == [(1, 0, 100.0, None)]


def test_fix_old_v2_decision_changes_triggers_work(tmpdir):
    """After schema fix, triggers that reference the label column work."""
    db_path = Path(tmpdir, "test.db")

    with asr.Database(db_path) as db:
        db.create_tables()
        records = [Record(0, "foo"), Record(1, "foo")]
        db.input.add_records(records)
    _downgrade_decision_changes(db_path)

    with asr.Database(db_path) as db:
        db._is_valid()
        db._set_results_changes_triggers()

        db.label_record(0, 1)
        db.label_record(1, 0)

        # Change a label — this triggers an INSERT into decision_changes
        db.update_result(0, label=0)

        changes = db.get_decision_changes()
        # The old migrated row plus the new trigger-inserted row
        assert len(changes) == 2
        assert changes.iloc[1]["record_id"] == 0
        assert changes.iloc[1]["label"] == 1  # old label preserved by trigger


@pytest.mark.parametrize("reader", ["get_pool", "get_unlabeled", "query_top_ranked"])
def test_recover_missing_ranking_from_each_reader(db, reader):
    db.input.add_records([Record(0, "A"), Record(1, "B"), Record(2, "C")])
    db.label_record(0, 1)
    db._conn.execute("DROP TABLE last_ranking")
    db._conn.commit()

    # The first caller after an interrupted write must be safe: it need not
    # have called get_last_ranking_table first.
    if reader == "query_top_ranked":
        with pytest.raises(ValueError, match="Failed to query top ranked record"):
            db.query_top_ranked()
    elif reader == "get_unlabeled":
        assert db.get_unlabeled().to_list() == [1, 2]
    else:
        assert db.get_pool().empty

    assert db.get_last_ranking_table().empty
    assert db.get_results_table()["label"].to_list() == [1]
    db.add_last_ranking([2, 1, 0], "nb", "max", "balanced", "tfidf", 1)
    assert db.get_pool().to_list() == [2, 1]
    assert db.query_top_ranked()["record_id"].to_list() == [2]


def test_get_unlabeled_includes_unranked_records_after_ranking_loss(db):
    db.input.add_records([Record(i, str(i)) for i in range(5)])
    db.input.set_groups([(0, 0), (0, 1), (3, 3), (3, 4)])
    db.label_record(0, 1)
    db.add_last_ranking([3], "nb", "max", "balanced", "tfidf", 1)

    # Keep ranked records in ranking order; include previously unranked
    # records (and duplicate group members when requested) for export.
    assert db.get_unlabeled().to_list() == [3, 2]
    assert db.get_unlabeled(groups=True).to_list() == [3, 2, 4]
