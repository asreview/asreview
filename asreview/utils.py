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

__all__ = []

import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import urlopen

try:
    import tomllib
except ImportError:
    import tomli as tomllib

import numpy as np


def _get_filename_from_url(url):
    if not _is_url(url):
        raise ValueError(f"'{url}' is not a valid URL.")

    if Path(urlparse(url).path).suffix:
        return Path(urlparse(url).path).name
    else:
        try:
            return urlopen(url).headers.get_filename()
        except HTTPError as err:
            # 308 (Permanent Redirect) not supported
            # See https://bugs.python.org/issue40321
            if err.code == 308:
                return _get_filename_from_url(err.headers.get("Location"))
            else:
                raise


def _format_to_str(obj):
    """Create string from object, concatenate if list."""

    if isinstance(obj, str):
        return obj
    elif isinstance(obj, list):
        return " ".join(obj)
    elif obj is None or np.isnan(obj):
        return ""
    else:
        return str(obj)


def _is_url(url):
    """Check if object is a valid url."""
    try:
        result = urlparse(url)
        return all(
            getattr(result, x) not in [b"", ""] for x in ["scheme", "netloc", "path"]
        )
    except Exception:
        return False


def _is_binary_config_loader(load):
    """Return whether ``load`` is ``tomllib.load`` or ``tomli.load``.

    Both readers require a binary file. ``tomli`` is optional (the Python
    3.10 stand-in for ``tomllib``) and may be absent.
    """
    if load is None:
        return False
    if load is tomllib.load:
        return True
    try:
        import tomli
    except ImportError:
        return False
    return load is tomli.load


def _read_config_file(file_name, load=None):
    """Read a JSON or TOML configuration file.

    Parameters
    ----------
    file_name: str, Path
        Path to the configuration file.
    load: callable, optional
        Reader called with the open file handle. When omitted, ``.json``
        files are read with ``json.load`` and ``.toml`` files with
        ``tomllib.load``. The file is opened in binary mode for that
        default TOML reader and when ``load`` is ``tomllib.load`` or
        ``tomli.load``. Any other loader receives a text-mode handle.

    Returns
    -------
    dict
        Parsed configuration.
    """
    try:
        suffix = Path(file_name).suffix
    except TypeError:
        # An integer file descriptor has no suffix; only an explicit loader
        # can say how to read it.
        if load is None:
            raise
        suffix = ""
    if _is_binary_config_loader(load) or (load is None and suffix == ".toml"):
        mode = "rb"
    else:
        mode = "r"
    with open(file_name, mode) as f:
        if load is not None:
            return load(f)
        if suffix == ".json":
            return json.load(f)
        elif suffix == ".toml":
            return tomllib.load(f)
        else:
            raise ValueError(f"Unsupported file format: {suffix}")
