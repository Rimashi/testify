$(function () {
  const $error = $("#auth-error");
  function fail(e) {
    $error.text(e?.message || e || "Ошибка").prop("hidden", false);
  }
  function clear() {
    $error.text("").prop("hidden", true);
  }

  $(".auth-tab[data-auth-target]").on("click", function () {
    $(".auth-tab[data-auth-target]").removeClass("is-active");
    $(this).addClass("is-active");
    $(".auth-form").removeClass("is-active");
    $("#" + $(this).data("auth-target")).addClass("is-active");
    clear();
  });

  $("[data-demo-email]").on("click", function () {
    $("#login-email").val($(this).data("demo-email"));
    $("#login-password").val("password123");
    $("#remember").prop("checked", false);
    $("#login-form").trigger("submit");
  });

  bpApi("GET", "/api/groups")
    .then((groups) => {
      const $s = $("#reg-group")
        .empty()
        .append('<option value="">Без группы</option>');
      groups.forEach((g) =>
        $s.append($("<option>").val(g.id).text(`${g.name} · ${g.subject}`)),
      );
      $s.trigger("bp:refresh");
    })
    .catch(() => {});

  $("#login-form").on("submit", async function (e) {
    e.preventDefault();
    clear();
    try {
      const result = await bpApi("POST", "/api/auth/login", {
        email: $("#login-email").val().trim(),
        password: $("#login-password").val(),
        remember: $("#remember").is(":checked"),
      });
      const next = bpQuery("next");
      if (next) {
        try {
          const destination = new URL(next, location.origin);
          if (destination.origin === location.origin && /^https?:$/.test(destination.protocol)) {
            return (location.href = destination.href);
          }
        } catch (_) { /* Invalid redirect: use role home. */ }
      }
      const role = result?.user?.role;
      location.href =
        role === "admin" ? "/admin" : role === "teacher" ? "/teacher" : "/";
    } catch (e2) {
      fail(e2);
    }
  });
  $("#register-form").on("submit", async function (e) {
    e.preventDefault();
    clear();
    try {
      await bpApi("POST", "/api/auth/register", {
        first_name: $("#reg-first-name").val().trim(),
        last_name: $("#reg-last-name").val().trim(),
        middle_name: $("#reg-middle-name").val().trim() || null,
        group_id: $("#reg-group").val() ? Number($("#reg-group").val()) : null,
        email: $("#reg-email").val().trim(),
        password: $("#reg-password").val(),
      });
      location.href = "/";
    } catch (e2) {
      fail(e2);
    }
  });
});
