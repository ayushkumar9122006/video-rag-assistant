import { type ButtonHTMLAttributes, type KeyboardEvent, type ReactNode, useEffect, useId, useState } from "react";
import { announce } from "../services/announce";

type Tone = "neutral" | "good" | "bad" | "busy";

const TONES: Record<Tone, string> = {
  neutral: "bg-sunk text-muted",
  good: "bg-good/15 text-good",
  bad: "bg-bad/15 text-bad",
  busy: "bg-mark text-ink",
};

export function Badge({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={`inline-block whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${TONES[tone]}`}>
      {children}
    </span>
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <section className={`rounded-xl border border-line bg-card p-5 ${className}`}>{children}</section>;
}

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "danger";
  busy?: boolean;
}

export function Button({ variant = "primary", busy, disabled, children, className = "", ...rest }: ButtonProps) {
  const styles = {
    primary: "bg-accent text-on-accent hover:opacity-90",
    secondary: "border border-line bg-card hover:bg-sunk",
    danger: "border border-bad/40 text-bad hover:bg-bad/10",
  }[variant];
  return (
    <button
      type="button"
      disabled={disabled || busy}
      aria-busy={busy}
      className={`inline-flex min-h-10 items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-50 ${styles} ${className}`}
      {...rest}
    >
      {busy && <Spinner />}
      {children}
    </button>
  );
}

export function Spinner() {
  return (
    <span
      aria-hidden
      className="inline-block size-4 animate-spin rounded-full border-2 border-current border-t-transparent"
    />
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <p role="status" className="flex items-center gap-2 py-6 text-muted">
      <Spinner /> {label}
    </p>
  );
}

export function ErrorNote({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  if (!error) return null;
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 rounded-lg bg-bad/10 px-4 py-3 text-sm text-bad">
      <span className="min-w-0 break-words">{error instanceof Error ? error.message : String(error)}</span>
      {onRetry && (
        <button type="button" onClick={onRetry} className="font-medium underline">
          Try again
        </button>
      )}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed border-line px-6 py-10 text-center">
      <p className="font-medium">{title}</p>
      {children && <div className="mt-2 text-sm text-muted">{children}</div>}
    </div>
  );
}

export function PageHeader({ title, intro, actions }: { title: string; intro?: ReactNode; actions?: ReactNode }) {
  useEffect(() => {
    document.title = `${title} · YouTube Intelligence`;
    announce(title);
  }, [title]);
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <h1>{title}</h1>
        {intro && <p className="mt-1 max-w-prose text-muted">{intro}</p>}
      </div>
      {actions}
    </header>
  );
}

export const inputClass =
  "w-full min-h-10 rounded-lg border border-edge bg-card px-3 py-2 text-sm placeholder:text-muted disabled:opacity-60";

export function Field({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block font-medium">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-muted">{hint}</span>}
    </label>
  );
}

export function Select<T extends string>({
  label,
  value,
  onChange,
  options,
  className = "",
}: {
  label: string;
  value: T;
  onChange: (value: T) => void;
  options: readonly (readonly [T, string])[];
  className?: string;
}) {
  return (
    <label className={`inline-flex items-center gap-2 text-sm ${className}`}>
      <span className="whitespace-nowrap text-muted">{label}</span>
      <select className={`${inputClass} w-auto`} value={value} onChange={(e) => onChange(e.target.value as T)}>
        {options.map(([key, text]) => (
          <option key={key} value={key}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}

/** Content that may scroll sideways. Keyboard users can focus it and use the arrow keys. */
export function ScrollArea({ label, children, className = "" }: { label: string; children: ReactNode; className?: string }) {
  return (
    <div role="group" aria-label={label} tabIndex={0} className={`overflow-x-auto ${className}`}>
      {children}
    </div>
  );
}

interface Tab {
  id: string;
  title: string;
  panel: ReactNode;
}

/** Tabs with arrow-key movement. Panels stay mounted so their state survives switching. */
export function Tabs({ label, tabs }: { label: string; tabs: [Tab, ...Tab[]] }) {
  const [active, setActive] = useState(tabs[0].id);
  const [opened, setOpened] = useState(new Set([tabs[0].id]));
  const prefix = useId();
  const open = (id: string) => {
    setActive(id);
    setOpened((before) => new Set(before).add(id));
  };
  function onKeyDown(event: KeyboardEvent) {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    const next = tabs.at((tabs.findIndex((t) => t.id === active) + step) % tabs.length)?.id ?? active;
    open(next);
    document.getElementById(`${prefix}-tab-${next}`)?.focus();
  }
  return (
    <div>
      <div role="tablist" aria-label={label} onKeyDown={onKeyDown} className="mb-4 flex gap-1 overflow-x-auto border-b border-line">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            id={`${prefix}-tab-${t.id}`}
            aria-selected={t.id === active}
            aria-controls={`${prefix}-panel-${t.id}`}
            tabIndex={t.id === active ? 0 : -1}
            onClick={() => open(t.id)}
            className={`min-h-10 whitespace-nowrap border-b-2 px-3 text-sm ${
              t.id === active ? "border-accent font-medium" : "border-transparent text-muted hover:text-ink"
            }`}
          >
            {t.title}
          </button>
        ))}
      </div>
      {tabs.map((t) => (
        <div
          key={t.id}
          role="tabpanel"
          id={`${prefix}-panel-${t.id}`}
          aria-labelledby={`${prefix}-tab-${t.id}`}
          hidden={t.id !== active}
        >
          {opened.has(t.id) && t.panel}
        </div>
      ))}
    </div>
  );
}
