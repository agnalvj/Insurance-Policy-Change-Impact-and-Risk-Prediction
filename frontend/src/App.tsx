import { Navigate, Route, Routes } from 'react-router-dom';
import { ProtectedRoute } from './components/ProtectedRoute';
import { DashboardLayout } from './layouts/DashboardLayout';
import { AmendmentDetailPage } from './pages/AmendmentDetailPage';
import { AmendmentsListPage } from './pages/AmendmentsListPage';
import { AmendmentSubmitPage } from './pages/AmendmentSubmitPage';
import { AuditLogsPage } from './pages/AuditLogsPage';
import { DashboardPage } from './pages/DashboardPage';
import { LoginPage } from './pages/LoginPage';
import { ModelGovernancePage } from './pages/ModelGovernancePage';
import { PasswordResetPage } from './pages/PasswordResetPage';
import { PoliciesPage } from './pages/PoliciesPage';
import { PolicyDetailPage } from './pages/PolicyDetailPage';
import { ThresholdsGovernancePage } from './pages/ThresholdsGovernancePage';
import { UnderwriterQueuePage } from './pages/UnderwriterQueuePage';

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/reset-password" element={<PasswordResetPage />} />

      <Route
        path="/"
        element={
          <ProtectedRoute>
            <DashboardLayout />
          </ProtectedRoute>
        }
      >
        <Route index element={<Navigate to="/dashboard" replace />} />
        <Route path="dashboard" element={<DashboardPage />} />
        <Route path="policies" element={<PoliciesPage />} />
        <Route path="policies/:id" element={<PolicyDetailPage />} />
        <Route
          path="amendments/new"
          element={
            <ProtectedRoute allowedRoles={['POLICY_ADMIN']}>
              <AmendmentSubmitPage />
            </ProtectedRoute>
          }
        />
        <Route path="amendments" element={<AmendmentsListPage />} />
        <Route path="amendments/:id" element={<AmendmentDetailPage />} />
        <Route
          path="underwriter/queue"
          element={
            <ProtectedRoute allowedRoles={['UNDERWRITER', 'AUDITOR_MANAGER']}>
              <UnderwriterQueuePage />
            </ProtectedRoute>
          }
        />
        <Route
          path="governance/thresholds"
          element={
            <ProtectedRoute allowedRoles={['AUDITOR_MANAGER']}>
              <ThresholdsGovernancePage />
            </ProtectedRoute>
          }
        />
        <Route
          path="governance/models"
          element={
            <ProtectedRoute allowedRoles={['AUDITOR_MANAGER']}>
              <ModelGovernancePage />
            </ProtectedRoute>
          }
        />
        <Route
          path="governance/audit-logs"
          element={
            <ProtectedRoute allowedRoles={['AUDITOR_MANAGER']}>
              <AuditLogsPage />
            </ProtectedRoute>
          }
        />
      </Route>

      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}
export default App;
