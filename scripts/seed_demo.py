"""Fill Testify with coherent demo data.

Usage:
    TESTIFY_ALLOW_DEMO_SEED=1 python scripts/seed_demo.py

Only an empty, migrated, explicitly named demo database is supported.
The script never drops tables.
"""
from __future__ import annotations

from pathlib import Path
import argparse
import os
import random
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select, func, text
from app.core.config import get_settings
from app.core.security import hash_password
from app.db.bootstrap import bootstrap_admin
from app.db.group_repository import GroupRepository
from app.db.session import Base, SessionLocal, engine
from app.db.user_repository import UserRepository
from app.models.entities import StudyGroup, User, UserRole
from app.schemas.tests import QuestionCreate, TestCreate, TestAssignment
from app.services.attempt_service import AttemptService
from app.services.test_service import TestService
from app.services.test_library_service import TestLibraryService

PASSWORD = "password123"

RADIO = [
    ("Какой протокол используется для автоматической выдачи IP-адреса устройству в сети?", ["ARP", "DHCP", "ICMP", "DNS"], 1),
    ("На каком уровне модели OSI работает обычный Ethernet-коммутатор?", ["Физическом", "Канальном", "Сетевом", "Прикладном"], 1),
    ("Какой размер имеет IPv6-адрес?", ["32 бита", "64 бита", "128 бит", "256 бит"], 2),
    ("Какой порт по умолчанию использует HTTPS?", ["22", "53", "80", "443"], 3),
    ("Какой протокол сопоставляет IPv4-адрес и MAC-адрес?", ["ARP", "DNS", "BGP", "NTP"], 0),
]
CHECKBOX = [
    ("Какие утверждения относятся к транспортному уровню модели OSI?", ["TCP обеспечивает надёжную доставку", "UDP не устанавливает соединение", "IP отвечает за MAC-адреса", "Порты помогают различать приложения"], [0, 1, 3]),
    ("Какие адреса являются приватными IPv4-диапазонами?", ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "8.8.8.0/24"], [0, 1, 2]),
]
TEXT = [
    ("Введите стандартную маску сети для префикса /24.", ["255.255.255.0"]),
    ("Какой префикс обычно используется для одной локальной IPv6-подсети?", ["/64", "64"]),
    ("Какой командой Linux можно кратко посмотреть IP-адреса интерфейсов?", ["ip a", "ip addr"]),
]


def add_questions(service: TestService, actor: User, test_id: int, count: int) -> None:
    templates = []
    for prompt, choices, correct in RADIO:
        templates.append(QuestionCreate(type="radio", prompt=prompt, choices=choices, correct_answer=correct, explanation="Ответ проверяется автоматически."))
    for prompt, choices, correct in CHECKBOX:
        templates.append(QuestionCreate(type="checkbox", prompt=prompt, choices=choices, correct_answer=correct, explanation="Нужно выбрать все подходящие варианты."))
    for prompt, accepted in TEXT:
        templates.append(QuestionCreate(type="text", prompt=prompt, accepted_answers=accepted, explanation="Регистр и лишние пробелы не учитываются."))
    for i in range(count):
        base = templates[i % len(templates)].model_copy(deep=True)
        if i >= len(templates):
            base.prompt = f"{base.prompt} (вариант {i + 1})"
        service.add_question(actor, test_id, base)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fill an empty Testify demo database with fictional data."
    )
    return parser.parse_args()


def main() -> int:
    parse_args()
    if os.getenv("TESTIFY_ALLOW_DEMO_SEED") != "1":
        raise SystemExit("Refusing: set TESTIFY_ALLOW_DEMO_SEED=1 for an isolated demo database.")
    url = engine.url
    valid_name = (
        url.get_backend_name() == "postgresql" and url.database == "testify_demo"
    ) or (
        url.get_backend_name() == "sqlite" and Path(url.database or "").name == "testify_demo.db"
    )
    if not valid_name:
        raise SystemExit("Refusing: database must be testify_demo (PostgreSQL) or testify_demo.db (SQLite).")
    get_settings().validate_for_startup()
    with engine.connect() as conn:
        if set(conn.execute(text("SELECT version_num FROM alembic_version")).scalars()) != {"0005_test_assignments"}:
            raise SystemExit("Run alembic upgrade head before seeding.")
        for table in Base.metadata.tables.values():
            if table.name != "users" and conn.scalar(select(func.count()).select_from(table)):
                raise SystemExit(f"Refusing: {table.name} is not empty. Use a fresh demo database.")
        existing = conn.execute(select(User.email, User.role)).all()
        if existing and existing != [(get_settings().bootstrap_admin_email.lower(), UserRole.ADMIN)]:
            raise SystemExit("Refusing: database already contains users other than the bootstrap administrator.")
    bootstrap_admin()

    with SessionLocal() as db:
        users = UserRepository(db)
        group_repo = GroupRepository(db)

        def ensure_user(email: str, first: str, last: str, role=UserRole.STUDENT, middle: str | None = None) -> User:
            user = users.by_email(email)
            if user:
                return user
            user = User(email=email, password_hash=hash_password(PASSWORD), first_name=first, last_name=last, middle_name=middle, role=role)
            db.add(user); db.flush(); return user

        teacher = ensure_user("teacher@example.com", "Анна", "Смирнова", UserRole.TEACHER)
        teacher2 = ensure_user("teacher2@example.com", "Максим", "Ковалёв", UserRole.TEACHER)
        evgeny = ensure_user("student@example.com", "Евгений", "Иванов", middle="Алексеевич")
        anna = ensure_user("author@example.com", "Анна", "Белова")
        maxim = ensure_user("max@example.com", "Максим", "Петров")
        maria = ensure_user("maria@example.com", "Мария", "Соколова")
        ilya = ensure_user("ilya@example.com", "Илья", "Кузнецов")
        elena = ensure_user("elena@example.com", "Елена", "Новикова")

        def ensure_group(name: str, subject: str, teacher_user: User) -> StudyGroup:
            group = group_repo.by_name(name)
            if not group:
                group = StudyGroup(name=name, subject=subject, semester="2026/2027 · осень", created_by_id=teacher_user.id)
                db.add(group); db.flush()
            group_repo.assign_teacher(group.id, teacher_user.id)
            return group

        g1 = ensure_group("ДЕМО-01", "Компьютерные сети", teacher)
        g2 = ensure_group("ДЕМО-02", "Компьютерные сети", teacher)
        g3 = ensure_group("ДЕМО-03", "Компьютерные сети", teacher2)
        g4 = ensure_group("ДЕМО-04", "Компьютерные сети", teacher2)
        groups = [g1, g2, g3, g4]
        members = {g.id: [] for g in groups}
        for u in (evgeny, anna, maxim, maria, ilya, elena):
            u.group_id = g1.id
            members[g1.id].append(u)
        names = [("Алексей", "Орлов"), ("София", "Волкова"), ("Дмитрий", "Лебедев"),
                 ("Виктория", "Морозова"), ("Артём", "Сидоров"), ("Полина", "Крылова")]
        for number, group in enumerate(groups, 1):
            extra = names[:2] if group.id == g1.id else names
            for i, (first, last) in enumerate(extra, 1):
                u = ensure_user(f"demo{number}-{i}@example.com", first, last)
                u.group_id = group.id
                members[group.id].append(u)
        db.commit()

        service = TestService(db)
        now = datetime.now(timezone.utc)

        # Published student-authored test currently available to Evgeny.
        current = service.create(anna, TestCreate(group_id=g1.id, title="Основы компьютерных сетей", lesson_date=now.date()))
        add_questions(service, anna, current.id, 10)
        service.submit_review(anna, current.id)
        service.publish(teacher, current.id)
        current_db = service.tests.by_id(current.id, full=True)
        current_db.opens_at = now - timedelta(hours=1)
        current_db.closes_at = now + timedelta(days=30)
        current_db.duration_minutes = 0
        db.commit()

        # Older teacher test + a completed attempt to populate history/statistics.
        old = service.create(teacher, TestCreate(group_id=g1.id, title="Сетевые протоколы", lesson_date=now.date() - timedelta(days=7)))
        add_questions(service, teacher, old.id, 5)
        service.submit_review(teacher, old.id)
        service.publish(teacher, old.id)
        old_db = service.tests.by_id(old.id, full=True)
        old_db.opens_at = now - timedelta(days=10)
        old_db.closes_at = now + timedelta(days=30)
        old_db.duration_minutes = 0
        db.commit()
        attempts = AttemptService(db)
        started = attempts.start(evgeny, old.id)
        old_full = service.tests.by_id(old.id, full=True)
        for q in [q for q in old_full.questions if q.is_active]:
            if q.type.value == "radio": answer = q.correct_answer
            elif q.type.value == "checkbox": answer = q.correct_answer
            else: answer = (q.accepted_answers or [""])[0]
            attempts.save_answer(evgeny, started["attempt_id"], q.id, answer)
        attempts.submit(evgeny, started["attempt_id"])

        # A student test waiting for teacher review.
        review = service.create(evgeny, TestCreate(group_id=g1.id, title="IP-адресация и сетевые протоколы", lesson_date=now.date() + timedelta(days=2)))
        add_questions(service, evgeny, review.id, 10)
        service.submit_review(evgeny, review.id)

        # Student draft.
        draft = service.create(evgeny, TestCreate(group_id=g1.id, title="Сетевые технологии: черновик", lesson_date=now.date() + timedelta(days=7)))
        add_questions(service, evgeny, draft.id, 3)

        # Teacher draft to demonstrate quota-free teacher tests.
        t_draft = service.create(teacher, TestCreate(group_id=g1.id, title="Сетевые протоколы: повторение", lesson_date=now.date() + timedelta(days=14)))
        add_questions(service, teacher, t_draft.id, 4)

        # Reuse real library assignment logic; keep current tests available.
        library = TestLibraryService(db)
        for source in (current, old):
            lesson_day = now.date() if source.id == current.id else now.date() - timedelta(days=7)
            library.assign(teacher, source.id, TestAssignment(
                group_id=g2.id, lesson_date=lesson_day,
                opens_at=now - timedelta(days=10), closes_at=now + timedelta(days=30),
                duration_minutes=0,
            ))
        rng = random.Random(36)
        def finish(user: User, test_id: int) -> None:
            started = attempts.start(user, test_id)
            for q in service.tests.by_id(test_id, full=True).questions:
                if not q.is_active:
                    continue
                if rng.random() < 0.18 + (user.id % 4) * 0.12:
                    answer = ((q.correct_answer + 1) % len(q.choices)) if q.type.value == "radio" else ([] if q.type.value == "checkbox" else "не знаю")
                else:
                    answer = q.correct_answer if q.type.value != "text" else q.accepted_answers[0]
                attempts.save_answer(user, started["attempt_id"], q.id, answer)
            attempts.submit(user, started["attempt_id"])

        for user in members[g1.id]:
            if user.id != evgeny.id:
                finish(user, old.id)
        for group, owner in zip(groups, (teacher, teacher, teacher2, teacher2)):
            for offset, title in ((21, "Адреса и протоколы"), (14, "Компьютерные сети: контрольная")):
                historical = service.create(owner, TestCreate(group_id=group.id, title=title, lesson_date=now.date()-timedelta(days=offset)))
                add_questions(service, owner, historical.id, 5 if offset == 21 else 10)
                service.submit_review(owner, historical.id)
                service.publish(owner, historical.id)
                row = service.tests.by_id(historical.id, full=True)
                row.opens_at = now - timedelta(days=offset)
                row.closes_at = now + timedelta(days=30)
                row.duration_minutes = 0
                db.commit()
                for user in members[group.id]:
                    finish(user, historical.id)
                row.closes_at = now - timedelta(days=offset-1)
                db.commit()
        db.commit()

    print("Demo data ready")
    print("Admin: configured privately via environment (not a demo login)")
    print(f"Teacher: teacher@example.com / {PASSWORD}")
    print(f"Student: student@example.com / {PASSWORD}")
    print(f"Author:  author@example.com / {PASSWORD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
