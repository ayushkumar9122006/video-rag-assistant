import { Link, Route, Routes } from "react-router";
import { Layout, type NavItem } from "./components/Layout";
import { Empty } from "./components/ui";
import { AddVideo } from "./pages/AddVideo";
import { Dashboard } from "./pages/Dashboard";
import { Library } from "./pages/Library";
import { Workspace } from "./pages/Workspace";

const NAV: NavItem[] = [
  { to: "/", label: "Dashboard" },
  { to: "/videos", label: "Library" },
  { to: "/add", label: "Add video" },
];

export function App() {
  return (
    <Routes>
      <Route element={<Layout items={NAV} />}>
        <Route index element={<Dashboard />} />
        <Route path="videos" element={<Library />} />
        <Route path="videos/:id" element={<Workspace />} />
        <Route path="add" element={<AddVideo />} />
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
