import { Link, Route, Routes } from "react-router-dom";
import { AppLayout, RequireRole } from "./components/AppLayout";
import { buttonClass, EmptyState } from "./components/ui";
import { AdminUsersPage, AuditPage } from "./pages/AdminPages";
import { LoginPage, RegisterPage } from "./pages/AuthPages";
import { DaysPage } from "./pages/DaysPage";
import { LandingPage } from "./pages/LandingPage";
import { MeasurePage } from "./pages/MeasurePage";
import { ModelPage } from "./pages/ModelPage";
import { NotificationsPage } from "./pages/NotificationsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SharingPage } from "./pages/SharingPage";

export function App() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/app" element={<AppLayout />}>
        <Route index element={<DaysPage />} />
        <Route path="measure" element={<MeasurePage />} />
        <Route path="sharing" element={<SharingPage />} />
        <Route path="model" element={<ModelPage />} />
        <Route path="notifications" element={<NotificationsPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route element={<RequireRole roles={["admin"]} />}>
          <Route path="users" element={<AdminUsersPage />} />
          <Route path="audit" element={<AuditPage />} />
        </Route>
      </Route>
      <Route
        path="*"
        element={
          <EmptyState
            title="Page not found"
            action={
              <Link to="/" className={buttonClass()}>
                Go to the start page
              </Link>
            }
          >
            The address may be wrong or the page was moved.
          </EmptyState>
        }
      />
    </Routes>
  );
}
