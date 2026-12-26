import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useParams } from "react-router";
import { ChatPanel } from "../components/ChatPanel";
import { Button, Card, Empty, ErrorNote, Loading, PageHeader } from "../components/ui";
import { VideoPicker } from "../components/VideoPicker";
import { useVideos } from "../components/videoStatus";
import { api } from "../services/api";

export function Chat() {
  const navigate = useNavigate();
  const client = useQueryClient();
  const param = useParams().id;
  const id = param ? Number(param) : undefined;
  const sessions = useQuery({ queryKey: ["sessions", "all"], queryFn: () => api.sessions() });
  const videos = useVideos();
  const [picked, setPicked] = useState<number[]>([]);
  const remove = useMutation({
    mutationFn: api.deleteSession,
    onSuccess: () => {
      navigate("/chat");
      client.invalidateQueries({ queryKey: ["sessions"] });
    },
  });
  const current = sessions.data?.find((s) => s.id === id);
  const videoIds = current?.video_ids ?? picked;
  return (
    <>
      <PageHeader
        title="AI chat"
        intro="Ask one video or several at once."
        actions={id !== undefined && <Button onClick={() => navigate("/chat")}>New conversation</Button>}
      />
      <div className="grid items-start gap-6 lg:grid-cols-[18rem_1fr]">
        <aside className="space-y-3">
          <h2>Conversations</h2>
          {sessions.isPending && <Loading />}
          <ErrorNote error={sessions.error} onRetry={() => sessions.refetch()} />
          {sessions.data?.length === 0 && <p className="text-sm text-muted">None yet.</p>}
          <ul className="max-h-[60vh] space-y-1 overflow-y-auto">
            {sessions.data?.map((s) => (
              <li key={s.id}>
                <button
                  type="button"
                  aria-current={s.id === id || undefined}
                  onClick={() => navigate(`/chat/${s.id}`)}
                  className={`w-full rounded-lg px-3 py-2 text-left text-sm hover:bg-sunk ${s.id === id ? "bg-sunk font-medium" : ""}`}
                >
                  <span className="line-clamp-2">{s.title}</span>
                </button>
              </li>
            ))}
          </ul>
        </aside>
        <Card className="min-w-0 space-y-5">
          {id === undefined ? (
            <VideoPicker value={picked} onChange={setPicked} />
          ) : (
            current && (
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-3 text-sm text-muted">
                <p className="min-w-0 flex-1">
                  Using {current.video_ids.map((v) => videos.data?.find((x) => x.id === v)?.title ?? "…").join("; ")}
                </p>
                <Button
                  variant="danger"
                  className="min-h-8 px-3 py-1"
                  busy={remove.isPending}
                  onClick={() => {
                    if (confirm("Delete this conversation?")) remove.mutate(current.id);
                  }}
                >
                  Delete
                </Button>
              </div>
            )
          )}
          <ErrorNote error={remove.error} />
          {id !== undefined && sessions.data && !current ? (
            <Empty title="This conversation no longer exists" />
          ) : (
            videoIds.length > 0 && (
              <ChatPanel
                key={id ?? "new"}
                videoIds={videoIds}
                sessionId={id}
                onSession={(created) => navigate(`/chat/${created}`)}
              />
            )
          )}
        </Card>
      </div>
    </>
  );
}
