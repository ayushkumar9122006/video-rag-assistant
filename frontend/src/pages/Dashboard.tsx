import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { describe } from "../components/Study";
import { SystemStatus } from "../components/SystemStatus";
import { Card, Empty, ErrorNote, Loading, PageHeader } from "../components/ui";
import { useVideos, VideoStatus } from "../components/videoStatus";
import { api } from "../services/api";
import { linkButton } from "./Library";

const PAGE = { summary: "/summaries", notes: "/notes", comparison: "/multi", quiz: "/quizzes" } as const;

export function Dashboard() {
  const videos = useVideos();
  const sessions = useQuery({ queryKey: ["sessions", "all"], queryFn: () => api.sessions() });
  const materials = useQuery({ queryKey: ["materials", "all"], queryFn: () => api.materials() });
  return (
    <>
      <PageHeader
        title="Dashboard"
        actions={
          <Link to="/add" className={linkButton}>
            Add video
          </Link>
        }
      />
      <div className="grid items-start gap-6 lg:grid-cols-[1fr_20rem]">
        <div className="min-w-0 space-y-6">
          <Card>
            <h2 className="mb-3">Recent videos</h2>
            {videos.isPending && <Loading />}
            <ErrorNote error={videos.error} onRetry={() => videos.refetch()} />
            {videos.data?.length === 0 && (
              <Empty title="Start with one lecture">Paste a link, or upload a video, audio file, or photo.</Empty>
            )}
            <List>
              {videos.data?.slice(0, 5).map((v) => (
                <Row key={v.id} to={`/videos/${v.id}`} text={v.title} end={<VideoStatus video={v} />} />
              ))}
            </List>
          </Card>
          <Card>
            <h2 className="mb-3">Recent conversations</h2>
            {sessions.isPending && <Loading />}
            <ErrorNote error={sessions.error} onRetry={() => sessions.refetch()} />
            {sessions.data?.length === 0 && <p className="text-sm text-muted">None yet.</p>}
            <List>
              {sessions.data?.slice(0, 5).map((s) => (
                <Row key={s.id} to={`/chat/${s.id}`} text={s.title} />
              ))}
            </List>
          </Card>
          <Card>
            <h2 className="mb-3">Recent study material</h2>
            {materials.isPending && <Loading />}
            <ErrorNote error={materials.error} onRetry={() => materials.refetch()} />
            {materials.data?.length === 0 && <p className="text-sm text-muted">None yet.</p>}
            <List>
              {materials.data?.slice(0, 5).map((m) => (
                <Row key={m.id} to={PAGE[m.kind]} text={m.title} end={<span className="text-muted">{describe(m)}</span>} />
              ))}
            </List>
          </Card>
        </div>
        <SystemStatus />
      </div>
    </>
  );
}

const List = ({ children }: { children: ReactNode }) => <ul className="divide-y divide-line text-sm">{children}</ul>;

const Row = ({ to, text, end }: { to: string; text: string; end?: ReactNode }) => (
  <li>
    <Link to={to} className="flex items-center justify-between gap-3 py-2.5 hover:underline">
      <span className="min-w-0 truncate">{text}</span>
      <span className="shrink-0">{end}</span>
    </Link>
  </li>
);
