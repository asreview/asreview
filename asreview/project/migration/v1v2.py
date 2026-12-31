import json
import os
import sqlite3
from dataclasses import asdict
from pathlib import Path
from uuid import uuid4

import pandas

from asreview._version import __version__
from asreview.data.loader import _get_reader
from asreview.models.models import get_ai_config
from asreview.project.migration.legacy_v2.record import Record as RecordV2
from asreview.project.migration.legacy_v2.sqlstate import SQLiteState
from asreview.project.migration.legacy_v2.store import DataStore


def _project_config_converter_v1_v2(project_json):
    # Convert the project config from version 1 to version 2.
    # This is a helper function for the main migration function.

    project_json["version"] = __version__
    project_json["project_file_version"] = 2
    project_json.pop("datetimeCreated", None)
    project_json.pop("description", None)
    project_json.pop("authors", None)

    if project_json["mode"] == "explore":
        project_json["mode"] = "oracle"

    for i, _ in enumerate(project_json["reviews"]):
        del project_json["reviews"][i]["start_time"]
        try:
            del project_json["reviews"][i]["end_time"]
        except KeyError:
            pass

        # fix projects with training errors
        if project_json["reviews"][i]["status"] == "error":
            project_json["reviews"][i]["status"] = "review"

    return project_json


def _project_data_converter_v1_v2(project_config, project_folder):
    fp_data = Path(project_folder, "data", project_config["dataset_path"])

    dataset_id = uuid4().hex
    reader = _get_reader(fp_data)
    records = reader.read_records(fp_data, dataset_id=dataset_id, record_cls=RecordV2)

    data_store = DataStore(Path(project_folder, "data_store.db"))
    data_store.create_tables()
    data_store.add_records(records=records)

    project_config["datasets"] = [{"id": dataset_id, "name": fp_data.name}]
    del project_config["dataset_path"]


def _to_unix_seconds(s):
    """Convert datetime strings to Unix seconds with microsecond precision."""
    # Version 1 left out the fraction if the microseconds were zero, so the format can
    # differ per value. "ISO8601" fails on the 0 in projects converted from version 0.
    times = pandas.to_datetime(s, format="mixed")
    # Pin the unit: pandas 3 infers it (microseconds for these strings), where
    # pandas 2 always used nanoseconds.
    return times.dt.as_unit("ns").astype("int64") // int(1e3) / int(1e6)


def _project_state_converter_v1_v2(review_path):
    sqlstate = SQLiteState(Path(review_path, "results.db"))
    sqlstate.create_tables()

    conn = sqlite3.connect(Path(review_path, "results.sql"))

    df_results = pandas.read_sql_query(
        "SELECT * FROM results WHERE label is not NULL", conn
    ).rename(
        columns={
            "notes": "note",
            "query_strategy": "querier",
            "balance_strategy": "balancer",
            "feature_extraction": "feature_extractor",
        }
    )
    df_results["tags"] = "[]"
    df_results["user_id"] = None
    df_results["time"] = _to_unix_seconds(df_results["labeling_time"])
    df_results["querier"] = df_results["querier"].replace("prior", None)
    del df_results["labeling_time"]
    sqlstate._replace_results_from_df(df_results)

    df_last_ranking = pandas.read_sql_query("SELECT * FROM last_ranking", conn)

    if not df_last_ranking.empty:
        df_last_ranking = df_last_ranking.rename(
            columns={
                "query_strategy": "querier",
                "balance_strategy": "balancer",
                "feature_extraction": "feature_extractor",
            }
        )
        df_last_ranking["time"] = _to_unix_seconds(df_last_ranking["time"])

        sqlstate._replace_last_ranking_from_df(df_last_ranking)

    df_decision_changes = pandas.read_sql_query("SELECT * FROM decision_changes", conn)
    df_decision_changes["time"] = _to_unix_seconds(df_decision_changes["time"])
    df_decision_changes = df_decision_changes.rename(columns={"new_label": "label"})
    # add column user_id
    df_decision_changes["user_id"] = None

    df_decision_changes.to_sql(
        "decision_changes", sqlstate._conn, if_exists="replace", index=False
    )

    conn.close()
    sqlstate.close()

    os.unlink(Path(review_path, "results.sql"))


def _project_model_settings_converter_v1_v2(fp_cycle_metadata):
    with open(fp_cycle_metadata, "w") as f:
        default_model = get_ai_config()
        json.dump(
            {
                "name": default_model["name"],
                "current_value": asdict(default_model["value"]),
            },
            f,
        )


def _migrate(folder):
    """Migrate a project from version 1 to version 2.

    Parameters
    ----------
    folder: str
        The folder of the project to migrate

    Returns
    -------
    None
    """

    fp_project_config = Path(folder, "project.json")

    # update the project config file
    with open(fp_project_config) as f:
        project_config = json.load(f)

    project_config = _project_config_converter_v1_v2(project_config)

    # remove the project.json.lock file
    try:
        os.unlink(Path(folder, "project.json.lock"))
    except FileNotFoundError:
        pass

    # remove all pickle files
    for file in Path(folder).glob("*.pickle"):
        file.unlink()

    # update the data file
    _project_data_converter_v1_v2(project_config, folder)

    with open(fp_project_config, "w") as f:
        json.dump(project_config, f)

    # update the state file
    for review in project_config["reviews"]:
        _project_state_converter_v1_v2(Path(folder, "reviews", review["id"]))

        # Update the model settings file
        _project_model_settings_converter_v1_v2(
            Path(folder, "reviews", review["id"], "settings_metadata.json"),
        )
