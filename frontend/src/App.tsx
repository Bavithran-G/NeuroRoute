import { useEffect } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import Layout from "./components/layout/Layout";
import { Toasts } from "./components/shared/ui";
import Analytics from "./pages/Analytics";
import ExecutionMonitor, { MonitorIndex } from "./pages/ExecutionMonitor";
import ExecutionResults from "./pages/ExecutionResults";
import History from "./pages/History";
import Landing from "./pages/Landing";
import NewRequest from "./pages/NewRequest";
import NotFound from "./pages/NotFound";
import Overview from "./pages/Overview";
import Registry from "./pages/Registry";
import Settings from "./pages/Settings";
import StrategyInspector from "./pages/StrategyInspector";
import StrategyWorkspace, { WorkspaceIndex } from "./pages/StrategyWorkspace";
import Understanding from "./pages/Understanding";
import { useUI } from "./stores/ui";

export function AppRoutes() {
  const user = useUI((s) => s.user);

  if (!user) {
    return (
      <>
        <Routes>
          <Route path="*" element={<Landing />} />
        </Routes>
        <Toasts />
      </>
    );
  }

  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Overview />} />
        <Route path="new" element={<NewRequest />} />
        <Route path="requests/:id" element={<Understanding />} />
        <Route path="requests/:id/strategies" element={<StrategyWorkspace />} />
        <Route path="workspace" element={<WorkspaceIndex />} />
        <Route path="strategies/:id" element={<StrategyInspector />} />
        <Route path="monitor" element={<MonitorIndex />} />
        <Route path="executions/:id" element={<ExecutionMonitor />} />
        <Route path="executions/:id/results" element={<ExecutionResults />} />
        <Route path="history" element={<History />} />
        <Route path="analytics" element={<Analytics />} />
        <Route path="registry" element={<Registry />} />
        <Route path="settings" element={<Settings />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  const hydrateSession = useUI((s) => s.hydrateSession);
  const clearSession = useUI((s) => s.clearSession);

  useEffect(() => {
    void hydrateSession();
    const onUnauth = () => clearSession();
    window.addEventListener("nr:unauthorized", onUnauth);
    return () => window.removeEventListener("nr:unauthorized", onUnauth);
  }, [hydrateSession, clearSession]);

  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  );
}
