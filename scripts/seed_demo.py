"""Fill Testify with coherent demo data.

Usage:
    python scripts/seed_demo.py
    python scripts/seed_demo.py --reset   # destructive: recreates all tables first

The script works with the DATABASE_URL from .env (SQLite by default).
"""
from __future__ import annotations

from pathlib import Path
import argparse
import sys
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.security import hash_password
from app.db.bootstrap import bootstrap_admin
from app.db.group_repository import GroupRepository
from app.db.session import Base, SessionLocal, engine
from app.db.user_repository import UserRepository
from app.models.entities import StudyGroup, User, UserRole
from app.schemas.tests import QuestionCreate, TestCreate
from app.services.attempt_service import AttemptService
from app.services.test_service import TestService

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
        description="Fill the configured Ball+ database with coherent demo data."
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="drop application tables before creating and seeding demo data (destructive)",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    reset = args.reset
    if reset:
        Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    bootstrap_admin()

    with SessionLocal() as db:
        users = UserRepository(db)
        group_repo = GroupRepository(db)

        if users.by_email("student@example.com") and not reset:
            print("Demo data already exists. Use --reset to recreate it.")
            return 0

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

        g1 = ensure_group("НПИбд-01-24", "Компьютерные сети", teacher)
        g2 = ensure_group("НПИбд-02-24", "Компьютерные сети", teacher)
        g3 = ensure_group("НПИбд-03-24", "Криптография", teacher2)
        for u in (evgeny, anna, maxim, maria, ilya, elena):
            u.group_id = g1.id
        db.commit()

        service = TestService(db)
        now = datetime.now(timezone.utc)

        # Published student-authored test currently available to Evgeny.
        current = service.create(anna, TestCreate(group_id=g1.id, title="Маршрутизация", lesson_date=date(2026, 9, 30)))
        add_questions(service, anna, current.id, 10)
        service.submit_review(anna, current.id)
        service.publish(teacher, current.id)
        current_db = service.tests.by_id(current.id, full=True)
        current_db.opens_at = now - timedelta(hours=1)
        current_db.closes_at = now + timedelta(days=1)
        current_db.duration_minutes = 0
        db.commit()

        # Older teacher test + a completed attempt to populate history/statistics.
        old = service.create(teacher, TestCreate(group_id=g1.id, title="Топологии сетей", lesson_date=date(2026, 9, 24)))
        add_questions(service, teacher, old.id, 5)
        service.submit_review(teacher, old.id)
        service.publish(teacher, old.id)
        old_db = service.tests.by_id(old.id, full=True)
        old_db.opens_at = now - timedelta(days=10)
        old_db.closes_at = now + timedelta(days=1)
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
        review = service.create(evgeny, TestCreate(group_id=g1.id, title="Адресация IPv6", lesson_date=date(2026, 10, 1)))
        add_questions(service, evgeny, review.id, 10)
        service.submit_review(evgeny, review.id)

        # Student draft.
        draft = service.create(evgeny, TestCreate(group_id=g1.id, title="Модель OSI", lesson_date=date(2026, 10, 8)))
        add_questions(service, evgeny, draft.id, 3)

        # Teacher draft to demonstrate quota-free teacher tests.
        t_draft = service.create(teacher, TestCreate(group_id=g1.id, title="TCP и UDP", lesson_date=date(2026, 10, 15)))
        add_questions(service, teacher, t_draft.id, 4)

        db.commit()

    print("Demo data ready")
    print("Admin:   admin@ballplus.ru / admin12345")
    print(f"Teacher: teacher@example.com / {PASSWORD}")
    print(f"Student: student@example.com / {PASSWORD}")
    print(f"Author:  author@example.com / {PASSWORD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
