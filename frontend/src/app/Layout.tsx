import { NavLink, Outlet } from 'react-router-dom';
import { ROUTES } from './routes';
import { StatusBar } from './StatusBar';

export function Layout() {
  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <aside className="border-b border-slate-200 bg-slate-900 text-slate-100 md:w-56 md:border-b-0 md:border-r">
        <div className="px-4 py-4 text-base font-semibold">Trading Bot</div>
        <nav aria-label="Main" className="flex gap-1 overflow-x-auto px-2 pb-3 md:flex-col md:pb-0">
          {ROUTES.map((route) => (
            <NavLink
              key={route.path}
              to={route.path}
              end={route.path === '/'}
              className={({ isActive }) =>
                `whitespace-nowrap rounded-md px-3 py-2 text-sm ${isActive ? 'bg-slate-700 text-white' : 'text-slate-300 hover:bg-slate-800'}`
              }
            >
              {route.label}
            </NavLink>
          ))}
        </nav>
        <p className="hidden px-4 py-6 text-xs text-slate-500 md:block">
          Paper trading only. No real money.
        </p>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <StatusBar />
        <main className="flex-1 p-4 md:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
