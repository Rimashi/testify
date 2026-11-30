$(async function () {
  const user = await bpUserReady;
  if (!user) return;
  if (user.role !== "student")
    return location.replace(user.role === "teacher" ? "/teacher" : "/admin");
  const testId = Number(bpQuery("test_id"));
  if (!testId) {
    bpToast("Не указан test_id");
    return;
  }
  let attempt,
    questions = [],
    responses = {},
    current = 0,
    timerHandle,
    submitting = false,
    textTimer;
  try {
    attempt = await bpApi("POST", `/api/tests/${testId}/attempts/start`);
    questions = attempt.questions || [];
    responses = attempt.answers || {};
    $("#test-title").text(attempt.test.title);
    $("#test-subject").text(attempt.test.subject);
  } catch (e) {
    bpToast(e.message);
    setTimeout(() => (location.href = "/"), 1200);
    return;
  }
  const answered = (q) => {
    const v = responses[q.id];
    return Array.isArray(v)
      ? v.length > 0
      : v !== undefined && v !== null && String(v).trim() !== "";
  };
  function progress() {
    const n = questions.filter(answered).length,
      p = questions.length ? Math.round((n / questions.length) * 100) : 0;
    $("#progress-answered").text(`Отвечено ${n} из ${questions.length}`);
    $("#progress-percent").text(p + "%");
    $("#progress-bar").css("width", p + "%");
  }
  function map() {
    const $m = $("#question-map").empty();
    questions.forEach((q, i) =>
      $m.append(
        `<button class="question-map__item ${i === current ? "is-current" : ""} ${answered(q) ? "is-done" : ""}" type="button" data-index="${i}">${i + 1}</button>`,
      ),
    );
  }
  function render() {
    const q = questions[current];
    if (!q) return;
    $("#question-index").text(`Вопрос ${current + 1}`);
    $("#question-title").text(q.prompt);
    $("#question-hint").text(
      q.type === "checkbox"
        ? "Можно выбрать несколько вариантов."
        : q.type === "radio"
          ? "Выберите один вариант."
          : "Введите короткий ответ.",
    );
    const saved = responses[q.id],
      $list = $("#answer-list").empty();
    if (q.type === "text")
      $list.append(
        `<div class="form-group"><input class="input" id="text-answer" autocomplete="off" value="${bpEscape(saved ?? "")}" placeholder="Ваш ответ"></div>`,
      );
    else
      (q.choices || []).forEach((c, i) => {
        const selected =
          q.type === "radio"
            ? Number(saved) === i
            : Array.isArray(saved) && saved.map(Number).includes(i);
        $list.append(
          `<label class="answer ${q.type === "checkbox" ? "answer--checkbox" : ""} ${selected ? "is-selected" : ""}" data-index="${i}"><input type="${q.type}" ${selected ? "checked" : ""}><span class="answer__control"></span><span class="answer__text"><strong>${bpEscape(c)}</strong></span></label>`,
        );
      });
    $("#prev-question").prop("disabled", current === 0);
    $("#next-question").text(
      current === questions.length - 1 ? "Завершить тест" : "Следующий вопрос",
    );
    progress();
    map();
  }
  async function save(q, v) {
    responses[q.id] = v;
    progress();
    map();
    try {
      await bpApi(
        "PUT",
        `/api/attempts/${attempt.attempt_id}/answers/${q.id}`,
        { answer: v },
      );
    } catch (e) {
      bpToast("Не удалось сохранить ответ: " + e.message);
    }
  }
  $("#answer-list").on("click", ".answer", function (e) {
    e.preventDefault();
    const q = questions[current],
      idx = Number($(this).data("index"));
    if (q.type === "radio") {
      $("#answer-list .answer")
        .removeClass("is-selected")
        .find("input")
        .prop("checked", false);
      $(this).addClass("is-selected").find("input").prop("checked", true);
      save(q, idx);
    } else {
      let arr = Array.isArray(responses[q.id])
        ? responses[q.id].map(Number)
        : [];
      arr = arr.includes(idx) ? arr.filter((x) => x !== idx) : [...arr, idx];
      $(this)
        .toggleClass("is-selected")
        .find("input")
        .prop("checked", $(this).hasClass("is-selected"));
      save(
        q,
        arr.sort((a, b) => a - b),
      );
    }
  });
  $("#answer-list").on("input", "#text-answer", function () {
    const q = questions[current],
      v = $(this).val();
    responses[q.id] = v;
    progress();
    map();
    clearTimeout(textTimer);
    textTimer = setTimeout(() => save(q, v), 400);
  });
  $("#question-map").on("click", ".question-map__item", function () {
    current = Number($(this).data("index"));
    render();
  });
  $("#prev-question").on("click", () => {
    if (current > 0) {
      current--;
      render();
    }
  });
  $("#next-question").on("click", () => {
    if (current < questions.length - 1) {
      current++;
      render();
    } else requestFinish();
  });
  $("#finish-test").on("click", requestFinish);
  $("#confirm-finish").on("click", submit);
  function requestFinish() {
    const left = questions.filter((q) => !answered(q)).length;
    if (left) {
      $("#finish-message").text(
        `Вы ответили не на все вопросы: осталось ${left}. Уверены, что хотите завершить тестирование?`,
      );
      bpOpenModal("#finish-modal");
    } else submit();
  }
  async function submit() {
    if (submitting) return;
    submitting = true;
    try {
      const r = await bpApi(
        "POST",
        `/api/attempts/${attempt.attempt_id}/submit`,
      );
      location.href = `/results?attempt_id=${r.attempt_id}`;
    } catch (e) {
      submitting = false;
      bpToast(e.message);
    }
  }
  function timer() {
    const left = Math.max(
      0,
      Math.floor((new Date(attempt.deadline).getTime() - Date.now()) / 1000),
    );
    $("#timer").text(
      `${String(Math.floor(left / 60)).padStart(2, "0")}:${String(left % 60).padStart(2, "0")}`,
    );
    if (left <= 0) {
      clearInterval(timerHandle);
      submit();
    }
  }
  render();
  timer();
  timerHandle = setInterval(timer, 1000);
});
