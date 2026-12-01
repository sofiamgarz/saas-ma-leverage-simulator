import React from "react";
import type { PercentileSeries } from "./types";

interface FanChartProps {
  title: string;
  series: PercentileSeries;
  formatValue: (v: number) => string;
  threshold?: number;
  color?: string;
}

export const FanChart: React.FC<FanChartProps> = ({
  title,
  series,
  formatValue,
  threshold,
  color = "#38bdf8",
}) => {
  const width = 560;
  const height = 220;
  const padL = 54;
  const padR = 16;
  const padT = 18;
  const padB = 30;
  const innerW = width - padL - padR;
  const innerH = height - padT - padB;

  const allVals = [...series.p10, ...series.p50, ...series.p90];
  if (threshold !== undefined) allVals.push(threshold);
  const minY = Math.min(...allVals, 0);
  const maxY = Math.max(...allVals) * 1.08 + 1e-6;
  const n = series.quarters.length;

  const xOf = (idx: number) => padL + (idx / Math.max(1, n - 1)) * innerW;
  const yOf = (val: number) => padT + innerH - ((val - minY) / (maxY - minY)) * innerH;

  const bandPoints = [
    ...series.p90.map((v, i) => `${xOf(i)},${yOf(v)}`),
    ...[...series.p10].reverse().map((v, i) => `${xOf(n - 1 - i)},${yOf(v)}`),
  ].join(" ");

  const medianLine = series.p50.map((v, i) => `${xOf(i)},${yOf(v)}`).join(" ");

  return (
    <div className="card">
      <h3>{title}</h3>
      <svg viewBox={`0 0 ${width} ${height}`} className="chart-svg">
        {[0, 0.25, 0.5, 0.75, 1].map((t) => {
          const val = minY + t * (maxY - minY);
          const y = yOf(val);
          return (
            <g key={t}>
              <line x1={padL} x2={width - padR} y1={y} y2={y} stroke="#1e293b" />
              <text x={padL - 8} y={y + 4} textAnchor="end" fontSize="10" fill="#94a3b8">
                {formatValue(val)}
              </text>
            </g>
          );
        })}
        {threshold !== undefined && (
          <line
            x1={padL}
            x2={width - padR}
            y1={yOf(threshold)}
            y2={yOf(threshold)}
            stroke="#f87171"
            strokeDasharray="5 4"
            strokeWidth={1.5}
          />
        )}
        <polygon points={bandPoints} fill={color} fillOpacity={0.2} />
        <polyline points={medianLine} fill="none" stroke={color} strokeWidth={2.5} />
        {series.quarters.map((q, i) =>
          q % 4 === 0 || q === 1 ? (
            <text
              key={q}
              x={xOf(i)}
              y={height - 8}
              textAnchor="middle"
              fontSize="10"
              fill="#94a3b8"
            >
              Q{q}
            </text>
          ) : null,
        )}
      </svg>
    </div>
  );
};
