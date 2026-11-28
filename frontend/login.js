// Sign-in page. Signed-in users are redirected by the server before this
// page loads; the backend decides the role and the destination.
(function () {
  var form = document.getElementById("loginForm");
  var error = document.getElementById("error");
  var apiBase = window.location.port === "5173" ? "http://localhost:8000" : window.location.origin;

  if (new URLSearchParams(window.location.search).get("expired")) {
    error.textContent = "انتهت الجلسة. يرجى تسجيل الدخول مرة أخرى.";
  }

  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    var identity = document.getElementById("employeeId").value.trim();
    var password = document.getElementById("password").value;
    var button = form.querySelector("button");

    if (!identity || !password) {
      error.textContent = "يرجى إدخال رقم الموظف أو البريد الإلكتروني وكلمة المرور.";
      return;
    }
    error.textContent = "";
    button.disabled = true;

    try {
      var response = await fetch(apiBase + "/api/v1/auth/login", {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ identity: identity, password: password }),
      });
      if (!response.ok) {
        error.textContent = response.status === 429
          ? "محاولات تسجيل دخول كثيرة. يرجى الانتظار بضع دقائق ثم المحاولة مرة أخرى."
          : "تعذر تسجيل الدخول. تحقق من رقم الموظف أو البريد الإلكتروني وكلمة المرور.";
        return;
      }
      var result = await response.json();
      window.location.assign(result.redirect_to);
    } catch (_) {
      error.textContent = "تعذر الاتصال بالخادم. تحقق من الاتصال وحاول مرة أخرى.";
    } finally {
      button.disabled = false;
    }
  });
})();
