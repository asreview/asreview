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

import warnings
from importlib.metadata import EntryPoints
from importlib.metadata import entry_points


def _dedupe_entry_points(group, found):
    """Drop entry points that repeat the same name and value.

    A second copy of the same distribution, such as a stale install left
    on the path, registers those entry points again. The copies are
    interchangeable, so one of each is enough. Entry points that share a
    name but point at different objects are kept.
    """
    unique = []
    seen = set()
    duplicates = []
    for entry_point in found:
        identity = (entry_point.name, entry_point.value)
        if identity in seen:
            duplicates.append(entry_point)
            continue
        seen.add(identity)
        unique.append(entry_point)

    if duplicates:
        names = ", ".join(dict.fromkeys(entry_point.name for entry_point in duplicates))
        warnings.warn(
            f"Ignoring {len(duplicates)} duplicate entry point(s) in group "
            f"'{group}' with the same name and value ({names}). This usually "
            "means more than one copy of a distribution is installed.",
            UserWarning,
            stacklevel=2,
        )
    return EntryPoints(unique)


def extensions(group):
    """Get the extension class from an entry point.

    Parameters
    ----------
    group: str
        The group of the extension.

    Returns
    -------
    dict:
        The class corresponding to the extension.
    """

    return _dedupe_entry_points(group, entry_points(group=f"asreview.{group}"))


def get_extension(group, name):
    """Get the extension class from an entry point.

    Parameters
    ----------
    group: str
        The group of the extension.
    name: str
        The name of the extension.

    Returns
    -------
    class:
        The class corresponding to the extension.
    """

    found = extensions(group)
    matches = [entry_point for entry_point in found if entry_point.name == name]

    if len(matches) == 1:
        return matches[0]

    if not matches:
        available = ", ".join(entry_point.name for entry_point in found)
        raise ValueError(
            f"'{name}' not found in group {group}. Available options: {available}."
        )

    details = ", ".join(entry_point.value for entry_point in matches)
    raise ValueError(
        f"Found multiple entry points named '{name}' in group {group}: {details}."
    )


def load_extension(group, name):
    """Load the extension class from an entry point.

    Parameters
    ----------
    group: str
        The group of the extension.
    name: str
        The name of the extension.

    Returns
    -------
    class:
        The class corresponding to the extension.

    """

    return get_extension(group, name).load()
