import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { Button, Empty, ErrorNote, inputClass, Loading, PageHeader } from "../components/ui";
import { useInvalidateVideos, useVideos, VideoStatus } from "../components/videoStatus";
import { api, type Video } from "../services/api";
import { announce, useAnnounceCount } from "../services/announce";
import { formatTime } from "../services/time";

export const linkButton =
  "inline-flex min-h-10 items-center rounded-lg bg-accent px-4 py-2 text-sm font-medium text-on-accent hover:opacity-90";

export function Library() {
  const videos = useVideos();
  const [filter, setFilter] = useState("");
  const needle = filter.trim().toLowerCase();
  const shown = videos.data?.filter((v) => `${v.title} ${v.channel ?? ""}`.toLowerCase().includes(needle)) ?? [];
  useAnnounceCount(filter, shown.length);
  return (
    <>
      <PageHeader title="Video library" actions={<Link to="/add" className={linkButton}>Add video</Link>} />
      {videos.isPending && <Loading />}
      {videos.isError && <ErrorNote error={videos.error} onRetry={() => videos.refetch()} />}
      {videos.data?.length === 0 && (
        <Empty title="No videos yet">
          <Link to="/add" className="underline">
            Add your first lecture
          </Link>
        </Empty>
      )}
      {!!videos.data?.length && (
        <>
          <input
            type="search"
            aria-label="Filter videos"
            placeholder="Filter by title or channel"
            className={`${inputClass} mb-5 max-w-sm`}
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          />
          <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {shown.map((v) => (
              <VideoCard key={v.id} video={v} />
            ))}
          </ul>
          {shown.length === 0 && <p className="text-muted">No videos match “{filter}”.</p>}
        </>
      )}
    </>
  );
}

function VideoCard({ video }: { video: Video }) {
  const refresh = useInvalidateVideos();
  const remove = useMutation({
    mutationFn: () => api.deleteVideo(video.id),
    onSuccess: () => {
      announce("Video removed");
      refresh();
    },
  });
  return (
    <li className="flex flex-col overflow-hidden rounded-xl border border-line bg-card">
      <Link to={`/videos/${video.id}`} className="group block">
        <div className="aspect-video bg-sunk">
          {video.thumbnail_url && (
            <img src={video.thumbnail_url} alt="" loading="lazy" className="size-full object-cover" />
          )}
        </div>
        <div className="px-4 pt-3">
          <p className="line-clamp-2 font-medium group-hover:underline">{video.title}</p>
          <p className="mt-1 text-sm text-muted">
            {[video.channel, video.duration_s && formatTime(video.duration_s)].filter(Boolean).join(" · ")}
          </p>
        </div>
      </Link>
      <div className="mt-auto flex items-center justify-between gap-2 px-4 py-3">
        <VideoStatus video={video} />
        <Button
          variant="danger"
          className="min-h-8 px-3 py-1"
          aria-label={`Remove ${video.title}`}
          busy={remove.isPending}
          onClick={() => {
            if (confirm(`Remove “${video.title}” and its transcript, chats, and index?`)) remove.mutate();
          }}
        >
          Remove
        </Button>
      </div>
      <ErrorNote error={remove.error} />
    </li>
  );
}
