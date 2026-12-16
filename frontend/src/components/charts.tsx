/**
 * Minimal SVG charts for the dashboard (T-712). No chart library was
 * needed yet (the 30-day in/out series and the two distribution bars are
 * simple); keeping this local avoids a heavy dependency and stays
 * testable in jsdom.
 */
import { Flex, Tooltip, Typography } from "antd";
import type { MovementDay } from "../api/types";
import { t } from "../lib/locale";

const IN_COLOR = "#1677ff";
const OUT_COLOR = "#fa8c16";

/** Grouped bars of quantity_in / quantity_out per day. */
export function MovementsChart({ points }: { points: MovementDay[] }) {
  const width = 720;
  const height = 220;
  const pad = { top: 10, right: 10, bottom: 24, left: 46 };
  const n = Math.max(points.length, 1);
  const innerW = width - pad.left - pad.right;
  const innerH = height - pad.top - pad.bottom;
  const maxQty = Math.max(
    1,
    ...points.map((p) => Math.max(Number(p.quantity_in), Number(p.quantity_out))),
  );
  const slot = innerW / n;
  const barW = Math.max(2, slot * 0.35);

  const y = (v: number) => pad.top + innerH - (v / maxQty) * innerH;

  return (
    <div>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={t.dashboard.movements30d}
        style={{ width: "100%", height: "auto" }}
        data-testid="movements-chart"
      >
        {/* gridlines at 0, half, max */}
        {[0, maxQty / 2, maxQty].map((v) => (
          <g key={v}>
            <line
              x1={pad.left}
              x2={width - pad.right}
              y1={y(v)}
              y2={y(v)}
              stroke="#e5e7eb"
              strokeWidth={1}
            />
            <text x={pad.left - 6} y={y(v) + 4} textAnchor="end" fontSize={10} fill="#8c8c8c">
              {Number.isInteger(v) ? v : v.toFixed(0)}
            </text>
          </g>
        ))}
        {points.map((p, i) => {
          const x0 = pad.left + i * slot + slot / 2;
          const qi = Number(p.quantity_in);
          const qo = Number(p.quantity_out);
          return (
            <g key={p.date}>
              <title>{`${p.date} — ${t.dashboard.qtyIn}: ${qi}, ${t.dashboard.qtyOut}: ${qo}`}</title>
              <rect
                x={x0 - barW - 1}
                y={y(qi)}
                width={barW}
                height={pad.top + innerH - y(qi)}
                fill={IN_COLOR}
                rx={1.5}
              />
              <rect
                x={x0 + 1}
                y={y(qo)}
                width={barW}
                height={pad.top + innerH - y(qo)}
                fill={OUT_COLOR}
                rx={1.5}
              />
              {(i === 0 || i === n - 1 || i % 7 === 0) && (
                <text x={x0} y={height - 8} textAnchor="middle" fontSize={10} fill="#8c8c8c">
                  {p.date.slice(5)}
                </text>
              )}
            </g>
          );
        })}
      </svg>
      <Flex gap={16} style={{ marginTop: 4 }}>
        <Legend color={IN_COLOR} label={t.dashboard.qtyIn} />
        <Legend color={OUT_COLOR} label={t.dashboard.qtyOut} />
      </Flex>
    </div>
  );
}

function Legend({ color, label }: { color: string; label: string }) {
  return (
    <Flex align="center" gap={6}>
      <span style={{ width: 10, height: 10, background: color, borderRadius: 2 }} />
      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
        {label}
      </Typography.Text>
    </Flex>
  );
}

export interface DistRow {
  name: string;
  value: number;
}

/** Horizontal bars for warehouse/category distribution (FR-DASH-05). */
export function DistributionBars({ rows, limit = 10 }: { rows: DistRow[]; limit?: number }) {
  const shown = rows.slice(0, limit);
  const max = Math.max(1, ...shown.map((r) => r.value));
  return (
    <Flex vertical gap={6} data-testid="distribution-bars">
      {shown.map((r) => (
        <Tooltip key={r.name} title={`${r.name}: ${r.value}`}>
          <Flex align="center" gap={8}>
            <Typography.Text style={{ width: 120, fontSize: 12 }} ellipsis>
              {r.name}
            </Typography.Text>
            <div style={{ flex: 1, background: "#f0f0f0", borderRadius: 4, height: 14 }}>
              <div
                style={{
                  width: `${(r.value / max) * 100}%`,
                  background: IN_COLOR,
                  borderRadius: 4,
                  height: 14,
                  minWidth: 2,
                }}
              />
            </div>
            <Typography.Text style={{ width: 70, textAlign: "right", fontSize: 12 }}>
              {r.value}
            </Typography.Text>
          </Flex>
        </Tooltip>
      ))}
      {shown.length === 0 && <Typography.Text type="secondary">{t.table.empty}</Typography.Text>}
    </Flex>
  );
}
