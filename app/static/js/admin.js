$(async function () {
  const user = await bpUserReady;
  if (!user) return;
  if (user.role !== "admin") return location.replace("/");
  let groups = [],
    teachers = [],
    users = [];
  $(".admin-tab").on("click", function () {
    $(".admin-tab").removeClass("is-active");
    $(this).addClass("is-active");
    $(".admin-panel").removeClass("is-active");
    $("#panel-" + $(this).data("admin-target")).addClass("is-active");
  });
  const roleLabel = (r) =>
    r === "teacher" ? "teacher" : r === "admin" ? "admin" : "student";
  async function overview() {
    const x = await bpApi("GET", "/api/admin/overview");
    $("#admin-users-count").text(x.users);
    $("#admin-teachers-count").text(x.teachers);
    $("#admin-groups-count").text(x.groups);
    $("#admin-tests-count").text(x.tests);
  }
  function groupOptions(selected, disabled) {
    return `<select class="select user-group-select" data-custom-select ${disabled ? "disabled" : ""}><option value="">Без группы</option>${groups.map((g) => `<option value="${g.id}" ${Number(selected) === g.id ? "selected" : ""}>${bpEscape(g.name)}</option>`).join("")}</select>`;
  }
  function renderUsers() {
    const q = $("#user-search").val().trim().toLowerCase(),
      $r = $("#user-list");
    $r.find(".admin-user").remove();
    users
      .filter(
        (u) =>
          !q ||
          u.full_name.toLowerCase().includes(q) ||
          u.email.toLowerCase().includes(q),
      )
      .forEach((u) => {
        const isStudent = u.role === "student",
          isAdmin = u.role === "admin";
        const roleAction = isAdmin
          ? '<span class="muted small">—</span>'
          : `<button class="btn btn--outline btn--small" data-role-action="${u.id}" data-next-role="${u.role === "teacher" ? "student" : "teacher"}">${u.role === "teacher" ? "Снять роль" : "Сделать преподавателем"}</button>`;
        const del = u.is_active
          ? `<button class="btn btn--danger btn--small" data-delete-user="${u.id}">Удалить</button>`
          : `<button class="btn btn--outline btn--small" data-restore-user="${u.id}">Восстановить</button>`;
        $r.append(
          `<article class="admin-user" data-id="${u.id}"><div class="admin-user__meta"><strong>${bpEscape(u.full_name)}</strong><span>${bpEscape(u.email)}${u.is_active ? "" : " · удалён"}</span></div><div class="admin-user__role"><span class="badge ${u.role === "teacher" ? "badge--published" : ""}">${roleLabel(u.role)}</span></div><div class="admin-group-select">${groupOptions(u.group_id, !isStudent)}</div><div class="admin-user__role-action">${roleAction}</div><div class="admin-user__delete">${del}</div></article>`,
        );
      });
    bpEnhanceSelect(".user-group-select");
  }
  function renderGroups() {
    const $b = $("#admin-groups-body").empty();
    groups.forEach((g) => {
      $b.append(
        `<tr data-group-id="${g.id}"><td>${bpEscape(g.name)}</td><td>${bpEscape(g.subject)}</td><td><select class="select group-teacher-select" data-custom-select><option value="">Без преподавателя</option>${teachers.map((t) => `<option value="${t.id}" ${(g.teachers || []).some((x) => x.id === t.id) ? "selected" : ""}>${bpEscape(t.full_name)}</option>`).join("")}</select></td><td>${g.students_count}</td></tr>`,
      );
    });
    bpEnhanceSelect(".group-teacher-select");
    const $s = $("#admin-new-group-teacher")
      .empty()
      .append('<option value="">Без преподавателя</option>');
    teachers.forEach((t) =>
      $s.append($("<option>").val(t.id).text(t.full_name)),
    );
    $s.trigger("bp:refresh");
  }
  async function reload() {
    try {
      [groups, teachers, users] = await Promise.all([
        bpApi("GET", "/api/admin/groups"),
        bpApi("GET", "/api/admin/teachers"),
        bpApi("GET", "/api/admin/users"),
      ]);
      await overview();
      renderUsers();
      renderGroups();
      await loadActivity();
    } catch (e) {
      bpToast(e.message);
    }
  }
  async function loadActivity() {
    try {
      const rows = await bpApi("GET", "/api/admin/activity"),
        $b = $("#admin-activity-body").empty();
      rows.forEach((x) =>
        $b.append(
          `<tr><td>${bpEscape(bpFmtDate(x.submitted_at, true))}</td><td>Завершён тест «${bpEscape(x.test_title)}», +${x.score} балла</td><td>${bpEscape(x.user_name)}</td></tr>`,
        ),
      );
    } catch (e) {
      bpToast(e.message);
    }
  }
  $("#user-search").on("input", renderUsers);
  $(document).on("change", ".user-group-select", async function () {
    const id = Number($(this).closest(".admin-user").data("id")),
      gid = $(this).val() ? Number($(this).val()) : null;
    try {
      await bpApi("PATCH", `/api/admin/users/${id}/group`, { group_id: gid });
      bpToast("Группа изменена");
    } catch (e) {
      bpToast(e.message);
    }
  });
  $(document).on("change", ".group-teacher-select", async function () {
    const gid = Number($(this).closest("tr").data("group-id")),
      tid = $(this).val() ? Number($(this).val()) : null;
    try {
      await bpApi("PATCH", `/api/admin/groups/${gid}/teacher`, {
        teacher_id: tid,
      });
      bpToast("Преподаватель изменён");
      groups = await bpApi("GET", "/api/admin/groups");
      renderGroups();
    } catch (e) {
      bpToast(e.message);
    }
  });
  $(document).on("click", "[data-role-action]", async function () {
    try {
      await bpApi(
        "PATCH",
        `/api/admin/users/${$(this).data("role-action")}/role`,
        { role: $(this).data("next-role") },
      );
      await reload();
    } catch (e) {
      bpToast(e.message);
    }
  });
  $(document).on("click", "[data-delete-user]", async function () {
    if (!confirm("Удалить пользователя?")) return;
    try {
      await bpApi("DELETE", `/api/admin/users/${$(this).data("delete-user")}`);
      await reload();
    } catch (e) {
      bpToast(e.message);
    }
  });
  $(document).on("click", "[data-restore-user]", async function () {
    try {
      await bpApi(
        "POST",
        `/api/admin/users/${$(this).data("restore-user")}/restore`,
      );
      await reload();
    } catch (e) {
      bpToast(e.message);
    }
  });
  $("#admin-create-group").on("click", () => bpOpenModal("#admin-group-modal"));
  $("#admin-create-group-form").on("submit", async function (e) {
    e.preventDefault();
    try {
      const g = await bpApi("POST", "/api/groups", {
        name: $("#admin-new-group-name").val().trim(),
        subject: $("#admin-new-group-subject").val().trim(),
      });
      const tid = $("#admin-new-group-teacher").val();
      if (tid)
        await bpApi("PATCH", `/api/admin/groups/${g.id}/teacher`, {
          teacher_id: Number(tid),
        });
      bpCloseModal("#admin-group-modal");
      this.reset();
      await reload();
      bpToast("Группа создана");
    } catch (err) {
      bpToast(err.message);
    }
  });
  $("#admin-backup").on("click", () => (location.href = "/api/admin/backup"));
  reload();
});
