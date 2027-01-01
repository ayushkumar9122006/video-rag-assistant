import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { api } from "../services/api";
import { Button, Empty, ErrorNote, Loading } from "./ui";
import { useVideos } from "./videoStatus";

/** Choose which videos a chat or study material may use. */
export function VideoPicker({ value, onChange }: { value: number[]; onChange: (ids: number[]) => void }) {
  const videos = useVideos();
  const collections = useQuery({ queryKey: ["collections"], queryFn: api.collections });
  if (videos.isPending) return <Loading />;
  if (videos.isError) return <ErrorNote error={videos.error} onRetry={() => videos.refetch()} />;
  const ready = videos.data.filter((v) => v.status === "ready");
  const readyIds = new Set(ready.map((v) => v.id));
  if (!ready.length) {
    return (
      <Empty title="No videos are ready">
        <Link to="/add" className="underline">
          Add a video with its transcript
        </Link>
      </Empty>
    );
  }
  return (
    <div className="space-y-3">
      {!!collections.data?.length && (
        <div className="flex flex-wrap gap-2">
          {collections.data.map((c) => (
            <Button
              key={c.id}
              variant="secondary"
              className="min-h-8 px-3 py-1"
              onClick={() => onChange(c.video_ids.filter((id) => readyIds.has(id)))}
            >
              {c.name}
            </Button>
          ))}
        </div>
      )}
      <fieldset>
        <legend className="mb-2 text-sm font-medium">
          Videos <span className="font-normal text-muted">({value.length} selected)</span>
        </legend>
        <ul className="max-h-72 space-y-0.5 overflow-y-auto rounded-lg border border-line p-1.5">
          {ready.map((v) => (
            <li key={v.id}>
              <label className="flex cursor-pointer items-start gap-3 rounded px-2 py-1.5 text-sm hover:bg-sunk">
                <input
                  type="checkbox"
                  className="mt-1"
                  checked={value.includes(v.id)}
                  onChange={(e) => onChange(e.target.checked ? [...value, v.id] : value.filter((id) => id !== v.id))}
                />
                {v.title}
              </label>
            </li>
          ))}
        </ul>
      </fieldset>
    </div>
  );
}
