$(async function () {
  const user = await bpUserReady;
  if (!user) return;
  const id = Number(bpQuery("attempt_id"));
  if (!id) {
    bpToast("Не указан attempt_id");
    return;
  }
  try {
    const r = await bpApi("GET", `/api/attempts/${id}/result`);
    const p = Math.round(Number(r.percentage || 0));
    $("#result-percent").text(p + "%");
    $("#result-heading").text(
      p >= 90
        ? "Отличный результат"
        : p >= 75
          ? "Хороший результат"
          : p >= 51
            ? "Тест завершён"
            : "Результат сохранён",
    );
    $("#result-title").text(r.test_title);
    $("#result-ratio").text(
      `${r.correct_count} из ${r.total_questions} правильных`,
    );
    $("#result-score").text(`+${r.score} балла`);
    $("#result-date").text(r.submitted_at ? bpFmtDate(r.submitted_at) : "");
    const $list = $("#review-list").empty();
    r.review.forEach((q, i) => {
      const type =
        q.type === "radio"
          ? "Один вариант ответа"
          : q.type === "checkbox"
            ? "Несколько вариантов"
            : "Короткий текст";
      const fmt = (v) => {
        if (Array.isArray(v))
          return v.map((n) => q.choices?.[Number(n)] ?? n).join(", ");
        if (q.type === "radio" && typeof v === "number")
          return q.choices?.[v] ?? v;
        return v == null ? "—" : String(v);
      };
      const correct =
        q.type === "text"
          ? (q.accepted_answers || []).join(", ")
          : fmt(q.correct_answer);
      $list.append(
        `<article class="review-card card"><div class="review-card__top"><div><strong>${i + 1}. ${bpEscape(q.prompt)}</strong><p class="small muted">${type}</p></div><span class="badge ${q.is_correct ? "badge--published" : ""}" ${q.is_correct ? "" : 'style="color:var(--red)"'}>${q.is_correct ? "Верно" : "Ошибка"}</span></div><div class="review-answer ${q.is_correct ? "is-correct" : "is-wrong"}">Ваш ответ: ${bpEscape(fmt(q.answer))}</div>${q.is_correct ? "" : `<div class="review-answer is-correct" style="margin-top:6px">Правильный ответ: ${bpEscape(correct)}</div>`}${q.explanation ? `<p class="small muted" style="margin-top:10px">${bpEscape(q.explanation)}</p>` : ""}</article>`,
      );
    });
  } catch (e) {
    bpToast(e.message);
  }
});
