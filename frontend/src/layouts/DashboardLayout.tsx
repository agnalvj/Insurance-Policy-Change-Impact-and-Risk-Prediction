import {
  Activity,
  Car,
  ClipboardCheck,
  FilePlus2,
  FileText,
  History,
  LayoutDashboard,
  LogOut,
  Shield,
  Sliders,
} from 'lucide-react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import type { UserRole } from '../types/api';

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  roles: UserRole[];
}

const NAV_ITEMS: NavItem[] = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard, roles: ['POLICY_ADMIN', 'UNDERWRITER', 'AUDITOR_MANAGER'] },
  { to: '/policies', label: 'Policies', icon: Car, roles: ['POLICY_ADMIN', 'UNDERWRITER', 'AUDITOR_MANAGER'] },
  { to: '/amendments/new', label: 'New Amendment', icon: FilePlus2, roles: ['POLICY_ADMIN'] },
  { to: '/amendments', label: 'Amendments', icon: FileText, roles: ['POLICY_ADMIN', 'UNDERWRITER', 'AUDITOR_MANAGER'] },
  { to: '/underwriter/queue', label: 'Review Queue', icon: ClipboardCheck, roles: ['UNDERWRITER', 'AUDITOR_MANAGER'] },
  { to: '/governance/thresholds', label: 'Risk Thresholds', icon: Sliders, roles: ['AUDITOR_MANAGER'] },
  { to: '/governance/models', label: 'ML Model Governance', icon: Activity, roles: ['AUDITOR_MANAGER'] },
  { to: '/governance/audit-logs', label: 'Audit Logs', icon: History, roles: ['AUDITOR_MANAGER'] },
];

const ROLE_LABELS: Record<UserRole, string> = {
  POLICY_ADMIN: 'Policy Administrator',
  UNDERWRITER: 'Underwriter',
  AUDITOR_MANAGER: 'Auditor / Manager',
};

export function DashboardLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const visibleNav = NAV_ITEMS.filter((item) => user && item.roles.includes(user.role));

  return (
    <div className="flex min-h-screen bg-slate-50">
      {/* Sidebar */}
      <aside className="flex w-64 shrink-0 flex-col bg-brand-900 text-slate-100">
        <div className="flex items-center gap-2.5 border-b border-white/10 px-5 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-600">
            <Shield className="h-5 w-5 text-white" />
          </div>
          <div>
            <p className="text-sm font-bold tracking-wide text-white">Motor Amendment Risk</p>
          </div>
        </div>

        <nav className="flex-1 space-y-1 px-3 py-4">
          {visibleNav.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === '/amendments'}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
                    isActive
                      ? 'bg-brand-600 text-white shadow-sm'
                      : 'text-blue-100/85 hover:bg-white/10 hover:text-white'
                  }`
                }
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-white/10 p-4">
          {user && (
            <div className="mb-3">
              <p className="truncate text-xs font-semibold text-white">{user.full_name}</p>
              <p className="truncate text-[11px] text-blue-200">{ROLE_LABELS[user.role]}</p>
            </div>
          )}
          <button
            onClick={handleLogout}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-white/10 px-3 py-2 text-xs font-medium text-white transition hover:bg-white/20"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign Out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-3.5">
          <div>
            <p className="text-xs font-medium text-slate-500">
              India Motor Insurance (Private Cars &amp; Two-Wheelers)
            </p>
          </div>
          {user && (
            <div className="flex items-center gap-3 text-xs">
              <span className="rounded-full bg-brand-50 px-3 py-1 font-semibold text-brand-700 ring-1 ring-brand-100">
                {ROLE_LABELS[user.role]}
              </span>
              <span className="text-slate-500">{user.email}</span>
            </div>
          )}
        </header>

        <main className="flex-1 p-6">
          <div className="mx-auto max-w-7xl">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
