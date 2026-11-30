$(async function () {
  const user = await bpUserReady;
  if (!user) return;
  if (user.role !== "teacher")
    return location.replace(user.role === "admin" ? "/admin" : "/");
  let groups = [],
    activeGroup = null,
    students = [],
    tests = [],
    currentTestId = null,
    accessDetail = null;
  const statusInfo = (s) =>
    ({
      draft: ["Черновик", "badge--draft"],
      review: ["На проверке", "badge--review"],
      published: ["Опубликован", "badge--published"],
      closed: ["Закрыт", ""],
    })[s] || [s, ""];
  const localInput = (v) => {
    if (!v) return "";
    const d = new Date(v);
    if (Number.isNaN(d.getTime())) return "";
    const pad = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  };
  const iso = (v) => (v ? new Date(v).toISOString() : null);
  function group() {
    return groups.find((g) => g.id === activeGroup);
  }
  async function loadOverview(prefer) {
    const data = await bpApi("GET", "/api/teacher/overview");
    groups = data.groups || [];
    const requested = Number(prefer || bpQuery("group_id"));
    activeGroup = groups.some((g) => g.id === requested)
      ? requested
      : groups[0]?.id || null;
    const $g = $("#teacher-group").empty();
    groups.forEach((g) =>
      $g.append($("<option>").val(g.id).text(`${g.name} · ${g.subject}`)),
    );
    $g.val(activeGroup || "").trigger("bp:refresh");
    if (activeGroup)
      history.replaceState({}, "", `/teacher?group_id=${activeGroup}`);
    await renderContext();
  }
  async function renderContext() {
    const g = group();
    if (!g) {
      $("#students-body,#teacher-test-list").empty();
      $("#group-students-count,#group-tests-count").text("0");
      return;
    }
    $("#group-students-count").text(g.students_count);
    $("#group-tests-count").text(g.published_tests_count);
    $("#sheet-url").val(g.yandex_public_url || "");
    $(".teacher-tests-head a").attr("href", `/create-test?group_id=${g.id}`);
    await Promise.all([loadStudents(), loadTests(), loadYandex()]);
  }
  async function loadStudents() {
    students = await bpApi(
      "GET",
      `/api/teacher/groups/${activeGroup}/students`,
    );
    const $b = $("#students-body").empty();
    students.forEach((s) =>
      $b.append(
        `<tr><td data-label="Студент"><strong>${bpEscape(s.full_name)}</strong></td><td data-label="Почта"><span class="muted small student-email">${bpEscape(s.email)}</span></td><td data-label="Авторских">${s.authored}</td><td data-label="Баллы"><button class="student-points-button" type="button" data-student-scores="${s.id}" aria-label="Посмотреть баллы ${bpEscape(s.full_name)}">${s.points}</button></td></tr>`,
      ),
    );
  }
  async function openStudentScores(userId) {
    try {
      const data = await bpApi(
        "GET",
        `/api/teacher/groups/${activeGroup}/students/${userId}/scores`,
      );
      $("#student-scores-title").text(data.student.full_name);
      $("#student-scores-email").text(data.student.email);
      $("#student-scores-total").text(data.total);
      const $root = $("#student-scores-list").empty();
      if (!data.items.length) {
        $root.append(
          '<div class="empty-state">Начислений за тесты пока нет.</div>',
        );
      } else {
        data.items.forEach((item) => {
          const result =
            item.percentage == null ? "—" : `${Math.round(item.percentage)}%`;
          const date = item.lesson_date
            ? bpFmtDate(item.lesson_date)
            : "Без даты";
          $root.append(
            `<article class="student-score-row"><div class="student-score-row__main"><strong>${bpEscape(item.title)}</strong><span>${bpEscape(date)} · результат ${bpEscape(result)}</span></div><div class="student-score-breakdown"><span>Авторство <strong>${item.author_points > 0 ? "+" : ""}${item.author_points}</strong></span><span>Прохождение <strong>${item.attempt_points > 0 ? "+" : ""}${item.attempt_points}</strong></span><span class="student-score-total">Итого <strong>${item.total > 0 ? "+" : ""}${item.total}</strong></span></div></article>`,
          );
        });
      }
      bpOpenModal("#student-scores-modal");
    } catch (e) {
      bpToast(e.message);
    }
  }

  function renderAuthorFilter() {
    const current = $("#teacher-author").val() || "all",
      names = [
        ...new Set(
          tests.map((t) =>
            t.uses_author_quota
              ? (t.authors || []).map((a) => a.name).join(", ")
              : t.created_by_name || "Преподаватель",
          ),
        ),
      ]
        .filter(Boolean)
        .sort(),
      $s = $("#teacher-author")
        .empty()
        .append('<option value="all">Все авторы</option>');
    names.forEach((n) => $s.append($("<option>").val(n).text(n)));
    $s.val(names.includes(current) ? current : "all").trigger("bp:refresh");
  }
  function renderTests() {
    const query = $("#teacher-search").val().trim().toLowerCase(),
      date = $("#teacher-date").val(),
      status = $("#teacher-status").val(),
      author = $("#teacher-author").val(),
      $r = $("#teacher-test-list").empty();
    const rows = tests.filter(
      (t) =>
        (!query ||
          String(t.title || "")
            .toLowerCase()
            .includes(query)) &&
        (!date || t.lesson_date === date) &&
        (status === "all" || t.status === status) &&
        (author === "all" ||
          (t.uses_author_quota
            ? (t.authors || []).map((a) => a.name).join(", ")
            : t.created_by_name || "Преподаватель") === author),
    );
    if (!rows.length)
      $r.append(
        '<div class="empty-state card">По выбранным фильтрам тестов нет.</div>',
      );
    rows.forEach((t) => {
      const [label, cls] = statusInfo(t.status),
        authorName = t.uses_author_quota
          ? (t.authors || []).map((a) => a.name).join(", ")
          : t.created_by_name || "Преподаватель";
      let actions = `<span class="badge ${cls}">${label}</span>`;
      if (t.status === "review")
        actions += `<button class="btn btn--primary btn--small" data-publish="${t.id}">Опубликовать</button>`;
      if (t.status === "published")
        actions += `<button class="btn btn--outline btn--small" data-access="${t.id}">Доступ</button>`;
      if (
        t.status === "draft" &&
        !t.uses_author_quota &&
        t.created_by_id === user.id
      )
        actions += `<a class="btn btn--outline btn--small" href="/create-test?id=${t.id}">Редактор</a>`;
      actions += `<a class="btn btn--outline btn--small" href="/test-view?id=${t.id}">Просмотр</a><a class="btn btn--secondary btn--small" href="/api/library/tests/${t.id}/docx">Word</a>`;
      actions += `<button class="btn btn--danger btn--small" data-delete-test="${t.id}">Удалить</button>`;
      $r.append(
        `<article class="teacher-test card"><div class="teacher-test__top"><div><h3>${bpEscape(t.title)}</h3><p class="small muted">${t.lesson_date ? bpEscape(bpFmtDate(t.lesson_date)) + " · " : ""}${t.is_assignment ? "Назначен из базы · " : ""}${t.questions.length || t.questions_count} вопросов · Автор: ${bpEscape(authorName)}</p></div><div class="teacher-test__actions">${actions}</div></div></article>`,
      );
    });
  }
  async function loadTests() {
    tests = await bpApi("GET", `/api/teacher/groups/${activeGroup}/tests`);
    renderAuthorFilter();
    renderTests();
  }
  async function loadYandex() {
    try {
      const st = await bpApi("GET", "/api/yandex/status");
      $("#connect-yandex").prop("hidden", st.connected);
      $("#yandex-connected-fields").prop("hidden", !st.connected);
      $("#yandex-status")
        .toggleClass("is-connected", st.connected)
        .text(st.connected ? "Подключён" : "Не подключён");
    } catch (e) {
      $("#yandex-status").text("Ошибка");
    }
  }
  $("#teacher-group").on("change", async function () {
    activeGroup = Number($(this).val());
    history.replaceState({}, "", `/teacher?group_id=${activeGroup}`);
    await renderContext();
  });
  $("#teacher-date,#teacher-status,#teacher-author").on("change", renderTests);
  $("#teacher-search").on("input", renderTests);
  $("#teacher-filter-reset").on("click", function () {
    $("#teacher-search,#teacher-date").val("");
    $("#teacher-status,#teacher-author").val("all").trigger("bp:refresh");
    renderTests();
  });
  $("#connect-yandex").on("click", async function (e) {
    e.preventDefault();
    try {
      const r = await bpApi("GET", "/api/yandex/connect-url");
      location.href = r.url;
    } catch (err) {
      bpToast(err.message);
    }
  });
  $("#disconnect-yandex").on("click", async function () {
    try {
      await bpApi("DELETE", "/api/yandex/disconnect");
      await loadYandex();
    } catch (e) {
      bpToast(e.message);
    }
  });
  let sheetTimer;
  $("#sheet-url").on("input", function () {
    clearTimeout(sheetTimer);
    sheetTimer = setTimeout(async () => {
      if (!activeGroup) return;
      try {
        await bpApi("PATCH", `/api/groups/${activeGroup}/spreadsheet`, {
          public_url: $("#sheet-url").val().trim() || null,
        });
        const g = group();
        if (g) g.yandex_public_url = $("#sheet-url").val().trim() || null;
        bpToast("Ссылка сохранена");
      } catch (e) {
        bpToast(e.message);
      }
    }, 500);
  });
  $("#sync-sheet").on("click", async function () {
    const $b = $(this).prop("disabled", true).text("Синхронизация…");
    try {
      const r = await bpApi("POST", `/api/yandex/groups/${activeGroup}/sync`);
      bpToast(
        `Синхронизировано: студентов ${r.students_updated}, тестов ${r.tests_updated}`,
      );
    } catch (e) {
      bpToast(e.message);
    } finally {
      $b.prop("disabled", false).text("Синхронизировать");
    }
  });
  $("#add-student").on("click", async function () {
    if (!activeGroup) return bpToast("Сначала создайте группу");
    $("#student-modal-search").val("");
    bpOpenModal("#add-student-modal");
    await searchStudents();
  });
  let searchVersion = 0;
  async function searchStudents() {
    const version = ++searchVersion;
    $("#student-search-list").text("Загрузка…");
    try {
      const q = $("#student-modal-search").val().trim(),
        rows = await bpApi(
          "GET",
          "/api/teacher/unassigned-students" +
            (q ? `?q=${encodeURIComponent(q)}` : ""),
        );
      if (version !== searchVersion) return;
      const $r = $("#student-search-list").empty();
      rows.forEach((s) =>
        $r.append(
          `<article class="simple-item"><div class="simple-item__main"><strong>${bpEscape(s.full_name)}</strong><span>${bpEscape(s.email)}</span></div><button class="btn btn--outline btn--small" data-add-student-id="${s.id}">Добавить</button></article>`,
        ),
      );
      if (!rows.length)
        $r.append('<div class="empty-state">Ничего не найдено.</div>');
    } catch (e) {
      if (version !== searchVersion) return;
      $("#student-search-list").text(e.message);
      bpToast(e.message);
    }
  }
  $("#refresh-students").on("click", searchStudents);
  let ss;
  $("#student-modal-search").on("input", () => {
    clearTimeout(ss);
    ss = setTimeout(searchStudents, 250);
  });
  $(document).on("click", "[data-add-student-id]", async function () {
    const button = $(this).prop("disabled", true);
    try {
      await bpApi("POST", `/api/teacher/groups/${activeGroup}/students`, {
        user_id: Number($(this).data("add-student-id")),
      });
      await searchStudents();
      await loadOverview(activeGroup);
      bpToast("Студент добавлен");
    } catch (e) {
      bpToast(e.message);
    } finally {
      button.prop("disabled", false);
    }
  });
  $(document).on("click", "[data-student-scores]", function () {
    openStudentScores(Number($(this).data("student-scores")));
  });
  $("#create-group").on("click", () => bpOpenModal("#create-group-modal"));
  $("#teacher-create-group-form").on("submit", async function (e) {
    e.preventDefault();
    try {
      const g = await bpApi("POST", "/api/groups", {
        name: $("#new-group-name").val().trim(),
        subject: $("#new-group-subject").val().trim(),
      });
      bpCloseModal("#create-group-modal");
      this.reset();
      await loadOverview(g.id);
      bpToast("Группа создана");
    } catch (err) {
      bpToast(err.message);
    }
  });
  $(document).on("click", "[data-delete-test]", async function () {
    if (!confirm("Удалить тест?")) return;
    try {
      await bpApi("DELETE", `/api/tests/${$(this).data("delete-test")}`);
      await loadTests();
    } catch (e) {
      bpToast(e.message);
    }
  });
  $(document).on("click", "[data-publish]", async function () {
    currentTestId = Number($(this).data("publish"));
    const t = tests.find((x) => x.id === currentTestId),
      now = new Date(),
      tom = new Date(Date.now() + 86400000);
    $("#publish-opens").val(localInput(t?.opens_at || now));
    $("#publish-closes").val(localInput(t?.closes_at || tom));
    const dur = Number(t?.duration_minutes || 0);
    $("#publish-duration")
      .val(
        dur && [20, 30, 45, 60, 90].includes(dur)
          ? String(dur)
          : dur
            ? "custom"
            : "until",
      )
      .trigger("bp:refresh");
    $("#custom-duration").val(dur || 75);
    $("#custom-duration-wrap").prop(
      "hidden",
      $("#publish-duration").val() !== "custom",
    );
    bpOpenModal("#publish-modal");
  });
  $("#publish-duration").on("change", function () {
    $("#custom-duration-wrap").prop("hidden", $(this).val() !== "custom");
  });
  $("#publish-test").on("click", async function () {
    try {
      const val = $("#publish-duration").val(),
        duration =
          val === "until"
            ? 0
            : val === "custom"
              ? Number($("#custom-duration").val())
              : Number(val);
      await bpApi("PATCH", `/api/teacher/tests/${currentTestId}/schedule`, {
        opens_at: iso($("#publish-opens").val()),
        closes_at: iso($("#publish-closes").val()),
        duration_minutes: duration,
      });
      await bpApi("POST", `/api/tests/${currentTestId}/publish`);
      bpCloseModal("#publish-modal");
      await loadTests();
      await loadOverview(activeGroup);
      bpToast("Тест опубликован");
    } catch (e) {
      bpToast(e.message);
    }
  });
  async function openAccess(id) {
    currentTestId = id;
    try {
      accessDetail = await bpApi("GET", `/api/teacher/tests/${id}`);
      const now = new Date(),
        tom = new Date(Date.now() + 86400000);
      $("#access-opens").val(localInput(accessDetail.opens_at || now));
      $("#access-closes").val(localInput(accessDetail.closes_at || tom));
      $("#access-student-search").val("");
      const global = !!(accessDetail.opens_at || accessDetail.closes_at);
      $("#group-access").prop("checked", global);
      renderAccess();
      bpOpenModal("#access-modal");
    } catch (e) {
      bpToast(e.message);
    }
  }
  function renderAccess() {
    const q = $("#access-student-search").val().trim().toLowerCase(),
      global = $("#group-access").is(":checked"),
      over = new Set(
        (accessDetail?.access_overrides || []).map((x) => x.user_id),
      ),
      autoAuthors = new Set(
        (accessDetail?.authors || [])
          .filter((a) => !a.qualified)
          .map((a) => a.user_id),
      ),
      $r = $("#access-student-list").empty();
    students
      .filter((s) => !q || s.full_name.toLowerCase().includes(q))
      .forEach((s) => {
        const automatic = autoAuthors.has(s.id);
        $r.append(
          `<label class="access-student-row"><span>${bpEscape(s.full_name)}${automatic ? '<small class="access-auto-note">Соавтор без квоты — доступ автоматически</small>' : ""}</span><input class="access-student-check" type="checkbox" value="${s.id}" ${global || over.has(s.id) || automatic ? "checked" : ""} ${automatic && !global ? "disabled" : ""}></label>`,
        );
      });
  }
  $(document).on("click", "[data-access]", function () {
    openAccess(Number($(this).data("access")));
  });
  $("#access-student-search").on("input", renderAccess);
  $("#group-access").on("change", renderAccess);
  $(document).on("change", ".access-student-check", function () {
    if (!$(this).is(":checked")) $("#group-access").prop("checked", false);
    else if ($(".access-student-check:not(:checked)").length === 0)
      $("#group-access").prop("checked", true);
  });
  $("#save-access").on("click", async function () {
    try {
      const opens = iso($("#access-opens").val()),
        closes = iso($("#access-closes").val()),
        all = $("#group-access").is(":checked"),
        selected = new Set(
          $(".access-student-check:checked")
            .map((_, x) => Number(x.value))
            .get(),
        );
      (accessDetail?.authors || [])
        .filter((a) => !a.qualified)
        .forEach((a) => selected.add(a.user_id));
      if (all) {
        await bpApi("PATCH", `/api/teacher/tests/${currentTestId}/schedule`, {
          opens_at: opens,
          closes_at: closes,
        });
        for (const s of students)
          await bpApi("POST", `/api/teacher/tests/${currentTestId}/access`, {
            user_id: s.id,
            opens_at: null,
            closes_at: null,
          });
      } else {
        await bpApi("PATCH", `/api/teacher/tests/${currentTestId}/schedule`, {
          opens_at: null,
          closes_at: null,
        });
        for (const s of students)
          await bpApi("POST", `/api/teacher/tests/${currentTestId}/access`, {
            user_id: s.id,
            opens_at: selected.has(s.id) ? opens : null,
            closes_at: selected.has(s.id) ? closes : null,
          });
      }
      bpCloseModal("#access-modal");
      await loadOverview(activeGroup);
      bpToast("Доступ открыт");
    } catch (e) {
      bpToast(e.message);
    }
  });
  try {
    await loadOverview();
  } catch (e) {
    bpToast(e.message);
  }
});
