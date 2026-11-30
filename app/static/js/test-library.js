$(async function () {
  const user = await bpUserReady;
  if (!user) return;
  if (!["teacher", "admin"].includes(user.role)) return location.replace("/");
  let groups = [], currentRows = [], assignmentId = null, loadVersion = 0;
  const statusLabel = (s) =>
    ({
      draft: ["Черновик", "badge--draft"],
      review: ["На проверке", "badge--review"],
      published: ["Опубликован", "badge--published"],
      closed: ["Закрыт", ""],
    })[s] || [s, ""];
  try {
    groups =
      user.role === "admin"
        ? await bpApi("GET", "/api/admin/groups")
        : (await bpApi("GET", "/api/teacher/overview")).groups;
    const $g = $("#lib-group")
      .empty()
      .append('<option value="all">Все группы</option>');
    groups.forEach((x) => $g.append($("<option>").val(x.id).text(x.name)));
    $g.trigger("bp:refresh");
  } catch (e) {
    bpToast(e.message);
  }
  function params() {
    const p = new URLSearchParams(),
      q = $("#lib-search").val().trim(),
      g = $("#lib-group").val(),
      s = $("#lib-status").val(),
      d = $("#lib-date").val();
    p.set("scope", $("#lib-scope").val() || "materials");
    if (q) p.set("q", q);
    if (g && g !== "all") p.set("group_id", g);
    if (s && s !== "all") p.set("status", s);
    if (d) {
      p.set("date_from", d);
      p.set("date_to", d);
    }
    return p;
  }
  async function load() {
    const version = ++loadVersion;
    try {
      const rows = await bpApi(
        "GET",
        "/api/library/tests" + (params().toString() ? "?" + params() : ""),
      );
      if (version !== loadVersion) return;
      currentRows = rows;
      const $r = $("#library-list").empty();
      rows.forEach((t) => {
        const [label, cls] = statusLabel(t.status);
        const author = t.uses_author_quota
          ? (t.authors || []).map((a) => a.name).join(", ")
          : t.created_by_name || "Преподаватель";
        $r.append(
          `<article class="library-test card"><div class="library-test__main"><h3>${bpEscape(t.title)}</h3>${t.is_assignment ? `<span class="muted small">Назначение · исходный материал №${t.source_test_id}</span>` : ""}<div class="library-test__meta"><span>${bpEscape(t.group_name)}</span><span>${bpEscape(t.subject)}</span>${t.lesson_date ? `<span>${bpEscape(bpFmtDate(t.lesson_date))}</span>` : ""}<span>${t.questions.length} вопросов</span><span>${t.teacher_created ? "Создал преподаватель" : "Автор: " + bpEscape(author)}</span></div></div><div class="library-test__actions"><span class="badge ${cls}">${label}</span>${user.role === "teacher" && !t.is_assignment && ["review", "published", "closed"].includes(t.status) ? `<button class="btn btn--primary btn--small" data-assign-test="${t.id}">Назначить группе</button>` : ""}<a class="btn btn--outline btn--small" href="/test-view?id=${t.id}">Просмотреть</a><a class="btn btn--secondary btn--small" href="/api/library/tests/${t.id}/docx">Word</a></div></article>`,
        );
      });
      $("#library-empty").prop("hidden", rows.length > 0);
    } catch (e) {
      bpToast(e.message);
    }
  }
  let timer;
  $("#lib-search").on("input", () => {
    clearTimeout(timer);
    timer = setTimeout(load, 250);
  });
  $("#lib-group,#lib-status,#lib-date,#lib-scope").on("change", load);
  $("#lib-reset").on("click", function () {
    $("#lib-search,#lib-date").val("");
    $("#lib-group,#lib-status").val("all").trigger("bp:refresh");
    load();
  });
  $("#export-zip").on(
    "click",
    () =>
      (location.href =
        "/api/library/export/docx-zip" +
        (params().toString() ? "?" + params() : "")),
  );

  $(document).on("click", "[data-assign-test]", async function () {
    const button = $(this).prop("disabled", true);
    assignmentId = Number($(this).data("assign-test"));
    try {
      const targets = await bpApi("GET", "/api/groups/managed");
      if (!targets.length) return bpToast("Сначала создайте группу в кабинете преподавателя");
      $("#assign-form")[0].reset();
      $("#assign-error").prop("hidden", true);
      $("#assign-source").text(currentRows.find(t => t.id === assignmentId)?.title || "");
      const select = $("#assign-group").empty();
      targets.forEach(g => select.append($("<option>").val(g.id).text(g.name)));
      const localDay = new Date();
      const day = `${localDay.getFullYear()}-${String(localDay.getMonth()+1).padStart(2,'0')}-${String(localDay.getDate()).padStart(2,'0')}`;
      $("#assign-date").val(day).trigger("change");
      bpOpenModal("#assign-modal");
    } catch(e) {bpToast(e.message);} finally {button.prop("disabled", false);}
  });
  $("#assign-date").on("change", function () {
    if (!this.value) return;
    $("#assign-opens").val(this.value + "T09:00");
    $("#assign-closes").val(this.value + "T23:59");
  });
  $("#assign-form").on("submit", async function (e) {
    e.preventDefault();
    const button = $("#assign-submit").prop("disabled", true);
    $("#assign-error").prop("hidden", true);
    try {
      const assigned = await bpApi("POST", `/api/library/tests/${assignmentId}/assign`, {
        group_id: Number($("#assign-group").val()), lesson_date: $("#assign-date").val(),
        opens_at: new Date($("#assign-opens").val()).toISOString(),
        closes_at: new Date($("#assign-closes").val()).toISOString(),
        duration_minutes: Number($("#assign-duration").val()),
      });
      bpCloseModal("#assign-modal");
      bpToast("Тест назначен группе «" + assigned.group_name + "»");
      $("#assignment-success").empty().append(document.createTextNode("Тест назначен группе «" + assigned.group_name + "». ")).append($("<a>").attr("href", `/teacher?group_id=${assigned.group_id}`).text("Открыть кабинет группы")).prop("hidden", false);
      await load();
    } catch(e) {$("#assign-error").text(e.message).prop("hidden", false);}
    finally {button.prop("disabled", false);}
  });
  load();
});
