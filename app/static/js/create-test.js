$(async function () {
  const user = await bpUserReady;
  if (!user) return;
  if (!["student", "teacher"].includes(user.role))
    return location.replace("/admin");
  let testId = Number(bpQuery("id")) || null,
    current = null,
    groups = [],
    questionNo = 0,
    settingsTimer = null,
    saving = false;
  const teacherMode = user.role === "teacher";
  const typeLabel = (t) =>
    t === "radio"
      ? "Один вариант"
      : t === "checkbox"
        ? "Несколько вариантов"
        : "Короткий текст";
  const statusInfo = (s) =>
    ({
      draft: ["Черновик", "badge--draft"],
      review: ["На проверке", "badge--review"],
      published: ["Опубликован", "badge--published"],
      closed: ["Закрыт", ""],
    })[s] || [s, ""];
  function choiceRow(type, value = "", checked = false) {
    return `<div class="option-row"><input class="option-check" type="${type === "checkbox" ? "checkbox" : "radio"}" ${checked ? "checked" : ""}><input class="input option-value" value="${bpEscape(value)}" placeholder="Вариант ответа"><button class="icon-btn remove-option" type="button" aria-label="Удалить вариант">×</button></div>`;
  }
  function textRow(value = "") {
    return `<div class="accepted-answer-row"><input class="input accepted-answer" value="${bpEscape(value)}" placeholder="Допустимый ответ"><button class="icon-btn remove-accepted" type="button">×</button></div>`;
  }
  function questionTemplate(q = {}) {
    questionNo++;
    const mine = !q.author_id || q.author_id === user.id;
    return `<article class="question-builder card ${q.id ? "" : "is-dirty"}" data-question data-id="${q.id || ""}" data-author-id="${q.author_id || user.id}"><div class="question-builder__top"><span class="question-number">${questionNo}</span><div class="question-builder__title"><strong>${typeLabel(q.type || "radio")}</strong><span>Автор: ${bpEscape(q.author_name || user.full_name)} · ${q.id ? "Сохранено" : "Есть изменения"}</span></div>${mine ? '<button class="icon-btn remove-question" type="button" aria-label="Удалить вопрос">×</button>' : ""}</div><div class="stack"><div class="form-group"><label class="label">Текст вопроса</label><textarea class="textarea question-prompt" data-autosize placeholder="Введите формулировку" ${mine ? "" : "disabled"}>${bpEscape(q.prompt || "")}</textarea></div><div class="form-group"><label class="label">Тип ответа</label><select class="select question-type" data-custom-select ${mine ? "" : "disabled"}><option value="radio" ${(q.type || "radio") === "radio" ? "selected" : ""}>Один вариант</option><option value="checkbox" ${q.type === "checkbox" ? "selected" : ""}>Несколько вариантов</option><option value="text" ${q.type === "text" ? "selected" : ""}>Короткий текст</option></select></div><div class="choice-editor"><div class="form-group"><label class="label">Варианты ответа</label><div class="question-options"></div></div>${mine ? '<button class="btn btn--outline btn--small add-option" type="button">+ Добавить вариант</button>' : ""}</div><div class="text-editor" hidden><div class="form-group"><label class="label">Допустимые ответы</label><div class="accepted-answers"></div></div>${mine ? '<button class="btn btn--outline btn--small add-accepted" type="button">+ Допустимый ответ</button>' : ""}<p class="small muted">Регистр, лишние пробелы и ё/е при проверке не учитываются.</p></div><div class="form-group"><label class="label">Пояснение после теста</label><textarea class="textarea explanation" data-autosize placeholder="Необязательно" ${mine ? "" : "disabled"}>${bpEscape(q.explanation || "")}</textarea></div>${mine ? '<div class="question-actions"><button class="btn btn--primary btn--small save-question" type="button">Сохранить вопрос</button></div>' : ""}</div></article>`;
  }
  function fillQuestion($c, q = {}) {
    const type = q.type || "radio",
      choices = q.choices || ["", ""];
    const correct =
      type === "radio"
        ? [Number(q.correct_answer)]
        : Array.isArray(q.correct_answer)
          ? q.correct_answer.map(Number)
          : [];
    const $opts = $c.find(".question-options").empty();
    if (type !== "text")
      choices.forEach((v, i) =>
        $opts.append(choiceRow(type, v, correct.includes(i))),
      );
    const $acc = $c.find(".accepted-answers").empty();
    if (type === "text")
      (q.accepted_answers || [""]).forEach((v) => $acc.append(textRow(v)));
    $c.find(".option-check").attr("name", "q-" + questionNo);
    updateType($c, false);
    bpEnhanceSelect($c.find("select[data-custom-select]"));
    $c.find("textarea").each(function () {
      bpAutosize(this);
    });
  }
  function updateType($c, reset = true) {
    const type = $c.find(".question-type").val();
    $c.find(".question-builder__title strong").text(typeLabel(type));
    $c.find(".choice-editor").prop("hidden", type === "text");
    $c.find(".text-editor").prop("hidden", type !== "text");
    if (type !== "text") {
      const $checks = $c.find(".option-check");
      $checks.attr("type", type === "checkbox" ? "checkbox" : "radio");
      if (type === "radio" && $checks.filter(":checked").length > 1)
        $checks.filter(":checked").slice(1).prop("checked", false);
      if (reset && !$c.find(".option-row").length)
        $c.find(".question-options").append(choiceRow(type), choiceRow(type));
    } else if (reset && !$c.find(".accepted-answer-row").length)
      $c.find(".accepted-answers").append(textRow());
  }
  function markDirty($c) {
    if ($c.data("author-id") !== user.id) return;
    $c.addClass("is-dirty");
    $c.find(".question-builder__title span").text(
      `Автор: ${user.full_name} · Есть изменения`,
    );
  }
  function renumber() {
    $("[data-question]").each(function (i) {
      $(this)
        .find(".question-number")
        .text(i + 1);
      $(this)
        .find(".option-check")
        .attr("name", "q-" + (i + 1));
    });
    questionNo = $("[data-question]").length;
  }
  function renderAuthors() {
    const $a = $("#authors").empty();
    (current.authors || []).forEach((a) => {
      $a.append(
        `<div class="author-row"><div class="author-row__meta"><strong>${bpEscape(a.name)}</strong><span>${a.user_id === current.created_by_id ? "Основной автор" : "Соавтор"}</span></div><div class="quota"><strong>${a.questions_count} / ${a.quota}</strong><span>вопросов</span></div>${a.user_id !== current.created_by_id ? `<button class="icon-btn remove-author" data-user-id="${a.user_id}" type="button">×</button>` : ""}</div>`,
      );
    });
  }
  function summary() {
    const [label, cls] = statusInfo(current.status);
    $("#test-status").attr("class", `badge ${cls}`).text(label);
    $("#summary-count").text(current.questions.length);
    if (current.uses_author_quota) {
      const me = (current.authors || []).find((a) => a.user_id === user.id);
      const n = me?.questions_count || 0;
      $("#summary-quota").text(`${n} / 10`);
      $("#quota-warning").text(
        n >= 10
          ? "Квота выполнена. Все ваши вопросы попадут в итоговый тест."
          : `До авторской квоты не хватает ${10 - n} вопросов.`,
      );
    } else {
      $("#quota-line,#quota-warning,#authors-card").prop("hidden", true);
    }
  }
  function populateGroups() {
    const $g = $("#test-group").empty(),
      $s = $("#test-subject").empty();
    groups.forEach((g) => $g.append($("<option>").val(g.id).text(g.name)));
    [...new Set(groups.map((g) => g.subject))].forEach((s) =>
      $s.append($("<option>").val(s).text(s)),
    );
    $g.val(current.group_id).trigger("bp:refresh");
    $s.val(current.subject).prop("disabled", true).trigger("bp:refresh");
    if (!teacherMode) $g.prop("disabled", true).trigger("bp:refresh");
  }
  function render() {
    document.body.dataset.role = user.role;
    $("#builder-heading").text(current.title);
    $("#test-name").val(current.title);
    $("#lesson-date").val(current.lesson_date || "");
    populateGroups();
    renderAuthors();
    questionNo = 0;
    const $q = $("#question-list").empty();
    (current.questions || [])
      .sort((a, b) => a.sort_order - b.sort_order)
      .forEach((q) => {
        const $c = $(questionTemplate(q));
        $q.append($c);
        fillQuestion($c, q);
      });
    summary();
    if (teacherMode) {
      $("#authors-card").prop("hidden", true);
      $("#builder-back-link")
        .attr("href", `/teacher?group_id=${current.group_id}`)
        .text("← В кабинет");
      $("#submit-review").text("Готово");
    }
    const ro = current.status === "published" || current.status === "closed";
    if (ro) {
      $(".setting-field").prop("disabled", true);
      $(
        "#add-question,#add-author,#save-all,#submit-review,.save-question,.remove-question",
      ).prop("hidden", true);
      $("#save-state").text("Тест опубликован: доступен только просмотр");
    }
  }
  async function loadGroups() {
    groups = teacherMode
      ? (await bpApi("GET", "/api/teacher/overview")).groups
      : await bpApi("GET", "/api/groups");
    if (!groups.length)
      throw new Error("Нет доступных групп. Сначала создайте группу.");
  }
  async function load() {
    current = await bpApi("GET", `/api/tests/${testId}`);
    render();
  }
  async function init() {
    try {
      await loadGroups();
      if (!testId) {
        let gid =
          Number(bpQuery("group_id")) || Number(user.group_id) || groups[0].id;
        if (!groups.some((g) => g.id === gid)) gid = groups[0].id;
        const created = await bpApi("POST", "/api/tests", {
          group_id: gid,
          title: "Новый тест",
          lesson_date: null,
        });
        testId = created.id;
        history.replaceState({}, "", `/create-test?id=${testId}`);
      }
      await load();
    } catch (e) {
      bpToast(e.message);
    }
  }
  async function saveSettings() {
    if (!current || current.status === "published") return;
    $("#save-state").text("Сохраняем изменения…");
    try {
      const payload = {
        title: $("#test-name").val().trim() || "Новый тест",
        lesson_date: $("#lesson-date").val() || null,
      };
      if (teacherMode) payload.group_id = Number($("#test-group").val());
      current = await bpApi("PATCH", `/api/tests/${testId}`, payload);
      $("#builder-heading").text(current.title);
      $("#save-state").text("✓ Все изменения сохранены");
      summary();
    } catch (e) {
      $("#save-state").text("Ошибка сохранения");
      bpToast(e.message);
    }
  }
  $(document).on("input change", ".setting-field", function () {
    if ($(this).is("#test-subject")) return;
    clearTimeout(settingsTimer);
    settingsTimer = setTimeout(saveSettings, 400);
    if ($(this).is("#test-group")) {
      const g = groups.find((x) => x.id === Number($(this).val()));
      if (g) $("#test-subject").val(g.subject).trigger("bp:refresh");
    }
  });
  $(document).on(
    "input change",
    "[data-question] input,[data-question] textarea,[data-question] select",
    function () {
      markDirty($(this).closest("[data-question]"));
    },
  );
  $(document).on("change", ".question-type", function () {
    updateType($(this).closest("[data-question]"));
    markDirty($(this).closest("[data-question]"));
  });
  $(document).on("click", ".add-option", function () {
    const $c = $(this).closest("[data-question]"),
      type = $c.find(".question-type").val();
    $c.find(".question-options").append(choiceRow(type));
    renumber();
    markDirty($c);
  });
  $(document).on("click", ".remove-option", function () {
    $(this).closest(".option-row").remove();
    markDirty($(this).closest("[data-question]"));
  });
  $(document).on("click", ".add-accepted", function () {
    const $c = $(this).closest("[data-question]");
    $c.find(".accepted-answers").append(textRow());
    markDirty($c);
  });
  $(document).on("click", ".remove-accepted", function () {
    $(this).closest(".accepted-answer-row").remove();
    markDirty($(this).closest("[data-question]"));
  });
  $("#add-question").on("click", function () {
    const $c = $(questionTemplate());
    $("#question-list").append($c);
    fillQuestion($c, { type: "radio", choices: ["", ""] });
    renumber();
    summary();
    $c[0].scrollIntoView({ behavior: "smooth", block: "center" });
  });
  function payload($c) {
    const type = $c.find(".question-type").val(),
      prompt = $c.find(".question-prompt").val().trim(),
      explanation = $c.find(".explanation").val().trim() || null;
    if (type === "text")
      return {
        type,
        prompt,
        choices: null,
        correct_answer: null,
        accepted_answers: $c
          .find(".accepted-answer")
          .map((_, x) => $(x).val().trim())
          .get()
          .filter(Boolean),
        explanation,
      };
    const choices = $c
        .find(".option-value")
        .map((_, x) => $(x).val().trim())
        .get()
        .filter(Boolean),
      correct = [];
    $c.find(".option-row").each(function (i) {
      if ($(this).find(".option-check").is(":checked")) correct.push(i);
    });
    return {
      type,
      prompt,
      choices,
      correct_answer: type === "radio" ? (correct[0] ?? null) : correct,
      accepted_answers: null,
      explanation,
    };
  }
  async function saveQuestion($c) {
    const data = payload($c),
      id = Number($c.data("id")) || null;
    const q = id
      ? await bpApi("PUT", `/api/tests/questions/${id}`, data)
      : await bpApi("POST", `/api/tests/${testId}/questions`, data);
    $c.data("id", q.id).attr("data-id", q.id).removeClass("is-dirty");
    $c.find(".question-builder__title span").text(
      `Автор: ${user.full_name} · Сохранено`,
    );
    return q;
  }
  $(document).on("click", ".save-question", async function () {
    try {
      await saveQuestion($(this).closest("[data-question]"));
      await load();
      bpToast("Вопрос сохранён");
    } catch (e) {
      bpToast(e.message);
    }
  });
  $(document).on("click", ".remove-question", async function () {
    const $c = $(this).closest("[data-question]"),
      id = Number($c.data("id"));
    if (!confirm("Удалить вопрос?")) return;
    try {
      if (id) await bpApi("DELETE", `/api/tests/questions/${id}`);
      $c.remove();
      renumber();
      await load();
    } catch (e) {
      bpToast(e.message);
    }
  });
  async function saveAll() {
    if (saving) return;
    saving = true;
    try {
      await saveSettings();
      const cards = $("[data-question].is-dirty").toArray();
      for (const el of cards) await saveQuestion($(el));
      await load();
      bpToast("Всё сохранено");
    } finally {
      saving = false;
    }
  }
  $("#save-all").on("click", () => saveAll().catch((e) => bpToast(e.message)));
  $("#submit-review").on("click", async function () {
    try {
      await saveAll();
      await bpApi("POST", `/api/tests/${testId}/submit-review`);
      if (teacherMode) location.href = `/teacher?group_id=${current.group_id}`;
      else {
        await load();
        bpToast("Тест отправлен на проверку");
      }
    } catch (e) {
      bpToast(e.message);
    }
  });
  $("#add-author").on("click", async function () {
    try {
      const people = await bpApi("GET", "/api/users/group"),
        existing = new Set((current.authors || []).map((a) => a.user_id)),
        $s = $("#author-select").empty();
      people
        .filter((p) => !existing.has(p.id))
        .forEach((p) => $s.append($("<option>").val(p.id).text(p.full_name)));
      $s.trigger("bp:refresh");
      if (!$s.find("option").length) return bpToast("Нет доступных соавторов");
      bpOpenModal("#author-modal");
    } catch (e) {
      bpToast(e.message);
    }
  });
  $("#confirm-author").on("click", async function () {
    try {
      await bpApi("POST", `/api/tests/${testId}/authors`, {
        user_id: Number($("#author-select").val()),
      });
      bpCloseModal("#author-modal");
      await load();
    } catch (e) {
      bpToast(e.message);
    }
  });
  $(document).on("click", ".remove-author", async function () {
    if (!confirm("Удалить соавтора?")) return;
    try {
      await bpApi(
        "DELETE",
        `/api/tests/${testId}/authors/${$(this).data("user-id")}`,
      );
      await load();
    } catch (e) {
      bpToast(e.message);
    }
  });
  await init();
});
