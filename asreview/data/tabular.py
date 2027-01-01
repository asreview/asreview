# Copyright 2019-2025 The ASReview Authors. All Rights Reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

__all__ = ["CSVReader"]


from typing import ClassVar

import pandas as pd
from pandas.io.common import get_handle

from asreview.data.base import BaseReader
from asreview.data.record import Record


class CSVReader(BaseReader):
    """CVS file reader."""

    read_format: ClassVar[list[str]] = [".csv", ".tab", ".tsv"]
    write_format: ClassVar[list[str]] = [".csv", ".tsv", ".xlsx"]

    mime_types: ClassVar[dict[str, list[str]]] = {
        "text/csv": [".csv"],
        "text/tab-separated-values": [".tsv", ".tab"],
        "text/plain": [".csv", ".tsv", ".tab"],
    }

    @classmethod
    def read_data(cls, fp):
        """Import dataset.

        Parameters
        ----------
        fp: str, pathlib.Path
            File path to the CSV file.

        Returns
        -------
        list:
            List with entries.
        """
        start = fp.tell() if hasattr(fp, "seekable") and fp.seekable() else None
        for encoding in ["utf-8-sig", "ISO-8859-1"]:
            try:
                with get_handle(
                    fp, "r", encoding=encoding, compression="infer"
                ) as handles:
                    stream = handles.handle
                    sep = cls._single_column_separator(stream)
                    return pd.read_csv(stream, sep=sep, engine="python")
            except UnicodeDecodeError:
                if start is not None:
                    fp.seek(start)

        raise UnicodeDecodeError("The encoding of the file is not supported.")

    @classmethod
    def _single_column_separator(cls, stream):
        # Without a delimiter, the sniffer can split "title" on "t".
        # Keep automatic detection unless the entire header names one field.
        if not hasattr(stream, "seekable") or not stream.seekable():
            return None

        start = stream.tell()
        header = next((line for line in stream if line.strip()), "")
        stream.seek(start)
        # Preserve tabs, which may delimit an unnamed column.
        name = header.lstrip("\ufeff").strip(" \r\n").strip('"').strip(" ").lower()
        if any(
            name in cls.__alternative_column_names__[field]
            for field in ("title", "abstract")
        ):
            # A NUL delimiter keeps punctuation in the text, even when a
            # comma would otherwise make pandas infer an implicit index.
            return "\0"
        return None


class CSVWriter:
    """CSV file writer."""

    name = "csv"
    label = "CSV (UTF-8)"
    write_format = ".csv"

    @classmethod
    def write_data(cls, df, fp, sep=","):
        """Export dataset.

        Parameters
        ----------
        df: pandas.Dataframe
            Dataframe of all available record data.
        fp: str, NoneType
            Filepath or None for buffer.
        sep: str
            Seperator of the file.

        Returns
        -------
        CSV file
            Dataframe of all available record data.
        """
        return df.to_csv(fp, sep=sep, index=True, date_format="%Y-%m-%d %H:%M:%S")


class ExcelReader(BaseReader):
    """Excel file reader."""

    read_format: ClassVar[list[str]] = [".xlsx"]
    write_format: ClassVar[list[str]] = [".csv", ".tsv", ".xlsx"]

    mime_types: ClassVar[dict[str, list[str]]] = {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": [".xlsx"],
    }

    @classmethod
    def read_data(cls, fp):
        """Import dataset.

        Parameters
        ----------
        fp: str, pathlib.Path
            File path to the Excel file (.xlsx).

        Returns
        -------
        list:
            List with entries.
        """
        try:
            dfs = pd.read_excel(fp, sheet_name=None)
        except UnicodeDecodeError:
            dfs = pd.read_excel(fp, sheet_name=None, encoding="ISO-8859-1")

        best_sheet = None
        sheet_obj_val = -1
        wanted_columns = Record.get_columns()
        for col_names in cls.__alternative_column_names__.values():
            wanted_columns.extend(col_names)

        for sheet_name in dfs:
            col_names = {col.lower() for col in list(dfs[sheet_name])}
            obj_val = len(col_names & set(wanted_columns))
            if obj_val > sheet_obj_val:
                sheet_obj_val = obj_val
                best_sheet = sheet_name

        return dfs[best_sheet]


class ExcelWriter:
    """Excel file writer."""

    name = "xlsx"
    label = "Excel"
    write_format = ".xlsx"

    @classmethod
    def write_data(cls, df, fp):
        """Export dataset.

        Parameters
        ----------
        df: pandas.Dataframe
            Dataframe of all available record data.
        fp: str, NoneType
            Filepath or None for buffer.

        Returns
        -------
        Excel file
            Dataframe of all available record data.
        """
        return df.to_excel(fp, index=True, engine="openpyxl")


class TSVWriter:
    """TSV file writer."""

    name = "tsv"
    label = "TSV (UTF-8)"
    write_format = ".tsv"

    @classmethod
    def write_data(cls, df, fp, sep="\t"):
        """Export dataset.

        Parameters
        ----------
        df: pandas.Dataframe
            Dataframe of all available record data.
        fp: str, NoneType
            Filepath or None for buffer.
        sep: str
            Seperator of the file.

        Returns
        -------
        TSV file
            Dataframe of all available record data.
        """
        return df.to_csv(fp, sep=sep, index=True, date_format="%Y-%m-%d %H:%M:%S")
