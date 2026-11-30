import type { ComponentType } from 'react';
import { PlaceholderPage } from '@/components/PlaceholderPage';
import { OrdersPage } from '@/pages/orders/OrdersPage';

export interface AppRoute {
  path: string;
  label: string;
  element: ComponentType;
}

/** Shown until a page's owner adds their page and swaps it in below. */
const notBuilt = (title: string, owner: string): ComponentType =>
  function NotBuiltPage() {
    return <PlaceholderPage title={title} owner={owner} />;
  };

/**
 * One entry per page. To plug in your page, create src/pages/<page>/ and
 * replace `notBuilt(...)` with your component (see frontend/README.md).
 */
export const ROUTES: AppRoute[] = [
  { path: '/', label: 'Overview', element: notBuilt('Overview', 'Rayu') },
  { path: '/market', label: 'Market', element: notBuilt('Market', 'Inike') },
  { path: '/strategy', label: 'Strategy', element: notBuilt('Strategy', 'Somnang') },
  { path: '/orders', label: 'Orders & Risk', element: OrdersPage },
  { path: '/portfolio', label: 'Portfolio', element: notBuilt('Portfolio', 'Rayu') },
  {
    path: '/notifications',
    label: 'Notifications',
    element: notBuilt('Notifications', 'Somnang'),
  },
];
