$(async function () {
  const user = await bpUserReady;
  if (!user) return;
  if (user.role !== "student")
    return location.replace(user.role === "teacher" ? "/teacher" : "/admin");
  try {
    const data = await bpApi("GET", "/api/dashboard");
    $("#hello-name").text(data.user.first_name || "");
    const bits = [
      data.user.group,
      data.user.subject,
      data.user.semester,
    ].filter(Boolean);
    $("#group-line").text(bits.join("  |  "));
    $("#stat-points").text(data.stats.points);
    $("#stat-passed").text(data.stats.tests_passed);
    $("#stat-authored").text(data.stats.tests_authored);
    const $tests = $("#available-tests").empty();
    if (!data.available_tests.length)
      $tests.append(
        '<div class="empty-state card">Сейчас нет открытых тестов. Если преподаватель откроет тест лично вам, он появится здесь.</div>',
      );
    data.available_tests.forEach((t) => {
      const author = (t.authors || []).join(", ") || t.created_by_name || "—";
      $tests.append(
        `<article class="current-test-card card"><svg class="current-test-card__art" viewBox="0 0 220 220" aria-hidden="true"><circle cx="110" cy="110" r="70"></circle></svg><div class="current-test-card__head"><h3>${bpEscape(t.title)}</h3><span class="current-test-card__deadline">${bpEscape(bpFmtDeadline(t.closes_at))}</span></div><div class="current-test-card__content"><div class="current-test-card__info"><span>${t.questions_count} вопросов</span><span>Автор: ${bpEscape(author)}</span></div><a class="btn btn--primary" href="/test?test_id=${t.id}">Начать тест</a></div></article>`,
      );
    });
    const $recent = $("#recent-results").empty();
    if (!data.recent.length)
      $recent.append(
        '<div class="empty-state card">Пока нет завершённых тестов.</div>',
      );
    data.recent
      .slice(0, 4)
      .forEach((r) =>
        $recent.append(
          `<a class="result-card" href="/results?attempt_id=${r.attempt_id}"><span class="result-card__main"><strong>${bpEscape(r.title)}</strong><span>${bpEscape(bpFmtDate(r.submitted_at))}</span></span><span class="result-card__score"><strong>${r.correct_count} из ${r.total_questions}</strong><span>+${r.score} балла</span></span><span class="result-card__link">Посмотреть разбор →</span></a>`,
        ),
      );
  } catch (e) {
    bpToast(e.message);
  }
});
