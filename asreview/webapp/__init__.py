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

from flask_sqlalchemy import SQLAlchemy

from asreview.webapp.utils import asreview_path
from asreview.webapp.utils import get_project_path
from asreview.webapp.utils import get_projects

# this is a global variable for accessing the database. Connections are
# checked before use, so a restarted database server doesn't fail requests on
# stale connections. SQLALCHEMY_ENGINE_OPTIONS in the config overrides this.
DB = SQLAlchemy(engine_options={"pool_pre_ping": True})


__all__ = [
    "asreview_path",
    "get_project_path",
    "get_projects",
]
