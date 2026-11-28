// Sign-in page. Signed-in users are redirected by the server before this
// page loads; the backend decides the role and the destination.
(function () {
  var form = document.getElementById("loginForm");
  var error = document.getElementById("error");
  var apiBase = window.location.port === "5173" ? "http://localhost:8000" : window.location.origin;

  if (new URLSearchParams(window.location.search).get("expired")) {
    error.textContent = "Your session has ended. Please sign in again.";
  }

  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    var identity = document.getElementById("employeeId").value.trim();
    var password = document.getElementById("password").value;
    var button = form.querySelector("button");

    if (!identity || !password) {
      error.textContent = "Enter your employee ID or work email and password.";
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
          ? "Too many sign-in attempts. Please wait a few minutes and try again."
          : "We couldn't sign you in. Check your employee ID or email and password.";
        return;
      }
      var result = await response.json();
      window.location.assign(result.redirect_to);
    } catch (_) {
      error.textContent = "We couldn't reach the server. Check your connection and try again.";
    } finally {
      button.disabled = false;
    }
  });
})();
