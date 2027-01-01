import { useQuery } from "@tanstack/react-query";
import { useParams, useSearchParams } from "react-router";
import { VideoChat } from "../components/ChatPanel";
import { NotesPanel } from "../components/NotesPanel";
import { Player, PlayerProvider } from "../components/player";
import { StudyPanel } from "../components/Study";
import { Transcript } from "../components/Transcript";
import { Card, ErrorNote, Loading, PageHeader, Tabs } from "../components/ui";
import { isWorking, VideoSetup, VideoStatus } from "../components/videoStatus";
import { useAnnounceDone } from "../services/announce";
import { api } from "../services/api";

const SUGGESTIONS = ["What is this video about?", "What are the key ideas?", "Which examples does it use?"];

export function Workspace() {
  const id = Number(useParams().id);
  const [params] = useSearchParams();
  const startAt = Math.max(0, Number(params.get("t")) || 0);
  const query = useQuery({
    queryKey: ["video", id],
    queryFn: () => api.video(id),
    refetchInterval: (q) => (isWorking(q.state.data) ? 1500 : false),
  });
  useAnnounceDone(isWorking(query.data), query.data?.status === "ready" ? "The video is ready" : "Processing failed");
  if (query.isPending) return <Loading />;
  if (query.isError) {
    return (
      <>
        <PageHeader title="Video not available" />
        <ErrorNote error={query.error} onRetry={() => query.refetch()} />
      </>
    );
  }
  const video = query.data;
  return (
    <PlayerProvider key={`${video.youtube_id}-${startAt}`} youtubeId={video.youtube_id} startAt={startAt}>
      <PageHeader title={video.title} intro={video.channel} actions={<VideoStatus video={video} />} />
      {video.status === "ready" ? (
        <div className="grid items-start gap-6 lg:grid-cols-2">
          <div className="min-w-0 space-y-6 lg:sticky lg:top-6">
            <Player />
            <Card>
              <h2 className="mb-3">Transcript</h2>
              <Transcript video={video} />
            </Card>
          </div>
          <Card className="min-w-0">
            <Tabs
              label="Learning tools"
              tabs={[
                { id: "chat", title: "Ask", panel: <VideoChat videoId={id} suggestions={SUGGESTIONS} /> },
                { id: "summary", title: "Summary", panel: <StudyPanel kind="summary" videoId={id} /> },
                { id: "study", title: "Study notes", panel: <StudyPanel kind="notes" videoId={id} /> },
                { id: "quiz", title: "Quiz", panel: <StudyPanel kind="quiz" videoId={id} /> },
                { id: "notes", title: "My notes", panel: <NotesPanel video={video} /> },
              ]}
            />
          </Card>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          <Player />
          <Card>
            <VideoSetup video={video} />
          </Card>
        </div>
      )}
    </PlayerProvider>
  );
}
