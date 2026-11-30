$(async function () {
  $("#view-back").on("click", () => history.back());
  const user = await bpUserReady;
  if (!user) return;
  const id = Number(bpQuery("id"));
  if (!id) {
    bpToast("Не указан id теста");
    return;
  }
  try {
    let t;
    if (user.role === "student") t = await bpApi("GET", `/api/tests/${id}`);
    else t = await bpApi("GET", `/api/library/tests/${id}`);
    const status = {
      draft: ["Черновик", "badge--draft"],
      review: ["На проверке", "badge--review"],
      published: ["Опубликован", "badge--published"],
      closed: ["Закрыт", ""],
    }[t.status] || [t.status, ""];
    $("#view-title").text(t.title);
    const meta = [
      t.group_name,
      t.subject,
      t.lesson_date ? bpFmtDate(t.lesson_date) : null,
      `${t.questions.length} вопросов`,
    ].filter(Boolean);
    $("#view-meta").html(
      meta.map((x) => `<span>${bpEscape(x)}</span>`).join(""),
    );
    $("#view-status").attr("class", `badge ${status[1]}`).text(status[0]);
    const authorItems = t.uses_author_quota
      ? (t.authors || []).map((a) => a.name)
      : [t.created_by_name || "Преподаватель"];
    const authors = authorItems.filter(Boolean).join(", ");
    $("#view-authors-wrap span").text(
      authorItems.length === 1 ? "Автор" : "Авторы",
    );
    $("#view-authors").text(authors || "—");
    $("#view-type").text(
      t.uses_author_quota ? "Студенческий" : "Преподавательский",
    );
    $("#view-count").text(t.questions.length);
    if (user.role === "student") $("#view-word").prop("hidden", true);
    else
      $("#view-word").on(
        "click",
        () => (location.href = `/api/library/tests/${id}/docx`),
      );
    const $root = $("#preview-list").empty();
    (t.questions || [])
      .sort((a, b) => a.sort_order - b.sort_order)
      .forEach((q, i) => {
        const label =
          q.type === "radio"
            ? "Один вариант"
            : q.type === "checkbox"
              ? "Несколько вариантов"
              : "Короткий текст";
        let answers = "";
        if (q.type === "text") {
          answers = (q.accepted_answers || [])
            .map(
              (a) =>
                `<div class="preview-answer is-correct">${bpEscape(a)} · правильный</div>`,
            )
            .join("");
        } else {
          const correct =
            q.type === "radio"
              ? [Number(q.correct_answer)]
              : (q.correct_answer || []).map(Number);
          answers = (q.choices || [])
            .map(
              (a, j) =>
                `<div class="preview-answer ${correct.includes(j) ? "is-correct" : ""}">${bpEscape(a)}${correct.includes(j) ? " · правильный" : ""}</div>`,
            )
            .join("");
        }
        $root.append(
          `<article class="preview-question card"><div class="preview-question__head"><strong>${i + 1}. ${bpEscape(q.prompt)}</strong><span>${label}</span></div><div class="preview-question__answers">${answers}</div>${q.explanation ? `<p class="small muted" style="margin-top:12px">${bpEscape(q.explanation)}</p>` : ""}</article>`,
        );
      });
  } catch (e) {
    bpToast(e.message);
  }
});
