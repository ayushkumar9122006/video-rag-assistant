import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { NotesPanel } from "../components/NotesPanel";
import { Generator, MaterialList, MaterialView } from "../components/Study";
import { Card, ErrorNote, Loading, PageHeader, Tabs } from "../components/ui";
import { VideoPicker } from "../components/VideoPicker";
import { api, type MaterialKind } from "../services/api";

export const useMaterials = (kind: MaterialKind) =>
  useQuery({
    queryKey: ["materials", kind],
    queryFn: () => api.materials({ kind }),
    refetchInterval: (q) => (q.state.data?.some((m) => m.status === "pending") ? 1500 : false),
  });

function MaterialBrowser({ kind, empty }: { kind: MaterialKind; empty: string }) {
  const [videos, setVideos] = useState<number[]>([]);
  const [selected, setSelected] = useState<number>();
  const list = useMaterials(kind);
  return (
    <div className="grid items-start gap-6 lg:grid-cols-[22rem_1fr]">
      <div className="min-w-0 space-y-6">
        <Card className="space-y-4">
          <VideoPicker value={videos} onChange={setVideos} />
          <Generator kind={kind} videoIds={videos} onCreated={setSelected} />
        </Card>
        {list.isPending && <Loading />}
        <ErrorNote error={list.error} onRetry={() => list.refetch()} />
        {list.data && <MaterialList items={list.data} selected={selected} onSelect={setSelected} empty={empty} />}
      </div>
      {selected !== undefined && (
        <Card className="min-w-0">
          <MaterialView key={selected} id={selected} onDeleted={() => setSelected(undefined)} />
        </Card>
      )}
    </div>
  );
}

export const Summaries = () => (
  <>
    <PageHeader title="Summaries" intro="Every point links to the moment it came from." />
    <MaterialBrowser kind="summary" empty="No summaries yet" />
  </>
);

export const Quizzes = () => (
  <>
    <PageHeader title="Quizzes" intro="Answers and explanations appear after you check your answers." />
    <MaterialBrowser kind="quiz" empty="No quizzes yet" />
  </>
);

export const NotesPage = () => (
  <>
    <PageHeader title="Notes" />
    <Tabs
      label="Notes"
      tabs={[
        { id: "mine", title: "My notes", panel: <NotesPanel /> },
        { id: "study", title: "Study notes", panel: <MaterialBrowser kind="notes" empty="No study notes yet" /> },
      ]}
    />
  </>
);
