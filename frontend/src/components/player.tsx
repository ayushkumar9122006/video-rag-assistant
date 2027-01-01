import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { isImage, isUpload, mediaUrl } from "../services/media";
import { loadYouTube, type YTPlayer } from "../services/youtube";
import { ErrorNote } from "./ui";

/** Videos are identified by YouTube ID so a time can never be applied to the wrong one. */
export interface PlayerControls {
  youtubeId: string;
  seekTo(youtubeId: string, seconds: number): void;
  currentTime(): number | null;
}

interface PlayerState extends PlayerControls {
  attach(player: YTPlayer | null): void;
  startAt: number;
}

const Context = createContext<PlayerState | null>(null);

/** Null outside a workspace. Citations then link to one instead. */
export const usePlayer = (): PlayerControls | null => useContext(Context);

export function PlayerProvider({
  youtubeId,
  startAt = 0,
  children,
}: {
  youtubeId: string;
  startAt?: number;
  children: ReactNode;
}) {
  const player = useRef<YTPlayer | null>(null);
  const [current, setCurrent] = useState(youtubeId);
  const currentRef = useRef(youtubeId);
  // A request made before the player is ready.
  const pending = useRef<number | null>(null);

  const attach = useCallback((instance: YTPlayer | null) => {
    player.current = instance;
    if (instance && pending.current !== null) {
      instance.loadVideoById({ videoId: currentRef.current, startSeconds: pending.current });
      pending.current = null;
    }
  }, []);

  const seekTo = useCallback((id: string, seconds: number) => {
    const sameVideo = currentRef.current === id;
    // A file needs its own player element, so wait for the new one.
    if (!sameVideo && (isUpload(id) || isUpload(currentRef.current))) player.current = null;
    currentRef.current = id;
    setCurrent(id);
    if (!player.current) {
      pending.current = seconds;
    } else if (sameVideo) {
      player.current.seekTo(seconds, true);
      player.current.playVideo();
    } else {
      player.current.loadVideoById({ videoId: id, startSeconds: seconds });
    }
    document.getElementById("video-player")?.scrollIntoView?.({ block: "nearest", behavior: "smooth" });
  }, []);

  const currentTime = useCallback(() => player.current?.getCurrentTime() ?? null, []);

  const value = useMemo(
    () => ({ youtubeId: current, seekTo, currentTime, attach, startAt }),
    [current, seekTo, currentTime, attach, startAt],
  );
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function Player() {
  const state = useContext(Context);
  if (!state) throw new Error("Player must be inside PlayerProvider");
  const key = state.youtubeId;
  if (isImage(key)) {
    return (
      <div id="video-player">
        <img src={mediaUrl(key)} alt="The uploaded picture" className="w-full rounded-xl border border-line" />
      </div>
    );
  }
  return isUpload(key) ? <FilePlayer key={key} state={state} /> : <YouTubePlayer state={state} />;
}

/** Plays an uploaded file, behaving like the YouTube player. */
function FilePlayer({ state }: { state: PlayerState }) {
  const { attach, startAt, youtubeId } = state;
  const element = useRef<HTMLVideoElement>(null);
  const start = useRef(startAt);

  useEffect(() => {
    const media = element.current!;
    const play = () => void media.play()?.catch(() => undefined);
    const go = ({ startSeconds = 0 }) => {
      media.currentTime = startSeconds;
      play();
    };
    if (start.current) media.currentTime = start.current;
    attach({
      seekTo: (seconds) => void (media.currentTime = seconds),
      playVideo: play,
      cueVideoById: go,
      loadVideoById: go,
      getCurrentTime: () => media.currentTime,
      destroy: () => undefined,
    });
    return () => attach(null);
  }, [attach]);

  return (
    <div id="video-player">
      {/* The transcript beside the player serves as the captions. */}
      <video
        ref={element}
        src={mediaUrl(youtubeId)}
        controls
        preload="metadata"
        aria-label="Uploaded recording"
        className={`w-full rounded-xl bg-black ${youtubeId.startsWith("~a") ? "h-14" : "aspect-video"}`}
      />
    </div>
  );
}

function YouTubePlayer({ state }: { state: PlayerState }) {
  const { attach } = state;
  const holder = useRef<HTMLDivElement>(null);
  const [error, setError] = useState<string>();
  // Later changes go through the player instance, not a new one.
  const initial = useRef({ videoId: state.youtubeId, start: state.startAt });

  useEffect(() => {
    let cancelled = false;
    let instance: YTPlayer | undefined;
    // The API replaces its element, so give it one React does not manage.
    const target = document.createElement("div");
    holder.current?.append(target);
    loadYouTube()
      .then((YT) => {
        if (cancelled) return;
        const created = new YT.Player(target, {
          videoId: initial.current.videoId,
          width: "100%",
          height: "100%",
          playerVars: { start: Math.floor(initial.current.start), rel: 0, playsinline: 1 },
          events: {
            onReady: () => !cancelled && attach(created),
            onError: () => setError("YouTube cannot play this video here."),
          },
        });
        instance = created;
      })
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
      attach(null);
      instance?.destroy();
      target.remove();
    };
  }, [attach]);

  return (
    <div id="video-player">
      <div ref={holder} className="aspect-video overflow-hidden rounded-xl bg-black [&_iframe]:size-full" />
      {error && (
        <div className="mt-2">
          <ErrorNote error={`${error} The transcript and citations still work.`} />
        </div>
      )}
    </div>
  );
}
