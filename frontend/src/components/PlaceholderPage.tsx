import { PageHeader } from './PageHeader';

/** Temporary page body until the owner builds the real page. */
export function PlaceholderPage({ title, owner }: { title: string; owner: string }) {
  return <PageHeader title={title} description={`Owner: ${owner}. This page is not built yet.`} />;
}
