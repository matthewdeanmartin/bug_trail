// Inline scripts are blocked by the Content-Security-Policy, so page behavior lives here.
(function () {
  "use strict";

  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    });
  });

  // Reload lists when the database changes. Not a page someone is reading, such as one log entry.
  if (document.body.hasAttribute("data-auto-refresh")) {
    let timer = null;
    const events = new EventSource("/events");
    events.onmessage = function (event) {
      if (event.data !== "refresh") return;
      clearTimeout(timer);
      timer = setTimeout(function () { window.location.reload(); }, 500);
    };
  }
})();
