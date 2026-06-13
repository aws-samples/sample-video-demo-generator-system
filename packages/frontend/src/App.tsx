import { Routes, Route, Navigate } from "react-router-dom";
import { useAuth } from "./hooks/useAuth";
import Layout from "./components/Layout";
import LoginPage from "./pages/Login/LoginPage";
import DashboardPage from "./pages/Dashboard/DashboardPage";
import NewDemoPage from "./pages/NewDemo/NewDemoPage";
import ScriptEditorPage from "./pages/ScriptEditor/ScriptEditorPage";
import DemoStatusPage from "./pages/DemoStatus/DemoStatusPage";
import VideoLibraryPage from "./pages/VideoLibrary/VideoLibraryPage";
import SettingsPage from "./pages/Settings/SettingsPage";

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated } = useAuth();
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/"
        element={
          <ProtectedRoute>
            <Layout />
          </ProtectedRoute>
        }
      >
        <Route index element={<DashboardPage />} />
        <Route path="new" element={<NewDemoPage />} />
        <Route path="demos/:requestId/script" element={<ScriptEditorPage />} />
        <Route path="demos/:requestId/status" element={<DemoStatusPage />} />
        <Route path="library" element={<VideoLibraryPage />} />
        <Route path="settings" element={<SettingsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
