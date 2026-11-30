from __future__ import annotations

import io
import logging
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
from openpyxl import load_workbook
from openpyxl.comments import Comment
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import (
    create_oauth_nonce,
    create_oauth_state,
    decode_oauth_state,
    decrypt_secret,
    encrypt_secret,
    verify_oauth_nonce,
)
from app.db.group_repository import GroupRepository
from app.db.score_repository import ScoreRepository
from app.db.test_repository import TestRepository
from app.db.user_repository import UserRepository
from app.models.entities import User, UserRole, YandexCredential
from app.services.group_service import GroupService


logger = logging.getLogger(__name__)


class YandexService:
    DISK_API = "https://cloud-api.yandex.net/v1/disk"
    OAUTH_AUTHORIZE = "https://oauth.yandex.ru/authorize"
    OAUTH_TOKEN = "https://oauth.yandex.ru/token"

    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self.groups = GroupRepository(db) if db is not None else None
        self.scores = ScoreRepository(db) if db is not None else None
        self.tests = TestRepository(db) if db is not None else None
        self.users = UserRepository(db) if db is not None else None
        self.group_service = GroupService(db) if db is not None else None

    def connect_url(self, actor: User) -> tuple[str, str]:
        if actor.role != UserRole.TEACHER:
            raise AppError("Привязать Яндекс может только преподаватель", 403)
        nonce = create_oauth_nonce()
        state = create_oauth_state(actor.id, nonce)
        return self._oauth_url(state, force_confirm=True), nonce

    def _oauth_url(self, state: str, force_confirm: bool) -> str:
        if not self.settings.yandex_client_id:
            raise AppError("YANDEX_CLIENT_ID не настроен на сервере", 503)
        params = {
            "response_type": "code",
            "client_id": self.settings.yandex_client_id,
            "redirect_uri": self.settings.yandex_redirect_uri,
            "state": state,
        }
        if force_confirm:
            params["force_confirm"] = "yes"
        if self.settings.yandex_scope:
            params["scope"] = self.settings.yandex_scope
        return f"{self.OAUTH_AUTHORIZE}?{urlencode(params)}"

    def handle_callback(
        self, actor: User, code: str, state: str, browser_nonce: str | None
    ) -> dict:
        try:
            state_data = decode_oauth_state(state)
        except Exception as exc:
            raise AppError("Некорректное или просроченное состояние OAuth", 400) from exc

        if state_data.get("purpose") != "link":
            raise AppError("Некорректный сценарий OAuth", 400)
        if state_data.get("user_id") != actor.id:
            raise AppError("OAuth был начат в другой сессии Testify", 400)
        if not verify_oauth_nonce(browser_nonce, state_data.get("nonce_hash", "")):
            raise AppError("OAuth был начат в другом браузере или уже завершён", 400)
        if not actor.is_active or actor.role != UserRole.TEACHER:
            raise AppError("Привязать Яндекс можно только активному преподавателю", 403)

        oauth_data = self._exchange_code(code)
        self._save_credential(actor, oauth_data)
        return {"purpose": "link", "user": actor}

    def _exchange_code(self, code: str) -> dict:
        if not self.settings.yandex_client_id or not self.settings.yandex_client_secret:
            raise AppError("Яндекс OAuth не настроен", 503)
        try:
            with httpx.Client(timeout=20) as client:
                response = client.post(
                    self.OAUTH_TOKEN,
                    data={
                        "grant_type": "authorization_code",
                        "code": code,
                        "client_id": self.settings.yandex_client_id,
                        "client_secret": self.settings.yandex_client_secret,
                        "redirect_uri": self.settings.yandex_redirect_uri,
                    },
                )
                response.raise_for_status()
                return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise AppError(f"Не удалось привязать Яндекс: {exc}", 502) from exc

    def _save_credential(self, user: User, oauth_data: dict) -> None:
        credential = self.db.scalar(
            select(YandexCredential).where(YandexCredential.user_id == user.id)
        )
        if credential is None:
            credential = YandexCredential(
                user_id=user.id,
                access_token_encrypted=encrypt_secret(oauth_data["access_token"]),
            )
            self.db.add(credential)

        expires_at = None
        if oauth_data.get("expires_in"):
            expires_at = datetime.now(timezone.utc) + timedelta(
                seconds=int(oauth_data["expires_in"])
            )

        credential.access_token_encrypted = encrypt_secret(oauth_data["access_token"])
        if oauth_data.get("refresh_token"):
            credential.refresh_token_encrypted = encrypt_secret(oauth_data["refresh_token"])
        credential.expires_at = expires_at
        self.db.commit()

    def connection_status(self, actor: User) -> dict:
        credential = self.db.scalar(
            select(YandexCredential).where(YandexCredential.user_id == actor.id)
        )
        return {
            "connected": credential is not None,
            "expires_at": (
                credential.expires_at.isoformat()
                if credential and credential.expires_at
                else None
            ),
        }


    def disconnect(self, actor: User) -> dict:
        credential = self.db.scalar(
            select(YandexCredential).where(YandexCredential.user_id == actor.id)
        )
        if credential is not None:
            self.db.delete(credential)
            self.db.commit()
        return {"connected": False}

    def sync_group(self, actor: User, group_id: int) -> dict:
        if not self.group_service.can_manage(actor, group_id):
            raise AppError("Нет доступа к группе", 403)
        group = self.groups.by_id(group_id)
        if not group:
            raise AppError("Группа не найдена", 404)
        if not group.yandex_public_url and not group.yandex_disk_path:
            raise AppError("Сначала укажите ссылку на XLSX с Яндекс Диска", 400)

        logger.info("Yandex sync started: teacher_id=%s group_id=%s", actor.id, group_id)
        token = self._access_token(actor.id)
        path = group.yandex_disk_path
        if group.yandex_public_url:
            path = self._resolve_disk_path(token, group.yandex_public_url)
            logger.info("Yandex file resolved: group_id=%s path=%s", group_id, path)
            if group.yandex_disk_path != path:
                group.yandex_disk_path = path
                self.db.commit()

        if not path:
            raise AppError("Не удалось определить путь XLSX на Яндекс Диске", 400)

        content = self._download_file(token, path)
        logger.info("Yandex XLSX downloaded: group_id=%s bytes=%s", group_id, len(content))
        updated, students_updated, tests_updated = self._update_workbook(group, content)
        logger.info(
            "Yandex workbook prepared: group_id=%s students=%s tests=%s bytes=%s",
            group_id,
            students_updated,
            tests_updated,
            len(updated),
        )
        self._upload_file(token, path, updated)
        logger.info("Yandex sync finished: teacher_id=%s group_id=%s", actor.id, group_id)
        return {
            "synced": True,
            "students_updated": students_updated,
            "tests_updated": tests_updated,
            "path": path,
            "public_url": group.yandex_public_url,
        }

    def _access_token(self, user_id: int) -> str:
        credential = self.db.scalar(
            select(YandexCredential).where(YandexCredential.user_id == user_id)
        )
        if not credential:
            raise AppError("Сначала привяжите Яндекс-аккаунт", 409)
        if credential.expires_at and credential.expires_at.tzinfo is None:
            credential.expires_at = credential.expires_at.replace(tzinfo=timezone.utc)
        if (
            credential.expires_at
            and credential.expires_at
            <= datetime.now(timezone.utc) + timedelta(minutes=1)
        ):
            refresh = decrypt_secret(credential.refresh_token_encrypted)
            if refresh:
                self._refresh_token(credential, refresh)
            else:
                raise AppError("Токен Яндекса истёк — привяжите аккаунт заново", 401)
        token = decrypt_secret(credential.access_token_encrypted)
        if not token:
            raise AppError("Не удалось расшифровать токен Яндекса", 500)
        return token

    def _refresh_token(self, credential: YandexCredential, refresh_token: str) -> None:
        try:
            response = httpx.post(
                self.OAUTH_TOKEN,
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                    "client_id": self.settings.yandex_client_id,
                    "client_secret": self.settings.yandex_client_secret,
                },
                timeout=20,
            )
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPError as exc:
            raise AppError("Не удалось обновить токен Яндекса", 502) from exc
        credential.access_token_encrypted = encrypt_secret(data["access_token"])
        if data.get("refresh_token"):
            credential.refresh_token_encrypted = encrypt_secret(data["refresh_token"])
        if data.get("expires_in"):
            credential.expires_at = datetime.now(timezone.utc) + timedelta(
                seconds=int(data["expires_in"])
            )
        self.db.commit()

    @staticmethod
    def _headers(token: str) -> dict[str, str]:
        return {"Authorization": f"OAuth {token}"}

    def _resolve_disk_path(self, token: str, public_url: str) -> str:
        """Resolve a teacher-facing public URL to the writable path in the linked Disk account."""
        target = public_url.strip().rstrip("/")
        if not target:
            raise AppError("Ссылка на Яндекс Диск пустая", 400)

        try:
            with httpx.Client(timeout=20) as client:
                # Public links can have more than one textual form (disk.yandex.ru / yadi.sk).
                # Ask the public-resource endpoint for the canonical public_url and compare both.
                targets = {target}
                public_meta = client.get(
                    f"{self.DISK_API}/public/resources",
                    headers=self._headers(token),
                    params={"public_key": public_url},
                )
                if public_meta.is_success:
                    canonical = str(public_meta.json().get("public_url") or "").strip().rstrip("/")
                    if canonical:
                        targets.add(canonical)

                offset = 0
                limit = 100
                while offset < 2000:
                    response = client.get(
                        f"{self.DISK_API}/resources/public",
                        headers=self._headers(token),
                        params={"limit": limit, "offset": offset, "type": "file"},
                    )
                    response.raise_for_status()
                    payload = response.json()
                    items = payload.get("items") or payload.get("_embedded", {}).get("items") or []
                    for item in items:
                        item_url = str(item.get("public_url") or "").strip().rstrip("/")
                        if item_url in targets:
                            path = item.get("path")
                            if path:
                                return str(path)
                    if len(items) < limit:
                        break
                    offset += limit
        except (httpx.HTTPError, ValueError) as exc:
            raise AppError(f"Не удалось найти файл по ссылке на Яндекс Диске: {exc}", 502) from exc

        raise AppError(
            "Файл по этой ссылке не найден среди опубликованных файлов привязанного Яндекс Диска. "
            "Убедитесь, что это XLSX из этого же аккаунта и ссылка получена через «Поделиться → Копировать ссылку».",
            404,
        )

    def _download_file(self, token: str, path: str) -> bytes:
        try:
            with httpx.Client(timeout=30, follow_redirects=True) as client:
                meta = client.get(
                    f"{self.DISK_API}/resources/download",
                    headers=self._headers(token),
                    params={"path": path},
                )
                meta.raise_for_status()
                href = meta.json()["href"]
                file_response = client.get(href)
                file_response.raise_for_status()
                return file_response.content
        except httpx.HTTPStatusError as exc:
            body = exc.response.text[:500] if exc.response is not None else ""
            logger.error(
                "Yandex download HTTP error: path=%s status=%s body=%r",
                path,
                exc.response.status_code if exc.response is not None else "?",
                body,
            )
            status = exc.response.status_code if exc.response is not None else "?"
            raise AppError(f"Не удалось скачать XLSX с Яндекс Диска (HTTP {status})", 502) from exc
        except (httpx.HTTPError, KeyError) as exc:
            logger.exception("Yandex download failed: path=%s", path)
            raise AppError(f"Не удалось скачать XLSX с Яндекс Диска: {exc}", 502) from exc

    def _upload_file(self, token: str, path: str, content: bytes) -> None:
        try:
            with httpx.Client(timeout=30, follow_redirects=True) as client:
                meta = client.get(
                    f"{self.DISK_API}/resources/upload",
                    headers=self._headers(token),
                    params={"path": path, "overwrite": "true"},
                )
                meta.raise_for_status()
                href = meta.json()["href"]
                uploaded = client.put(href, content=content)
                uploaded.raise_for_status()
        except httpx.HTTPStatusError as exc:
            body = exc.response.text[:500] if exc.response is not None else ""
            logger.error(
                "Yandex upload HTTP error: path=%s status=%s body=%r",
                path,
                exc.response.status_code if exc.response is not None else "?",
                body,
            )
            status = exc.response.status_code if exc.response is not None else "?"
            raise AppError(
                f"Не удалось записать XLSX на Яндекс Диск (HTTP {status}). "
                "Если файл сейчас открыт в редакторе, закройте его и повторите синхронизацию.",
                502,
            ) from exc
        except (httpx.HTTPError, KeyError) as exc:
            logger.exception("Yandex upload failed: path=%s", path)
            raise AppError(f"Не удалось загрузить обновлённый XLSX на Яндекс Диск: {exc}", 502) from exc

    @staticmethod
    def _normalize_name(value: object) -> str:
        text = str(value or "")
        # Names that were escaped against Excel formula injection are stored with
        # a leading apostrophe. Ignore that safety marker when matching rows.
        if text.startswith("'") and text[1:].lstrip().startswith(("=", "+", "-", "@")):
            text = text[1:]
        return " ".join(text.strip().lower().replace("ё", "е").split())

    @staticmethod
    def _excel_safe_text(value: object) -> str:
        """Prevent spreadsheet formula injection from user-controlled text."""
        text = str(value or "")
        stripped = text.lstrip()
        if stripped.startswith(("=", "+", "-", "@", "\t", "\r")):
            return "'" + text
        return text

    @staticmethod
    def _header_date(value: object) -> date | None:
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        text = str(value or "").strip()
        for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d.%m.%y"):
            try:
                return datetime.strptime(text, fmt).date()
            except ValueError:
                pass
        return None

    def _update_workbook(self, group, content: bytes) -> tuple[bytes, int, int]:
        """
        Expected sheet:
            A: ФИО
            B..N: dates of tests
            last column: Итого

        Students are matched only by full name, because this is the actual teacher workbook format.
        """
        try:
            workbook = load_workbook(io.BytesIO(content))
        except Exception as exc:
            raise AppError("Файл не удалось открыть как XLSX", 400) from exc

        if group.yandex_sheet_name:
            if group.yandex_sheet_name not in workbook.sheetnames:
                raise AppError(f"Лист «{group.yandex_sheet_name}» не найден в XLSX", 400)
            sheet = workbook[group.yandex_sheet_name]
        else:
            sheet = workbook.active

        sheet.cell(1, 1, "ФИО")
        students = self.groups.students(group.id)

        names = [self._normalize_name(student.full_name) for student in students]
        if len(names) != len(set(names)):
            raise AppError(
                "В группе есть два студента с одинаковым ФИО. Без почты такую таблицу нельзя синхронизировать однозначно.",
                409,
            )

        # Existing FIO -> row. The teacher's workbook is already expected to be alphabetically sorted.
        row_by_name: dict[str, int] = {}
        for row in range(2, sheet.max_row + 1):
            key = self._normalize_name(sheet.cell(row, 1).value)
            if key:
                if key in row_by_name:
                    raise AppError(f"ФИО «{sheet.cell(row, 1).value}» встречается в таблице дважды", 409)
                row_by_name[key] = row

        # Add missing students in alphabetical position without rebuilding existing rows/styles.
        for student in students:
            key = self._normalize_name(student.full_name)
            if key in row_by_name:
                continue
            insert_at = sheet.max_row + 1
            for row in range(2, sheet.max_row + 1):
                existing = self._normalize_name(sheet.cell(row, 1).value)
                if existing and existing > key:
                    insert_at = row
                    break
            if insert_at <= sheet.max_row:
                sheet.insert_rows(insert_at, 1)
            sheet.cell(insert_at, 1, self._excel_safe_text(student.full_name))
            row_by_name = {}
            for row in range(2, sheet.max_row + 1):
                current = self._normalize_name(sheet.cell(row, 1).value)
                if current:
                    row_by_name[current] = row

        # Rewrite every managed student name as literal text. This also repairs
        # workbooks that may already contain an unsafe formula from an older build.
        for student in students:
            row = row_by_name[self._normalize_name(student.full_name)]
            sheet.cell(row, 1, self._excel_safe_text(student.full_name))

        # Find/create final "Итого" column. Do not use sheet.max_column as the
        # table width: a stray value far to the right makes openpyxl report a huge
        # max_column and used to push all Ball+ date columns after that value.
        total_col = None
        for col in range(2, sheet.max_column + 1):
            if self._normalize_name(sheet.cell(1, col).value) == "итого":
                total_col = col
                break
        if total_col is None:
            structured_cols: list[int] = []
            for col in range(2, sheet.max_column + 1):
                cell = sheet.cell(1, col)
                comment = str(cell.comment.text if cell.comment else "")
                if comment.startswith("ballplus:test_id=") or self._header_date(cell.value):
                    structured_cols.append(col)
            total_col = (max(structured_cols) + 1) if structured_cols else 2
            # Preserve unrelated manual content that happens to occupy the target
            # header cell by inserting our table column before it.
            if sheet.cell(1, total_col).value not in (None, ""):
                sheet.insert_cols(total_col, 1)
            sheet.cell(1, total_col, "Итого")

        published_tests = [
            test for test in self.tests.list_for_group(group.id) if test.status.value in {"published", "closed"}
        ]
        published_tests.sort(key=lambda test: (test.lesson_date or date.max, test.lesson_number))
        if any(test.lesson_date is None for test in published_tests):
            raise AppError("У опубликованного теста не указана дата. Ведомость строится по датам тестов.", 409)

        dated_tests = [(test, test.lesson_date) for test in published_tests]
        seen_dates: set[date] = set()
        for _, current_date in dated_tests:
            if current_date in seen_dates:
                raise AppError(
                    f"На дату {current_date.strftime('%d.%m.%Y')} приходится несколько тестов этой группы. "
                    "Дата прохождения студентом на колонки не влияет: каждая колонка относится к дате самого теста.",
                    409,
                )
            seen_dates.add(current_date)

        def managed_test_id(cell) -> int | None:
            text = str(cell.comment.text if cell.comment else "")
            prefix = "ballplus:test_id="
            if text.startswith(prefix):
                try:
                    return int(text[len(prefix):].strip())
                except ValueError:
                    return None
            return None

        current_test_ids = {test.id for test, _ in dated_tests}

        # Remove only columns previously marked by Ball+ whose tests were really deleted.
        # Unmarked teacher columns are never removed automatically.
        for col in range(total_col - 1, 1, -1):
            tid = managed_test_id(sheet.cell(1, col))
            if tid is not None and tid not in current_test_ids:
                sheet.delete_cols(col, 1)
                total_col -= 1

        # Rebuild mappings after possible deletion. Existing old-style date columns are
        # adopted on first sync and then marked with an unobtrusive Excel comment.
        test_cols: dict[int, int] = {}
        date_cols: dict[date, int] = {}
        for col in range(2, total_col):
            cell = sheet.cell(1, col)
            tid = managed_test_id(cell)
            if tid is not None:
                test_cols[tid] = col
            parsed = self._header_date(cell.value)
            if parsed and parsed not in date_cols:
                date_cols[parsed] = col

        used_cols: set[int] = set(test_cols.values())
        for test, current_date in dated_tests:
            col = test_cols.get(test.id)
            if col is None:
                candidate = date_cols.get(current_date)
                if candidate is not None and candidate not in used_cols:
                    col = candidate
                else:
                    sheet.insert_cols(total_col, 1)
                    col = total_col
                    total_col += 1
                test_cols[test.id] = col
                used_cols.add(col)

            cell = sheet.cell(1, col)
            cell.value = current_date
            cell.number_format = "DD.MM.YYYY"
            cell.comment = Comment(f"ballplus:test_id={test.id}", "Testify")

        sheet.cell(1, total_col, "Итого")

        tests_updated = 0
        for test, _ in dated_tests:
            col = test_cols[test.id]
            for student in students:
                row = row_by_name[self._normalize_name(student.full_name)]
                points = self.scores.points_for_user_test(student.id, test.id)
                sheet.cell(row, col, points if points is not None else None)
            tests_updated += 1

        # Total is a formula. Manual edits outside Ball+ score cells are preserved.
        # Score cells themselves are authoritative system data and are rewritten on sync.
        if total_col > 2:
            first_score_col = 2
            last_score_col = total_col - 1
            for student in students:
                row = row_by_name[self._normalize_name(student.full_name)]
                first_letter = sheet.cell(1, first_score_col).column_letter
                last_letter = sheet.cell(1, last_score_col).column_letter
                sheet.cell(row, total_col, f"=SUM({first_letter}{row}:{last_letter}{row})")
        else:
            for student in students:
                row = row_by_name[self._normalize_name(student.full_name)]
                sheet.cell(row, total_col, 0)

        # Ask spreadsheet editors to recalculate formulas on open.
        try:
            workbook.calculation.fullCalcOnLoad = True
            workbook.calculation.forceFullCalc = True
            workbook.calculation.calcMode = "auto"
        except AttributeError:
            pass

        output = io.BytesIO()
        workbook.save(output)
        return output.getvalue(), len(students), tests_updated
