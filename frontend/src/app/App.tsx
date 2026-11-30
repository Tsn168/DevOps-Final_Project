import { Route, Routes } from 'react-router-dom';
import { Layout } from './Layout';
import { ROUTES } from './routes';
import { EmptyState } from '@/components';

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        {ROUTES.map(({ path, element: Page }) => (
          <Route key={path} path={path} element={<Page />} />
        ))}
        <Route path="*" element={<EmptyState message="Page not found." />} />
      </Route>
    </Routes>
  );
}
