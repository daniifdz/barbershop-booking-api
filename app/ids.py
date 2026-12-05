from typing import Annotated

from fastapi import Path, Query
from pydantic import Field

MAX_ID = 2147483647 

PathId = Annotated[int, Path(gt=0, le=MAX_ID)]
QueryId = Annotated[int, Query(gt=0, le=MAX_ID)]
BodyId = Annotated[int, Field(gt=0, le=MAX_ID)]