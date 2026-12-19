import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useMe } from "./lib/app";
import { Layout } from "./components/Layout";
import { PageSkeleton } from "./components/ui";
import Login from "./pages/Login";
import Welcome from "./pages/Welcome";
import MyTeams from "./pages/MyTeams";
import Overview from "./pages/Overview";
import Pulse from "./pages/Pulse";
import Queries from "./pages/Queries";
import { SignalList, SignalDetail } from "./pages/Signals";
import { IssueList, IssueDetail } from "./pages/Issues";
import Conversations from "./pages/Conversations";
import { DepartmentList, DepartmentDetail } from "./pages/Departments";
import { SecurityList, SecurityDetail } from "./pages/Security";
import AssistantPage from "./pages/Assistant";
import Reports from "./pages/Reports";
import Notifications from "./pages/Notifications";
import SettingsPage from "./pages/Settings";
import Admin from "./pages/Admin";
import { ApiError } from "./lib/api";

export default function App() {
  const { data: me, isLoading, error } = useMe();
  const loc = useLocation();
  if (loc.pathname === "/login") return <Login />;
  if (loc.pathname === "/welcome") return <Welcome />;
  if (isLoading) return <div className="p-10"><PageSkeleton /></div>;
  if (error instanceof ApiError && error.status === 401) return <Navigate to="/login" replace />;
  if (!me) return <Navigate to="/login" replace />;
  if (me.onboarding?.needs_onboarding) return <Navigate to="/welcome" replace />;
  const allowed = new Set(me.nav.map((n) => n.path));
  const guard = (path: string, el: JSX.Element) => (allowed.has(path) ? el : <NotPermitted />);
  return (
    <Layout>
      <Routes>
        <Route path="/" element={me.experience === "unverified" ? <Overview /> : guard("/", <Overview />)} />
        <Route path="/pulse" element={guard("/pulse", <Pulse />)} />
        <Route path="/queries" element={guard("/queries", <Queries />)} />
        <Route path="/signals" element={guard("/signals", <SignalList />)} />
        <Route path="/signals/:id" element={guard("/signals", <SignalDetail />)} />
        <Route path="/issues" element={guard("/issues", <IssueList />)} />
        <Route path="/issues/:id" element={guard("/issues", <IssueDetail />)} />
        <Route path="/conversations" element={guard("/conversations", <Conversations />)} />
        <Route path="/conversations/:id" element={guard("/conversations", <Conversations />)} />
        <Route path="/departments" element={guard("/departments", <DepartmentList />)} />
        <Route path="/departments/:code" element={<DepartmentDetail />} />
        <Route path="/security" element={guard("/security", <SecurityList />)} />
        <Route path="/security/:id" element={guard("/security", <SecurityDetail />)} />
        <Route path="/assistant" element={guard("/assistant", <AssistantPage />)} />
        <Route path="/reports" element={guard("/reports", <Reports />)} />
        <Route path="/my-teams" element={<MyTeams />} />
        <Route path="/notifications" element={<Notifications />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/admin/*" element={guard("/admin", <Admin />)} />
        <Route path="*" element={<NotPermitted />} />
      </Routes>
    </Layout>
  );
}

function NotPermitted() {
  return (
    <div className="panel p-10 text-center max-w-lg mx-auto mt-10">
      <h2 className="text-lg font-semibold">Not available for your role</h2>
      <p className="mt-2 text-sm text-muted">This area isn't part of your institutional responsibilities, or the page doesn't exist.
        Access is determined by your verified role, department assignments and Microsoft permissions.</p>
    </div>
  );
}
