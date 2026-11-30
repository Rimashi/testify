from __future__ import annotations

from pydantic import BaseModel
from typing import Literal


class RoleUpdate(BaseModel):
    role: Literal["student", "teacher", "admin"]


class GroupUpdate(BaseModel):
    group_id: int | None = None


class GroupTeacherUpdate(BaseModel):
    teacher_id: int | None = None
