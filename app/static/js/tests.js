$(async function () {
  const user = await bpUserReady;
  if (!user) return;
  if (user.role === "admin") return location.replace("/admin");
  if (user.role === "teacher") return location.replace("/teacher");
  let items = [];
  const labels = {
    draft: ["Черновик", "badge--draft"],
    review: ["На проверке", "badge--review"],
    published: ["Опубликован", "badge--published"],
    closed: ["Закрыт", ""],
  };
  function render(filter = "all") {
    const counts = { all: items.length, draft: 0, review: 0, published: 0 };
    items.forEach((x) => {
      if (counts[x.status] !== undefined) counts[x.status]++;
    });
    $(".status-filter").each(function () {
      const f = $(this).data("filter");
      $(this)
        .find("span")
        .text(counts[f] ?? 0);
    });
    const shown = items.filter((x) => filter === "all" || x.status === filter),
      $root = $("#my-tests").empty();
    shown.forEach((t) => {
      const [label, cls] = labels[t.status] || [t.status, ""];
      const href =
        t.status === "published"
          ? `/test-view?id=${t.id}`
          : `/create-test?id=${t.id}`;
      $root.append(
        `<article class="my-test-card card" data-status="${t.status}" data-href="${href}" tabindex="0"><div class="my-test-card__main"><h3>${bpEscape(t.title)}</h3><span>${t.questions.length || t.questions_count || 0} вопросов</span></div><div class="my-test-card__aside"><span class="badge ${cls}">${label}</span>${["draft", "review"].includes(t.status) && !t.attempts_count ? `<button class="btn btn--danger btn--small" type="button" data-delete-test="${t.id}">Удалить</button>` : ""}</div></article>`,
      );
    });
    $("#tests-empty").prop("hidden", shown.length > 0);
  }
  try {
    items = await bpApi("GET", "/api/tests/mine");
    render();
  } catch (e) {
    bpToast(e.message);
  }
  $(".status-filter").on("click", function () {
    $(".status-filter").removeClass("is-active");
    $(this).addClass("is-active");
    render($(this).data("filter"));
  });
  $(document).on("click", ".my-test-card", function (e) {
    if ($(e.target).closest("button,a").length) return;
    location.href = $(this).data("href");
  });
  $(document).on("keydown", ".my-test-card", function (e) {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      location.href = $(this).data("href");
    }
  });
  $(document).on("click", "[data-delete-test]", async function (e) {
    e.stopPropagation();
    if (!confirm("Удалить этот тест?")) return;
    try {
      await bpApi("DELETE", `/api/tests/${$(this).data("delete-test")}`);
      items = await bpApi("GET", "/api/tests/mine");
      render($(".status-filter.is-active").data("filter"));
      bpToast("Тест удалён");
    } catch (err) {
      bpToast(err.message);
    }
  });
});
