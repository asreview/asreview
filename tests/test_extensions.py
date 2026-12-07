import importlib
import warnings
from importlib.metadata import EntryPoint
from importlib.metadata import EntryPoints

import pytest

from asreview.data.loader import _get_reader
from asreview.data.ris import RISReader

# asreview/__init__.py binds the name "extensions" to the function, which
# shadows the submodule. import_module returns the module the code actually uses.
extensions_mod = importlib.import_module("asreview.extensions")

_READER_GROUP = "asreview.readers"
_READER_VALUE = "asreview.data:RISReader"


def _entry_point(name, value=_READER_VALUE, group=_READER_GROUP):
    return EntryPoint(name=name, value=value, group=group)


def _entry_points_returning(points):
    """Stand in for importlib.metadata.entry_points, including its filters."""

    def _fake_entry_points(**kwargs):
        group = kwargs.get("group")
        name = kwargs.get("name")
        selected = [
            entry_point
            for entry_point in points
            if (group is None or entry_point.group == group)
            and (name is None or entry_point.name == name)
        ]
        return EntryPoints(selected)

    return _fake_entry_points


def _install(monkeypatch, points):
    # Patch the entry_points name extensions.py imported. Patching
    # importlib.metadata.entry_points would not affect that binding.
    monkeypatch.setattr(extensions_mod, "entry_points", _entry_points_returning(points))


def test_identical_duplicate_entry_points_resolve(monkeypatch):
    """A second copy of the same distribution must not hide the reader."""
    _install(
        monkeypatch,
        [
            _entry_point(".txt"),
            _entry_point(".txt"),
            _entry_point(".ris"),
            _entry_point(".ris"),
        ],
    )

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        entry_point = extensions_mod.get_extension("readers", ".txt")
        readers = extensions_mod.extensions("readers")

    assert entry_point.name == ".txt"
    assert entry_point.value == _READER_VALUE
    assert [item.name for item in readers] == [".txt", ".ris"]
    assert readers.names == {".txt", ".ris"}
    assert readers[".txt"].value == _READER_VALUE
    assert any("duplicate" in str(item.message).lower() for item in caught)


def test_identical_duplicates_do_not_break_reader_lookup(monkeypatch):
    """File import looks readers up by suffix and must accept the duplicate."""
    _install(
        monkeypatch,
        [
            _entry_point(".txt"),
            _entry_point(".txt"),
        ],
    )

    assert _get_reader("example.txt") is RISReader


def test_different_entry_points_with_same_name_raise_multiple(monkeypatch):
    _install(
        monkeypatch,
        [
            _entry_point(".txt", value=_READER_VALUE),
            _entry_point(".txt", value="asreview.data:CSVReader"),
        ],
    )

    with pytest.raises(ValueError) as exc_info:
        extensions_mod.get_extension("readers", ".txt")

    message = str(exc_info.value).lower()
    assert "multiple" in message
    assert "not found" not in message


def test_missing_entry_point_still_says_not_found(monkeypatch):
    _install(monkeypatch, [_entry_point(".ris")])

    with pytest.raises(ValueError, match="not found"):
        extensions_mod.get_extension("readers", ".txt")
