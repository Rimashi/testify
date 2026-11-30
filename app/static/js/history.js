$(async function () {
  const user = await bpUserReady;
  if (!user) return;
  if (user.role !== "student")
    return location.replace(user.role === "teacher" ? "/teacher" : "/admin");
  let items = [];
  function render() {
    const q = $("#history-search").val().trim().toLowerCase(),
      score = $("#history-filter").val();
    const $r = $("#history-grid").empty();
    const visible = items.filter(
      (x) =>
        (!q ||
          String(x.test_title || x.description || "")
            .toLowerCase()
            .includes(q)) &&
        (score === "all" || String(x.points) === String(score)),
    );
    if (!visible.length)
      $r.append(
        '<div class="empty-state card">По выбранному фильтру ничего нет.</div>',
      );
    visible.forEach((x) => {
      const attempt = x.kind === "attempt";
      const title = x.test_title || x.description || "Начисление";
      const main = attempt
        ? `${x.correct_count || 0} из ${x.total_questions || 0}`
        : x.points > 0
          ? "Авторская квота выполнена"
          : "Квота не выполнена";
      const action =
        attempt && x.attempt_id
          ? `<a class="history-card__action" href="/results?attempt_id=${x.attempt_id}">Посмотреть разбор →</a>`
          : `<span class="history-card__action muted">Авторство</span>`;
      $r.append(
        `<article class="history-card" data-score="${x.points}" data-title="${bpEscape(title.toLowerCase())}"><div class="history-card__main"><strong>${bpEscape(title)}</strong><span>${bpEscape(bpFmtDate(x.created_at))}</span></div><div class="history-card__score"><strong>${bpEscape(main)}</strong><span>${x.points >= 0 ? "+" : ""}${x.points} балла</span></div>${action}</article>`,
      );
    });
  }
  try {
    items = await bpApi("GET", "/api/dashboard/history");
    render();
  } catch (e) {
    bpToast(e.message);
  }
  $("#history-search").on("input", render);
  $("#history-filter").on("change", render);
});
