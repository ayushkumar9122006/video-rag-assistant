import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { ChatPanel } from "../components/ChatPanel";
import { Player, PlayerProvider } from "../components/player";
import { Generator, MaterialList, MaterialView } from "../components/Study";
import { Button, Card, Empty, ErrorNote, inputClass, PageHeader, Tabs } from "../components/ui";
import { VideoPicker } from "../components/VideoPicker";
import { useVideos } from "../components/videoStatus";
import { api, type MaterialKind } from "../services/api";
import { useMaterials } from "./Materials";

export function MultiVideo() {
  const [picked, setPicked] = useState<number[]>([]);
  const videos = useVideos();
  const first = videos.data?.find((v) => v.id === picked[0]);
  const scope = [...picked].sort((a, b) => a - b).join("-");
  return (
    <>
      <PageHeader title="Multi-video workspace" intro="Compare lectures and ask questions across them." />
      <div className="grid items-start gap-6 lg:grid-cols-[20rem_1fr]">
        <Card className="min-w-0 space-y-5">
          <VideoPicker value={picked} onChange={setPicked} />
          <Collections picked={picked} onPick={setPicked} />
        </Card>
        {picked.length < 2 || !first ? (
          <Empty title="Choose at least two videos" />
        ) : (
          <PlayerProvider key={scope} youtubeId={first.youtube_id}>
            <div className="min-w-0 space-y-6">
              <div className="max-w-xl">
                <Player />
              </div>
              <Card>
                <Tabs
                  label="Tools for several videos"
                  tabs={[
                    { id: "chat", title: "Ask", panel: <ScopedChat videoIds={picked} /> },
                    { id: "compare", title: "Compare", panel: <Combined kind="comparison" videoIds={picked} /> },
                    { id: "summary", title: "Combined summary", panel: <Combined kind="summary" videoIds={picked} /> },
                  ]}
                />
              </Card>
            </div>
          </PlayerProvider>
        )}
      </div>
    </>
  );
}

function ScopedChat({ videoIds }: { videoIds: number[] }) {
  const [session, setSession] = useState<number>();
  return (
    <ChatPanel
      videoIds={videoIds}
      sessionId={session}
      onSession={setSession}
      suggestions={["What do these videos have in common?", "How do they differ?"]}
    />
  );
}

function Combined({ kind, videoIds }: { kind: MaterialKind; videoIds: number[] }) {
  const [chosen, setChosen] = useState<number>();
  const list = useMaterials(kind);
  const wanted = [...videoIds].sort().join();
  const items = (list.data ?? []).filter((m) => m.videos.map((v) => v.id).sort().join() === wanted);
  return (
    <div className="space-y-5">
      <Generator kind={kind} videoIds={videoIds} onCreated={setChosen} />
      <ErrorNote error={list.error} onRetry={() => list.refetch()} />
      {items.length > 0 && <MaterialList items={items} selected={chosen} onSelect={setChosen} empty="" />}
      {chosen !== undefined && <MaterialView key={chosen} id={chosen} onDeleted={() => setChosen(undefined)} />}
    </div>
  );
}

function Collections({ picked, onPick }: { picked: number[]; onPick: (ids: number[]) => void }) {
  const client = useQueryClient();
  const [name, setName] = useState("");
  const refresh = () => client.invalidateQueries({ queryKey: ["collections"] });
  const collections = useQuery({ queryKey: ["collections"], queryFn: api.collections });
  const create = useMutation({
    mutationFn: () => api.createCollection({ name, description: "", video_ids: picked }),
    onSuccess: () => {
      setName("");
      refresh();
    },
  });
  const change = useMutation({
    mutationFn: (action: () => Promise<unknown>) => action(),
    onSuccess: refresh,
  });
  return (
    <section className="space-y-3 border-t border-line pt-4">
      <h2 className="text-base">Collections</h2>
      <ErrorNote error={collections.error ?? create.error ?? change.error} />
      <ul className="space-y-2 text-sm">
        {collections.data?.map((c) => (
          <li key={c.id}>
            <button type="button" className="text-left font-medium hover:underline" onClick={() => onPick(c.video_ids)}>
              {c.name}
            </button>{" "}
            <span className="text-muted">
              {c.video_ids.length} {c.video_ids.length === 1 ? "video" : "videos"}
            </span>
            <div className="flex gap-3 text-muted">
              <button
                type="button"
                className="underline disabled:opacity-50"
                disabled={!picked.length}
                aria-label={`Replace the videos in ${c.name} with the selection`}
                onClick={() =>
                  change.mutate(() =>
                    api.updateCollection(c.id, { name: c.name, description: c.description, video_ids: picked }),
                  )
                }
              >
                Update
              </button>
              <button
                type="button"
                className="underline"
                aria-label={`Delete collection ${c.name}`}
                onClick={() => {
                  if (confirm(`Delete the collection “${c.name}”? Its videos stay in your library.`)) {
                    change.mutate(() => api.deleteCollection(c.id));
                  }
                }}
              >
                Delete
              </button>
            </div>
          </li>
        ))}
      </ul>
      <form
        className="flex gap-2"
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          create.mutate();
        }}
      >
        <input
          aria-label="Collection name"
          placeholder="Save selection as…"
          maxLength={200}
          className={inputClass}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <Button type="submit" variant="secondary" busy={create.isPending} disabled={!name.trim() || !picked.length}>
          Save
        </Button>
      </form>
    </section>
  );
}
