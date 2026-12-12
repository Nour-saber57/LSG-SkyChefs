// Entry point: loads the signed-in account, draws the frame and renders the
// screen for the current address. The server already checked the role.

import { $, errorState, fill, get, loading, stagger } from "./core.js";
import { buildLayout } from "./layout.js";

const routes = {
  "/dashboard": () => import("./pages/employee-home.js"),
  "/hr-services": () => import("./pages/services.js"),
  "/hr-services/salary": () => import("./pages/services.js"),
  "/hr-services/hr-letter": () => import("./pages/services.js"),
  "/hr-services/holidays": () => import("./pages/services.js"),
  "/hr-services/insurance": () => import("./pages/services.js"),
  "/hr-services/salary-certificate": () => import("./pages/services.js"),
  "/hr-services/embassy-letter": () => import("./pages/services.js"),
  "/hr-services/medical-certificate": () => import("./pages/services.js"),
  "/requests": () => import("./pages/my-requests.js"),
  "/complaints": () => import("./pages/complaints.js"),
  "/notices": () => import("./pages/notices.js"),
  "/contracts": () => import("./pages/notices.js"),
  "/courses": () => import("./pages/courses.js"),
  "/activities": () => import("./pages/activities.js"),
  "/notifications": () => import("./pages/notifications.js"),
  "/profile": () => import("./pages/profile.js"),
  "/change-password": () => import("./pages/profile.js"),
  "/admin/dashboard": () => import("./pages/admin-home.js"),
  "/admin/requests": () => import("./pages/admin-requests.js"),
  "/admin/employees": () => import("./pages/admin-employees.js"),
  "/admin/departments": () => import("./pages/admin-departments.js"),
  "/admin/courses": () => import("./pages/admin-courses.js"),
  "/admin/activities": () => import("./pages/admin-activities.js"),
  "/admin/documents": () => import("./pages/admin-documents.js"),
  "/admin/notifications": () => import("./pages/notifications.js"),
  "/admin/automation": () => import("./pages/admin-automation.js"),
  "/admin/reports": () => import("./pages/admin-reports.js"),
  "/admin/audit-logs": () => import("./pages/admin-audit.js"),
  "/admin/settings": () => import("./pages/admin-settings.js"),
  "/admin/contracts": () => import("./pages/admin-contracts.js"),
  "/admin/disciplinary": () => import("./pages/admin-disciplinary.js"),
  "/admin/complaints": () => import("./pages/admin-complaints.js"),
  "/admin/evaluations": () => import("./pages/admin-evaluations.js"),
  "/admin/permissions": () => import("./pages/admin-permissions.js"),
};

async function start() {
  const main = $("#main");
  fill(main, loading());
  let me;
  try {
    me = await get("/api/v1/me");
  } catch (error) {
    fill(main, errorState(error, () => location.reload()));
    return;
  }
  if (me.must_change_password && location.pathname !== "/change-password") {
    location.replace("/change-password");
    return;
  }
  buildLayout(me);
  const loader = routes[location.pathname];
  try {
    const page = await loader();
    await page.render({ main, me });
    stagger(main);
  } catch (error) {
    console.error(error);
    fill(main, errorState(error, () => location.reload()));
  }
}

start();
