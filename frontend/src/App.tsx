import { Link, Route, Routes } from "react-router";
import { Layout, type NavItem } from "./components/Layout";
import { Empty, PageHeader } from "./components/ui";
import { AddVideo } from "./pages/AddVideo";
import { Chat } from "./pages/Chat";
import { Dashboard } from "./pages/Dashboard";
import { Evaluation } from "./pages/Evaluation";
import { Library } from "./pages/Library";
import { NotesPage, Quizzes, Summaries } from "./pages/Materials";
import { MultiVideo } from "./pages/MultiVideo";
import { SettingsPage } from "./pages/Settings";
import { Workspace } from "./pages/Workspace";

const NAV: NavItem[] = [
  { to: "/", label: "Dashboard" },
  { to: "/videos", label: "Library" },
  { to: "/add", label: "Add video" },
  { to: "/chat", label: "AI chat" },
  { to: "/summaries", label: "Summaries" },
  { to: "/notes", label: "Notes" },
  { to: "/quizzes", label: "Quizzes" },
  { to: "/multi", label: "Multi-video" },
  { to: "/evaluation", label: "Evaluation" },
  { to: "/settings", label: "Settings" },
];

export function App() {
  return (
    <Routes>
      <Route element={<Layout items={NAV} />}>
        <Route index element={<Dashboard />} />
        <Route path="videos" element={<Library />} />
        <Route path="videos/:id" element={<Workspace />} />
        <Route path="add" element={<AddVideo />} />
        <Route path="chat/:id?" element={<Chat />} />
        <Route path="summaries" element={<Summaries />} />
        <Route path="notes" element={<NotesPage />} />
        <Route path="quizzes" element={<Quizzes />} />
        <Route path="multi" element={<MultiVideo />} />
        <Route path="evaluation" element={<Evaluation />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route
          path="*"
          element={
            <>
              <PageHeader title="Page not found" />
              <Empty title="There is nothing at this address">
                <Link to="/" className="underline">
                  Go to the dashboard
                </Link>
              </Empty>
            </>
          }
        />
      </Route>
    </Routes>
  );
}
