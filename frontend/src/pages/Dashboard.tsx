import { SystemStatus } from "../components/SystemStatus";
import { PageHeader } from "../components/ui";

export function Dashboard() {
  return (
    <>
      <PageHeader title="Dashboard" />
      <SystemStatus />
    </>
  );
}
