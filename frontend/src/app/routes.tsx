import type { ComponentType } from 'react';
import { NotificationsPage } from '@/pages/notifications/NotificationsPage';
import { OrdersPage } from '@/pages/orders/OrdersPage';
import { MarketPage } from '@/pages/market/MarketPage';
import { StrategyPage } from '@/pages/strategy/StrategyPage';
import { OverviewPage } from '@/pages/overview/OverviewPage';
import { PortfolioPage } from '@/pages/portfolio/PortfolioPage';

export interface AppRoute {
  path: string;
  label: string;
  element: ComponentType;
}

/**
 * One entry per page. To add a page, create src/pages/<page>/ and register its
 * component here (see frontend/README.md).
 */
export const ROUTES: AppRoute[] = [
  { path: '/', label: 'Overview', element: OverviewPage },
  { path: '/market', label: 'Market', element: MarketPage },
  { path: '/strategy', label: 'Strategy', element: StrategyPage },
  { path: '/orders', label: 'Orders & Risk', element: OrdersPage },
  { path: '/portfolio', label: 'Portfolio', element: PortfolioPage },
  { path: '/notifications', label: 'Notifications', element: NotificationsPage },
];
