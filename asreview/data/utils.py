import re
import unicodedata

import numpy as np
import pandas as pd
from rispy import LIST_TYPE_TAGS
from rispy import TAG_KEY_MAPPING

# When using a method like `pd.Series.replace` Pandas 2 tries to infer the new data
# type of the series after the replacement. Pandas 3 only does this if you explicitly
# call pd.Series.infer_objects. On Pandas 2 we opt in to that behavior, which also
# silences the deprecation warnings. Pandas 3 deprecates the option itself.
if int(pd.__version__.split(".")[0]) < 3:
    pd.set_option("future.no_silent_downcasting", True)

# Character used to join items in a list when converting lists to string.
LIST_JOIN_CHAR = ";"

RIS_LIST_COLUMNS = [TAG_KEY_MAPPING[list_type_tag] for list_type_tag in LIST_TYPE_TAGS]
PANDAS_CSV_MAX_CELL_LIMIT = 131072


def _clean_text(text):
    """Normalize text for duplicate detection.

    Removes whitespace and punctuation, lowercases, and strips accents and
    ligatures (e.g. é -> e, fi ligature -> fi). Letters and digits of all
    scripts are kept, so non-Latin text isn't reduced to an empty string.
    """
    if not text:
        return ""
    text = unicodedata.normalize("NFKD", text)
    text = text.lower()
    # Keep only letters and digits. This removes punctuation, whitespace, and the
    # combining marks left over from the NFKD decomposition.
    return "".join(char for char in text if char.isalnum())


# Matches copyright/license notices that commonly appear at the end of abstracts.
# Only applied to the last 300 characters to avoid false positives mid-text.
_COPYRIGHT_RE = re.compile(
    r"(?:"
    r"©"
    r"|\bcopyright\b"
    r"|\ball\s+rights\s+reserved\b"
    r"|\bpublished\s+by\s+\w"
    r"|\bcreative\s+commons\b"
    r"|\bcc\s+by\b"
    r"|\bcrown\s+copyright\b"
    r"|\bopen\s+access\s+article\b"
    r").*",
    re.IGNORECASE | re.DOTALL,
)


def _strip_copyright(text):
    """Strip copyright/license notices from the end of an abstract."""
    if not text:
        return text
    tail_start = max(0, len(text) - 300)
    tail = text[tail_start:]
    m = _COPYRIGHT_RE.search(tail)
    if m:
        return text[: tail_start + m.start()].rstrip()
    return text


# Default feature extractor for identifying groups of records.
DEFAULT_EXTRACTORS = (
    lambda record: _clean_text(record.title),
    lambda record: _clean_text(_strip_copyright(record.abstract)),
)


def duplicated(df, pid="doi"):
    """Return boolean Series denoting duplicate rows.

    Identify duplicates based on titles and abstracts and if available,
    on a persistent identifier (PID) such as the Digital Object Identifier
    (`DOI <https://www.doi.org/>`_).

    Parameters
    ----------
    df : pd.DataFrame or DataStore
        Dataframe containing columns 'title', 'abstract' and optionally a column
        containing identifiers of type `pid`.
    pid: string
        Which persistent identifier to use for deduplication.
        Default is 'doi'.

    Returns
    -------
    pandas.Series
        Boolean series for each duplicated rows.
    """
    if pid is not None and pid in df.columns:
        # in case of strings, strip whitespaces and replace empty strings with None
        if pd.api.types.is_string_dtype(df[pid]) or pd.api.types.is_object_dtype(
            df[pid]
        ):
            s_pid = df[pid].str.strip().replace("", None)
            if pid == "doi":
                s_pid = s_pid.str.lower().str.replace(
                    r"^https?://(www\.)?doi\.org/", "", regex=True
                )
        else:
            s_pid = df[pid]

        # save boolean series for duplicates based on persistent identifiers
        s_dups_pid = (s_pid.duplicated()) & (s_pid.notnull())
    else:
        s_dups_pid = None

    # get the texts, clean them and replace empty strings with None

    # a missing title or abstract column counts as empty text
    if "title" not in df.columns:
        s_abstract = pd.Series(df["abstract"]).fillna("")
        s_title = pd.Series("", index=s_abstract.index)
    elif "abstract" not in df.columns:
        s_title = pd.Series(df["title"]).fillna("")
        s_abstract = pd.Series("", index=s_title.index)
    else:
        s_title = pd.Series(df["title"]).fillna("")
        s_abstract = pd.Series(df["abstract"]).fillna("")

    s = (
        (s_title + " " + s_abstract)
        .str.strip()
        .str.replace("[^A-Za-z0-9]", "", regex=True)
        .str.lower()
        .str.strip()
        .replace("", None)
    )

    # save boolean series for duplicates based on titles/abstracts
    s_dups_text = (s.duplicated()) & (s.notnull())

    # final boolean series for all duplicates
    if s_dups_pid is not None:
        s_dups = s_dups_pid | s_dups_text
    else:
        s_dups = s_dups_text

    return s_dups


def convert_ris_list_columns_to_string(df):
    for col in RIS_LIST_COLUMNS:
        if col in df.columns:
            df[col] = (
                df[col]
                .str.join(LIST_JOIN_CHAR)
                .str.slice(stop=PANDAS_CSV_MAX_CELL_LIMIT)
            )
    return df


def convert_value_to_list(value):
    """Convert a value to a list."""
    if isinstance(value, list):
        return value
    elif isinstance(value, np.ndarray):
        return value.tolist()
    elif pd.isna(value):
        return []
    elif isinstance(value, str):
        return value.split(LIST_JOIN_CHAR)
    else:
        raise ValueError(
            f"value should be of type `list`, `np.ndarray` or `str`. Value: {value}"
        )


def convert_value_to_int(value):
    if pd.api.types.is_integer(value):
        return int(value)
    elif pd.isna(value):
        return None
    elif pd.api.types.is_number(value) and int(value) == value:
        return int(value)
    elif isinstance(value, str):
        try:
            return int(value)
        except ValueError as e:
            raise ValueError(
                f"value should be an integer but is a string. Value: {value}"
            ) from e
    else:
        raise ValueError(
            f"value should be an integer. Value: {value}; type: {type(value)}"
        )


def standardize_included_label(value):
    replacement_dict = {
        "": None,
        pd.NA: None,
        np.nan: None,
        "0": 0,
        "1": 1,
        "yes": 1,
        "no": 0,
        "y": 1,
        "n": 0,
    }
    if value in replacement_dict:
        return replacement_dict[value]
    else:
        return value


def identify_groups(s):
    """
    Identify groups of duplicate values.

    Parameters
    ----------
    s : Iterable[Hashable]
        Iterable of items for which to identify the groups.

    Returns
    -------
    list[tuple[int, int]]
        A list where each element corresponds to an input element and is a tuple:
        (first_occurrence_index, current_index).

    Examples
    --------
    >>> s = ["a", "b", "a", "c", "b"]
    >>> find_duplicate_groups(s)
    [(0, 0), (1, 1), (0, 2), (3, 3), (1, 4)]
    """
    first_seen = {}
    groups = []
    for idx, item in enumerate(s):
        groups.append((first_seen.setdefault(item, idx), idx))
    return groups


def identify_record_groups(records, feature_extractors=DEFAULT_EXTRACTORS):
    """Identify groups of duplicate records.

    Parameters
    ----------
    records : Iterable[Record]
        Records in which to identify groups.
    feature_extractors : Sequence[Callable[[Record], Hashable], optional
        List of functions that extract a feature from a record.

    Returns
    -------
    list[tuple[int, int]]
        A list of tuples `(group_id, record_id)`, where two records get the same value
        for `group_id` if they have identical features.
    """
    records = list(records)

    # Records without any features (e.g. no title and no abstract) can't be
    # recognized as duplicates. Give each of them a unique key so they don't all
    # end up in one group.
    features = []
    for idx, record in enumerate(records):
        feature = tuple(extractor(record) for extractor in feature_extractors)
        if all(value is None or value == "" for value in feature):
            feature = ("__no_features__", idx)
        features.append(feature)
    groups = identify_groups(features)
    index_to_id = [record.record_id for record in records]
    return [
        (index_to_id[group_id], index_to_id[record_id])
        for (group_id, record_id) in groups
    ]
