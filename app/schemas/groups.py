from __future__ import annotations

from pydantic import BaseModel, Field


class GroupCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    subject: str = Field(default="Компьютерные сети", max_length=255)
    semester: str | None = Field(default=None, max_length=120)


class GroupSpreadsheetUpdate(BaseModel):
    public_url: str | None = None
    sheet_name: str | None = None


class AssignTeacherRequest(BaseModel):
    teacher_id: int


class GroupOut(BaseModel):
    id: int
    name: str
    subject: str
    semester: str
    is_active: bool
    students_count: int = 0
    yandex_public_url: str | None = None
    yandex_disk_path: str | None = None


class AssignStudentRequest(BaseModel):
    user_id: int


class GroupRename(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class StudentMove(BaseModel):
    user_id: int
    source_group_id: int | None
    target_group_id: int | None
