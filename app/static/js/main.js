(function ($) {
  "use strict";

  const STORAGE_KEY = "bp-theme";
  const ICONS = {
    bell: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9"></path><path d="M10 21h4"></path></svg>',
    sun: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"></circle><path d="M12 2v2M12 20v2M4.93 4.93l1.42 1.42M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.42-1.42M17.66 6.34l1.41-1.41"></path></svg>',
    moon: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"></path></svg>',
    eye: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2.5 12s3.4-6 9.5-6 9.5 6 9.5 6-3.4 6-9.5 6S2.5 12 2.5 12z"></path><circle cx="12" cy="12" r="2.8"></circle></svg>',
    eyeOff:
      '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m3 3 18 18"></path><path d="M10.6 6.2A10.7 10.7 0 0 1 12 6c6.1 0 9.5 6 9.5 6a17 17 0 0 1-2.4 3.2"></path><path d="M6.2 6.2C3.8 8 2.5 12 2.5 12s3.4 6 9.5 6a9.5 9.5 0 0 0 3.1-.5"></path></svg>',
    logout:
      '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 17l5-5-5-5"></path><path d="M15 12H3"></path><path d="M21 19V5a2 2 0 0 0-2-2h-6"></path></svg>',
    home: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 11.5 12 4l9 7.5"></path><path d="M5.5 10.5V20h13v-9.5"></path><path d="M9.5 20v-6h5v6"></path></svg>',
    tests:
      '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="3" width="16" height="18" rx="2"></rect><path d="M8 8h8M8 12h8M8 16h5"></path></svg>',
    history:
      '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"></path><path d="M3 4v4h4M12 7v5l3 2"></path></svg>',
    library:
      '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v16H6.5A2.5 2.5 0 0 0 4 21.5z"></path><path d="M4 5.5v16M8 7h8M8 11h8"></path></svg>',
    admin:
      '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h16v14H4z"></path><path d="M8 9h8M8 13h5"></path></svg>',
  };

  function apiErrorMessage(payload, status) {
    const detail = payload?.detail ?? payload?.message;
    if (Array.isArray(detail))
      return detail.map((x) => x?.msg || String(x)).join("; ");
    if (typeof detail === "string") return detail;
    return `HTTP ${status}`;
  }

  window.bpApi = function (method, url, data) {
    return new Promise(function (resolve, reject) {
      $.ajax({
        url,
        method,
        data: data === undefined ? undefined : JSON.stringify(data),
        contentType: data === undefined ? undefined : "application/json",
        dataType: "json",
      })
        .done(resolve)
        .fail(function (xhr) {
          const error = new Error(
            apiErrorMessage(xhr.responseJSON, xhr.status),
          );
          error.status = xhr.status;
          if (xhr.status === 401 && location.pathname !== "/login") {
            location.href =
              "/login?next=" +
              encodeURIComponent(location.pathname + location.search);
          }
          reject(error);
        });
    });
  };

  window.bpQuery = (key) => new URLSearchParams(location.search).get(key);
  window.bpEscape = function (value) {
    return $("<div>")
      .text(value == null ? "" : String(value))
      .html();
  };
  window.bpFmtDate = function (value, withTime = false) {
    if (!value) return "";
    const d = new Date(value);
    if (Number.isNaN(d.getTime())) return String(value);
    return new Intl.DateTimeFormat(
      "ru-RU",
      withTime
        ? { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }
        : { day: "2-digit", month: "short", year: "numeric" },
    ).format(d);
  };
  window.bpFmtDeadline = function (value) {
    if (!value) return "без срока";
    const d = new Date(value);
    if (Number.isNaN(d.getTime())) return String(value);
    return (
      "до " +
      new Intl.DateTimeFormat("ru-RU", {
        day: "2-digit",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
      }).format(d)
    );
  };

  function getTheme() {
    return localStorage.getItem(STORAGE_KEY) || "dark";
  }
  function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem(STORAGE_KEY, theme);
    $("[data-theme-toggle]").each(function () {
      const isDark = theme === "dark";
      $(this)
        .attr(
          "aria-label",
          isDark ? "Включить светлую тему" : "Включить тёмную тему",
        )
        .html(ICONS[isDark ? "sun" : "moon"]);
    });
  }

  function navLink(href, label, key, active) {
    return `<a class="app-nav__link ${active === key ? "is-active" : ""}" href="${href}">${label}</a>`;
  }
  function mobileNavLink(href, label, key, active, icon) {
    return `<a class="mobile-bottom-nav__link ${active === key ? "is-active" : ""}" href="${href}">${ICONS[icon] || ""}<span>${label}</span></a>`;
  }

  async function loadNotifications() {
    try {
      const items = await window.bpApi("GET", "/api/notifications");
      const $list = $(".notification-list").empty();
      const hasUnread = items.some((item) => item.unread);
      $(".notification-trigger").toggleClass("notifications-read", !hasUnread);
      if (!items.length) {
        $list.append(
          '<div class="notification-item"><span class="notification-item__body"><strong>Новых оповещений нет</strong></span></div>',
        );
        $(".notification-trigger").addClass("notifications-read");
        return;
      }
      items.forEach((item) => {
        $list.append(
          `<a class="notification-item ${item.unread ? "is-new" : ""}" href="${bpEscape(item.href || "#")}"><span class="notification-item__body"><strong>${bpEscape(item.title)}</strong><span>${bpEscape(item.text || "")}</span></span><time>${bpEscape(item.time_label || "")}</time></a>`,
        );
      });
    } catch (_) {
      // Oповещения не должны ломать страницу при временной ошибке.
    }
  }

  function buildHeader($target, user) {
    const active = $target.data("active") || "";
    const role = user.role;
    const roleLabel =
      role === "teacher"
        ? "Преподаватель"
        : role === "admin"
          ? "Администратор"
          : "Студент";
    const home =
      role === "teacher" ? "/teacher" : role === "admin" ? "/admin" : "/";
    let nav = "",
      mobile = "";
    if (role === "student") {
      nav =
        navLink("/", "Главная", "home", active) +
        navLink("/tests", "Тесты", "tests", active) +
        navLink("/history", "История", "history", active);
      mobile =
        mobileNavLink("/", "Главная", "home", active, "home") +
        mobileNavLink("/tests", "Тесты", "tests", active, "tests") +
        mobileNavLink("/history", "История", "history", active, "history");
    } else if (role === "teacher") {
      nav =
        navLink("/teacher", "Кабинет", "teacher", active) +
        navLink("/test-library", "База тестов", "library", active) +
        navLink("/groups", "Группы", "groups", active);
      mobile =
        mobileNavLink("/teacher", "Кабинет", "teacher", active, "home") +
        mobileNavLink(
          "/test-library",
          "База тестов",
          "library",
          active,
          "library",
        );
    } else {
      nav =
        navLink("/admin", "Админка", "admin", active) +
        navLink("/test-library", "База тестов", "library", active) +
        navLink("/groups", "Группы", "groups", active);
      mobile =
        mobileNavLink("/admin", "Админка", "admin", active, "admin") +
        mobileNavLink(
          "/test-library",
          "База тестов",
          "library",
          active,
          "library",
        );
    }
    $target.addClass("app-header").html(`
      <div class="app-header__inner">
        <a class="brand" href="${home}" aria-label="Testify"><span class="brand__text">Testify</span></a>
        <nav class="app-nav" aria-label="Главная навигация">${nav}</nav>
        <div class="app-header__actions">
          <button class="icon-btn notification-trigger notifications-read" type="button" data-notifications-toggle aria-label="Оповещения">${ICONS.bell}</button>
          <button class="icon-btn" type="button" data-theme-toggle aria-label="Сменить тему"></button>
          <span class="header-separator"></span>
          <div class="user-chip"><span class="user-chip__meta"><strong>${bpEscape(user.full_name)}</strong><span>${roleLabel}</span></span></div>
          <button class="icon-btn header-logout" type="button" data-logout aria-label="Выйти" title="Выйти">${ICONS.logout}<span>Выйти</span></button>
          <div class="notification-popover" data-notification-popover hidden>
            <div class="notification-popover__head"><strong>Оповещения</strong><button class="notification-popover__all" type="button" data-mark-all>Прочитать все</button></div>
            <div class="notification-list"><div class="notification-item"><span class="notification-item__body"><strong>Загрузка…</strong></span></div></div>
          </div>
        </div>
      </div>`);
    if (role === "teacher" || role === "admin") mobile += mobileNavLink("/groups", "Группы", "groups", active, "admin");
    $(".mobile-bottom-nav").remove();
    $("body").append(
      `<nav class="mobile-bottom-nav" aria-label="Мобильная навигация">${mobile}</nav>`,
    );
    applyTheme(getTheme());
    loadNotifications();
  }

  window.bpUserReady = (async function () {
    if (location.pathname === "/login") return null;
    try {
      const user = await window.bpApi("GET", "/api/auth/me");
      window.bpUser = user;
      $("[data-app-header]").each(function () {
        buildHeader($(this), user);
      });
      return user;
    } catch (_) {
      return null;
    }
  })();

  function showToast(message) {
    let $toast = $(".toast");
    if (!$toast.length)
      $toast = $('<div class="toast" role="status"></div>').appendTo("body");
    $toast.text(message).addClass("is-visible");
    clearTimeout(window.__bpToastTimer);
    window.__bpToastTimer = setTimeout(
      () => $toast.removeClass("is-visible"),
      2400,
    );
  }
  window.bpToast = showToast;

  function closeAllSelects(except) {
    $(".custom-select.is-open").each(function () {
      if (except && this === except) return;
      const $root = $(this),
        $menu = $root.data("selectMenu");
      $root.removeClass("is-open");
      if ($menu) $menu.prop("hidden", true).removeClass("is-positioned");
      $root.find(".custom-select__button").attr("aria-expanded", "false");
    });
  }
  function positionSelectMenu($root) {
    if (!$root?.length || !$root.hasClass("is-open")) return;
    const $button = $root.find(".custom-select__button"),
      $menu = $root.data("selectMenu");
    if (!$menu?.length || !$button.length) return;
    const rect = $button[0].getBoundingClientRect(),
      gap = 6;
    const below = innerHeight - rect.bottom - gap - 8,
      above = rect.top - gap - 8;
    const placeAbove = below < 180 && above > below;
    const available = Math.max(120, Math.min(300, placeAbove ? above : below));
    const width = Math.max(160, Math.min(rect.width, innerWidth - 16));
    const left = Math.max(8, Math.min(rect.left, innerWidth - width - 8));
    $menu
      .css({
        position: "fixed",
        left: left + "px",
        width: width + "px",
        maxHeight: available + "px",
        top: placeAbove ? "auto" : rect.bottom + gap + "px",
        bottom: placeAbove ? innerHeight - rect.top + gap + "px" : "auto",
      })
      .addClass("is-positioned");
  }
  function positionOpenSelects() {
    $(".custom-select.is-open").each(function () {
      positionSelectMenu($(this));
    });
  }
  function enhanceSelect(select) {
    const $native = $(select);
    if (!$native.length || $native.data("enhanced")) return;
    $native.data("enhanced", true).addClass("custom-select__native");
    const $shell = $('<div class="custom-select"></div>');
    const $button = $(
      '<button class="custom-select__button" type="button" aria-expanded="false"><span></span><i class="custom-select__arrow"></i></button>',
    );
    const $menu = $(
      '<div class="custom-select__menu custom-select__menu--portal" hidden></div>',
    ).appendTo("body");
    $native.wrap($shell);
    const $root = $native.parent();
    $native.after($button);
    $root.data("selectMenu", $menu);
    function rebuild() {
      $menu.empty();
      $native.find("option").each(function () {
        const $o = $(this);
        $menu.append(
          $("<button>", {
            type: "button",
            class: "custom-select__option",
            "data-value": $o.val(),
            text: $o.text(),
          })
            .prop("disabled", $o.prop("disabled"))
            .toggleClass("is-selected", $o.is(":selected")),
        );
      });
      $button
        .find("span")
        .text($native.find("option:selected").text() || "Выберите");
      $button.prop("disabled", $native.prop("disabled"));
      if ($root.hasClass("is-open")) positionSelectMenu($root);
    }
    rebuild();
    $button.on("click", function (e) {
      e.preventDefault();
      e.stopPropagation();
      const opening = !$root.hasClass("is-open");
      closeAllSelects($root[0]);
      $root.toggleClass("is-open", opening);
      $menu.prop("hidden", !opening);
      $button.attr("aria-expanded", String(opening));
      if (opening) requestAnimationFrame(() => positionSelectMenu($root));
    });
    $menu
      .on("mousedown click", (e) => e.stopPropagation())
      .on("click", ".custom-select__option", function (e) {
        e.preventDefault();
        if ($(this).prop("disabled")) return;
        $native.val(String($(this).data("value"))).trigger("change");
        rebuild();
        closeAllSelects();
      });
    $native.on("change bp:refresh", rebuild);
  }
  window.bpEnhanceSelect = function (selector) {
    $(selector).each(function () {
      enhanceSelect(this);
    });
  };

  function autosize(el) {
    const n = el instanceof HTMLElement ? el : $(el)[0];
    if (!n) return;
    n.style.height = "auto";
    n.style.height = Math.max(n.scrollHeight, 56) + "px";
  }
  window.bpAutosize = autosize;
  window.bpOpenModal = function (selector) {
    $(selector).prop("hidden", false);
    $("body").css("overflow", "hidden");
    window.bpEnhanceSelect($(selector).find("select[data-custom-select]"));
  };
  window.bpCloseModal = function (selector) {
    $(selector).prop("hidden", true);
    if (!$(".modal:not([hidden])").length) $("body").css("overflow", "");
  };

  $(function () {
    applyTheme(getTheme());
    if (location.pathname === "/login")
      $("[data-app-header]").each(function () {
        /* no protected header */
      });
    $(document).on("click", "[data-theme-toggle]", () =>
      applyTheme(
        document.documentElement.dataset.theme === "dark" ? "light" : "dark",
      ),
    );
    $(document).on("click", "[data-logout]", async function () {
      try {
        await bpApi("POST", "/api/auth/logout");
      } catch (_) {}
      location.href = "/login";
    });
    $(document).on("click", "[data-notifications-toggle]", function (e) {
      e.stopPropagation();
      const $p = $("[data-notification-popover]");
      const opening = $p.prop("hidden");
      $p.prop("hidden", !opening);
      $(this).toggleClass("is-active", opening);
    });
    $(document).on("click", "[data-notification-popover]", (e) =>
      e.stopPropagation(),
    );
    $(document).on("click", function (e) {
      $("[data-notification-popover]").prop("hidden", true);
      $("[data-notifications-toggle]").removeClass("is-active");
      if (!$(e.target).closest(".custom-select").length) closeAllSelects();
    });
    $(document).on("click", "[data-mark-all]", function () {
      $(".notification-item").removeClass("is-new");
      $(".notification-trigger").addClass("notifications-read");
    });
    window.bpEnhanceSelect("select[data-custom-select]");
    $(window).on("resize", positionOpenSelects);
    document.addEventListener("scroll", positionOpenSelects, true);
    $(document).on("click", "[data-password-toggle]", function () {
      const $i = $($(this).data("password-toggle"));
      const show = $i.attr("type") === "password";
      $i.attr("type", show ? "text" : "password");
      $(this).html(ICONS[show ? "eyeOff" : "eye"]);
    });
    $("[data-password-toggle]").each(function () {
      $(this).html(ICONS.eye);
    });
    $(document).on(
      "input",
      "textarea[data-autosize],textarea.textarea",
      function () {
        autosize(this);
      },
    );
    $("textarea[data-autosize],textarea.textarea").each(function () {
      autosize(this);
    });
    $(document).on("click", "[data-modal-close]", function () {
      bpCloseModal("#" + $(this).closest(".modal").attr("id"));
    });
    $(document).on("mousedown", ".modal", function (e) {
      if (e.target === this) bpCloseModal("#" + this.id);
    });
    $(document).on("keydown", function (e) {
      if (e.key !== "Escape") return;
      const $m = $(".modal:not([hidden])").last();
      if ($m.length) bpCloseModal("#" + $m.attr("id"));
      else {
        closeAllSelects();
        $("[data-notification-popover]").prop("hidden", true);
      }
    });
    $(window).on("scroll", () =>
      $("[data-back-to-top]").prop("hidden", scrollY < 520),
    );
    $(document).on("click", "[data-back-to-top]", () =>
      scrollTo({ top: 0, behavior: "smooth" }),
    );
  });
})(jQuery);
