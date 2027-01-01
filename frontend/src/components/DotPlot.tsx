import { useState } from "react";
import type { Experiment } from "../services/api";
import { ScrollArea } from "./ui";

type Variant = Experiment["variants"][number];

const ROW = 40;
const LEFT = 190;
const WIDTH = 720;
const RIGHT = 64;

function ticks(max: number): number[] {
  const raw = max / 4;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((s) => s >= raw)!;
  return Array.from({ length: Math.floor(max / step + 1e-9) + 1 }, (_, i) => i * step);
}

/** One metric across variants: a dot for the mean and a line for its 95% interval. */
export function DotPlot({
  variants,
  metric,
  label,
  format,
}: {
  variants: Variant[];
  metric: string;
  label: string;
  format: (n: number) => string;
}) {
  const [active, setActive] = useState<number>();
  const rows = variants.flatMap(({ name, questions, metrics }) => {
    const e = metrics[metric];
    return e ? [{ name, questions, e }] : [];
  });
  const top = Math.max(...rows.map(({ e }) => e.high ?? e.mean));
  // Rates share one 0–1 axis, so that charts can be compared.
  const max = top <= 1 && !/latency|tokens|cost/.test(metric) ? 1 : top * 1.05 || 1;
  const x = (n: number) => LEFT + (n / max) * (WIDTH - LEFT - RIGHT);
  const height = rows.length * ROW + 34;
  const shown = active === undefined ? undefined : rows[active];
  return (
    <ScrollArea label={`Chart: ${label}`}>
      <svg
        viewBox={`0 0 ${WIDTH} ${height}`}
        className="w-full min-w-[34rem]"
        role="img"
        aria-label={`${label} by variant. The table below has the same values.`}
        onMouseLeave={() => setActive(undefined)}
      >
        {ticks(max).map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={4} y2={height - 26} stroke="var(--c-line)" />
            <text x={x(t)} y={height - 8} textAnchor="middle" fontSize={12} fill="var(--c-muted)">
              {format(t)}
            </text>
          </g>
        ))}
        {rows.map(({ name, e }, i) => {
          const y = i * ROW + ROW / 2 + 4;
          return (
            <g key={name} onMouseEnter={() => setActive(i)}>
              <rect x={0} y={y - ROW / 2} width={WIDTH} height={ROW} fill={active === i ? "var(--c-sunk)" : "transparent"} opacity={0.6} />
              <text x={LEFT - 14} y={y + 4} textAnchor="end" fontSize={13} fill="var(--c-ink)">
                {name}
              </text>
              {e.low != null && e.high != null && (
                <line x1={x(e.low)} x2={x(e.high)} y1={y} y2={y} stroke="var(--c-accent)" strokeWidth={2} strokeLinecap="round" opacity={0.8} />
              )}
              <circle cx={x(e.mean)} cy={y} r={6} fill="var(--c-accent)" stroke="var(--c-card)" strokeWidth={2} />
              <text x={x(e.high ?? e.mean) + 12} y={y + 4} fontSize={12} fill="var(--c-ink)">
                {format(e.mean)}
              </text>
            </g>
          );
        })}
      </svg>
      <p aria-hidden className="min-h-5 text-sm text-muted">
        {shown
          ? `${shown.name}: ${format(shown.e.mean)}` +
            (shown.e.low != null && shown.e.high != null
              ? ` (95% interval ${format(shown.e.low)} to ${format(shown.e.high)}), ${shown.questions} questions`
              : "")
          : "Dots are means. Lines are 95% intervals."}
      </p>
    </ScrollArea>
  );
}
