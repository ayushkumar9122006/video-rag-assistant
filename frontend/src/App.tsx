import { Link, Route, Routes } from "react-router";
import { Layout, type NavItem } from "./components/Layout";
import { Empty } from "./components/ui";
import { Dashboard } from "./pages/Dashboard";

const NAV: NavItem[] = [{ to: "/", label: "Dashboard" }];

export function App() {
  return (
    <Routes>
      <Route element={<Layout items={NAV} />}>
        <Route index element={<Dashboard />} />
        <Route
          path="*"
          element={
            <Empty title="Page not found">
              <Link to="/" className="underline">
                Go to the dashboard
              </Link>
            </Empty>
          }
        />
      </Route>
    </Routes>
  );
}
