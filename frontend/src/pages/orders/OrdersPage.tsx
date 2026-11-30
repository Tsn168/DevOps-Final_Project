// Owner: Taingchhay (README B3).
import { PageHeader } from '@/components';
import { OrderHistory } from './OrderHistory';
import { RiskRulesForm } from './RiskRulesForm';

export function OrdersPage() {
  return (
    <>
      <PageHeader
        title="Orders & Risk"
        description="Simulated orders placed by the Trading Service, and the risk limits it applies."
      />
      <div className="grid gap-6 xl:grid-cols-[1fr_20rem]">
        <OrderHistory />
        <RiskRulesForm />
      </div>
    </>
  );
}
