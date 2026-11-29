"use client";

import React from "react";
import type { SkillVector } from "@/types/api";

interface SkillRadarChartProps {
  vector: Pick<
    SkillVector,
    "listening" | "speaking" | "writing" | "grammar" | "lexical_range"
  >;
  size?: number;
}

const AXES: ReadonlyArray<{
  key: keyof SkillRadarChartProps["vector"];
  label: string;
}> = [
  { key: "speaking", label: "Speaking" },
  { key: "writing", label: "Writing" },
  { key: "lexical_range", label: "Léxico" },
  { key: "grammar", label: "Gramática" },
  { key: "listening", label: "Listening" },
];

export default function SkillRadarChart({
  vector,
  size = 240,
}: SkillRadarChartProps) {
  const center = size / 2;
  const maxRadius = size * 0.36;

  const pointFor = (idx: number, normalized0to1: number): [number, number] => {
    const angle = -Math.PI / 2 + (idx * 2 * Math.PI) / AXES.length;
    const r = maxRadius * Math.max(0.08, Math.min(1, normalized0to1));
    return [center + r * Math.cos(angle), center + r * Math.sin(angle)];
  };

  const rings = [0.25, 0.5, 0.75, 1.0];
  const polygonPoints = AXES.map((axis, idx) => {
    const val = vector[axis.key] ?? 0;
    const [x, y] = pointFor(idx, val / 1000);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(" ");

  return (
    <svg
      width={size}
      height={size}
      viewBox={`0 0 ${size} ${size}`}
      className="mx-auto select-none"
      role="img"
      aria-label="Radar de 5 vectores de habilidad CEFR"
    >
      {rings.map((ring) => {
        const ringPoly = AXES.map((_, idx) => {
          const [x, y] = pointFor(idx, ring);
          return `${x.toFixed(1)},${y.toFixed(1)}`;
        }).join(" ");
        return (
          <polygon
            key={ring}
            points={ringPoly}
            fill="none"
            stroke="#1E2942"
            strokeWidth={1}
          />
        );
      })}

      {AXES.map((axis, idx) => {
        const [xEnd, yEnd] = pointFor(idx, 1.0);
        const [xLabel, yLabel] = pointFor(idx, 1.24);
        return (
          <g key={axis.key}>
            <line
              x1={center}
              y1={center}
              x2={xEnd}
              y2={yEnd}
              stroke="#1E2942"
              strokeWidth={1}
            />
            <text
              x={xLabel}
              y={yLabel}
              textAnchor="middle"
              dominantBaseline="middle"
              className="fill-slate-300 text-[10px] font-medium"
            >
              {axis.label} ({vector[axis.key]})
            </text>
          </g>
        );
      })}

      <polygon
        points={polygonPoints}
        fill="rgba(16, 185, 129, 0.22)"
        stroke="#10B981"
        strokeWidth={2.2}
      />

      {AXES.map((axis, idx) => {
        const [px, py] = pointFor(idx, (vector[axis.key] ?? 0) / 1000);
        return (
          <circle
            key={axis.key}
            cx={px}
            cy={py}
            r={4}
            fill="#6366F1"
            stroke="#F8FAFC"
            strokeWidth={1.5}
          />
        );
      })}
    </svg>
  );
}
