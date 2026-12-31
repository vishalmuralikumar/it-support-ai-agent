import { useState, useEffect } from "react";
import {
  ArrowUpDown,
  ArrowDown,
  ArrowUp,
  ChevronLeft,
  ChevronRight,
  SlidersHorizontal,
  Search,
  Ticket as Icon,
  UserRoundMinus,
  Clock3,
  TriangleAlert,
  Star,
} from "lucide-react";
import {
  type Ticket,
  people,
  priorities,
  statuses,
  agents,
  done,
  sla,
  date,
} from "./model";
import { Avatar, Status, Priority, SLA, Empty, Options } from "./ui";
export function Metrics({ tickets, now }: { tickets: Ticket[]; now: number }) {
  const open = tickets.filter((t) => !done(t)),
    rated = tickets.filter((t) => t.csat_score),
    responded = tickets.filter((t) => t.first_response_at);
  const avg = (a: number[]) => a.reduce((x, y) => x + y, 0) / a.length;
  const metrics = [
    [
      "Open Tickets",
      open.length,
      Icon,
      "blue",
      open.filter((t) => t.priority === "Critical").length + " critical",
    ],
    [
      "Unassigned",
      open.filter((t) => t.assignee_id === null).length,
      UserRoundMinus,
      "violet",
      "Awaiting assignment",
    ],
    [
      "First Response",
      responded.length
        ? Math.round(
            avg(
              responded.map(
                (t) =>
                  (Date.parse(t.first_response_at!) -
                    Date.parse(t.created_at)) /
                  60000,
              ),
            ),
          ) + "m"
        : "—",
      Clock3,
      "indigo",
      "Average response time",
    ],
    [
      "SLA Breaches",
      open.filter((t) => sla(t, now)[0] === "red").length,
      TriangleAlert,
      "red",
      open.filter((t) => sla(t, now)[0] === "amber").length + " at risk",
    ],
    [
      "CSAT Score",
      rated.length ? avg(rated.map((t) => t.csat_score!)).toFixed(1) : "—",
      Star,
      "green",
      rated.length + " ratings",
    ],
  ] as const;
  return (
    <div className="metrics">
      {metrics.map(([label, value, I, color, caption], i) => (
        <div className="card metric" key={label}>
          <div className="line">
            <span>{label}</span>
            <b className={color}>
              <I />
            </b>
          </div>
          <strong>
            {value}
            {i === 4 && <small> / 5</small>}
          </strong>
          <small>{caption}</small>
        </div>
      ))}
    </div>
  );
}
export const initial = {
  q: "",
  scope: "All tickets",
  priority: "",
  status: "",
  risk: "",
  sort: "",
  desc: false,
  page: 0,
};
export function filtered(tickets: Ticket[], f: typeof initial, now: number) {
  const rows = tickets.filter(
    (t) =>
      (f.scope === "All tickets" ||
        (f.scope === "Assigned to me"
          ? t.assignee_id === 0
          : t.assignee_id === null)) &&
      (!f.priority || t.priority === f.priority) &&
      (!f.status || t.status === f.status) &&
      (!f.risk || sla(t, now)[0] === f.risk) &&
      [t.ticket_id, t.subject, people[t.requester_id], ...t.tags]
        .join(" ")
        .toLowerCase()
        .includes(f.q.toLowerCase()),
  );
  function value(t: Ticket) {
    switch (f.sort) {
      case "Ticket":
        return t.subject;
      case "Requester":
        return people[t.requester_id];
      case "Priority":
        return priorities.indexOf(t.priority);
      case "Status":
        return t.status;
      case "SLA":
        return t.sla_due_at;
      case "Assignee":
        return agents[t.assignee_id ?? -1] || "";
      default:
        return t.updated_at;
    }
  }
  return f.sort
    ? rows.sort(
        (a, b) =>
          (value(a) < value(b) ? -1 : value(a) > value(b) ? 1 : 0) *
          (f.desc ? -1 : 1),
      )
    : rows;
}
type Props = {
  tickets: Ticket[];
  rows: Ticket[];
  f: typeof initial;
  set: (f: typeof initial) => void;
  open: (t: Ticket) => void;
  bulk: (ids: string[], p: Partial<Ticket>) => void;
  now: number;
  portal: boolean;
  focus: string;
};
export function Queue({
  tickets,
  rows,
  f,
  set,
  open,
  bulk,
  now,
  portal,
  focus,
}: Props) {
  const [checks, check] = useState<string[]>([]),
    [filters, toggle] = useState(!!(f.status || f.priority || f.risk));
  const page = Math.min(f.page, Math.max(0, Math.ceil(rows.length / 8) - 1)),
    start = page * 8,
    shown = rows.slice(start, start + 8);
  const all = shown.every((t) => checks.includes(t.ticket_id));
  function change(p: Partial<typeof initial>) {
    set({ ...f, page: 0, ...p });
    check([]);
  }
  function apply(p: Partial<Ticket>) {
    bulk(checks, p);
    check([]);
  }
  useEffect(() => {
    const i = rows.findIndex((x) => x.ticket_id === focus);
    if (i >= 0) {
      if (Math.floor(i / 8) !== page) set({ ...f, page: Math.floor(i / 8) });
      else
        document
          .querySelector(".focused")
          ?.scrollIntoView({ block: "nearest" });
    }
  }, [focus, page]);
  return (
    <section className="card queue">
      <div className="line px-5 pt-5 flex-wrap">
        <h2>
          {portal ? "My tickets" : "Ticket queue"}{" "}
          <span className="count">{rows.length}</span>
        </h2>
        <div className="flex items-center flex-wrap gap-2">
          <div className="searchbox">
            <Search />
            <input
              placeholder="Search tickets…"
              aria-label="Search tickets"
              value={f.q}
              onChange={(e) => change({ q: e.target.value })}
            />
          </div>
          <button
            className="outlineBtn"
            aria-pressed={filters}
            onClick={() => toggle(!filters)}
          >
            <SlidersHorizontal />
            Filters{[f.status, f.priority, f.risk].filter(Boolean).length || ""}
          </button>
        </div>
      </div>
      {!portal && (
        <div className="tabs">
          {["All tickets", "Assigned to me", "Unassigned"].map((name) => (
            <button
              key={name}
              aria-pressed={f.scope === name}
              onClick={() => change({ scope: name })}
            >
              {name}
              <small>
                {
                  tickets.filter(
                    (t) =>
                      name === "All tickets" ||
                      t.assignee_id === (name === "Assigned to me" ? 0 : null),
                  ).length
                }
              </small>
            </button>
          ))}
        </div>
      )}
      {filters && (
        <div className="tools">
          <select
            aria-label="Status filter"
            value={f.status}
            onChange={(e) => change({ status: e.target.value })}
          >
            <option value="">All statuses</option>
            <Options values={statuses} />
          </select>
          <select
            aria-label="Priority filter"
            value={f.priority}
            onChange={(e) => change({ priority: e.target.value })}
          >
            <option value="">All priorities</option>
            <Options values={priorities} />
          </select>
          <select
            aria-label="SLA filter"
            value={f.risk}
            onChange={(e) => change({ risk: e.target.value })}
          >
            <option value="">All SLAs</option>
            <option value="red">Breached</option>
            <option value="amber">At risk</option>
            <option value="green">On track</option>
          </select>
          <button onClick={() => change(initial)}>Clear filters</button>
        </div>
      )}
      {!!checks.length && !portal && (
        <div className="tools blue">
          <strong>{checks.length} selected</strong>
          <select
            aria-label="Bulk assign"
            value=""
            onChange={(e) =>
              apply({
                assignee_id: e.target.value === "none" ? null : +e.target.value,
              })
            }
          >
            <option disabled value="">
              Assign to…
            </option>
            <option value="none">Unassigned</option>
            {agents.map((a, i) => (
              <option key={a} value={i}>
                {a}
              </option>
            ))}
          </select>
          <select
            aria-label="Bulk status"
            value=""
            onChange={(e) =>
              apply({ status: statuses[e.target.selectedIndex - 1] })
            }
          >
            <option disabled value="">
              Change status
            </option>
            <Options values={statuses} />
          </select>
          <select
            aria-label="Bulk priority"
            value=""
            onChange={(e) =>
              apply({ priority: priorities[e.target.selectedIndex - 1] })
            }
          >
            <option disabled value="">
              Change priority
            </option>
            <Options values={priorities} />
          </select>
          <button onClick={() => check([])}>Cancel</button>
        </div>
      )}
      <div className={"overflow-auto " + (portal ? "mt-4" : "")}>
        <table className={portal ? "personal" : "agent-table"}>
          <thead>
            <tr>
              {!portal && (
                <th>
                  <input
                    type="checkbox"
                    aria-label="Select page"
                    checked={!!shown.length && all}
                    disabled={!shown.length}
                    onChange={() =>
                      check(
                        all
                          ? checks.filter(
                              (id) => !shown.some((t) => t.ticket_id === id),
                            )
                          : [
                              ...new Set([
                                ...checks,
                                ...shown.map((t) => t.ticket_id),
                              ]),
                            ],
                      )
                    }
                  />
                </th>
              )}
              {(portal
                ? ["Ticket", "Status", "Priority", "Updated"]
                : [
                    "Ticket",
                    "Requester",
                    "Status",
                    "Priority",
                    "SLA",
                    "Assignee",
                  ]
              ).map((label) => (
                <th
                  key={label}
                  aria-sort={
                    f.sort === label
                      ? f.desc
                        ? "descending"
                        : "ascending"
                      : "none"
                  }
                >
                  <button
                    onClick={() =>
                      change({ sort: label, desc: f.sort === label && !f.desc })
                    }
                  >
                    {label}
                    {f.sort !== label ? (
                      <ArrowUpDown />
                    ) : f.desc ? (
                      <ArrowDown />
                    ) : (
                      <ArrowUp />
                    )}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.map((t) => (
              <tr
                key={t.ticket_id}
                className={
                  focus === t.ticket_id || checks.includes(t.ticket_id)
                    ? "focused"
                    : ""
                }
                onClick={() => open(t)}
              >
                {!portal && (
                  <td onClick={(e) => e.stopPropagation()}>
                    <input
                      type="checkbox"
                      checked={checks.includes(t.ticket_id)}
                      aria-label={"Select " + t.ticket_id}
                      onChange={(e) =>
                        check(
                          e.target.checked
                            ? [...checks, t.ticket_id]
                            : checks.filter((x) => x !== t.ticket_id),
                        )
                      }
                    />
                  </td>
                )}
                <td>
                  <button className="subject" title={t.subject}>
                    <strong>{t.subject}</strong>
                    <small>{t.ticket_id}</small>
                  </button>
                </td>
                {!portal && (
                  <td>
                    <span className="person">
                      <Avatar name={people[t.requester_id]} />
                      {people[t.requester_id]}
                    </span>
                  </td>
                )}
                <td>
                  <Status t={t} />
                </td>
                <td>
                  <Priority t={t} />
                </td>
                {portal ? (
                  <td>{date(t.updated_at)}</td>
                ) : (
                  <>
                    <td>
                      <SLA t={t} now={now} />
                    </td>
                    <td>
                      {t.assignee_id === null ? (
                        <small>Unassigned</small>
                      ) : (
                        agents[t.assignee_id]
                      )}
                    </td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!rows.length ? (
        <Empty>
          No matches. Try another ticket ID or clear the filters.
          <button className="outlineBtn" onClick={() => change(initial)}>
            Show all tickets
          </button>
        </Empty>
      ) : (
        <footer className="line px-5 py-3">
          <small>
            Showing {start + 1}–{start + shown.length} of {rows.length} tickets
          </small>
          <div className="flex items-center gap-2">
            <button
              aria-label="Previous page"
              disabled={!page}
              onClick={() => set({ ...f, page: page - 1 })}
            >
              <ChevronLeft />
            </button>
            {page + 1} / {Math.ceil(rows.length / 8)}
            <button
              aria-label="Next page"
              disabled={start + 8 >= rows.length}
              onClick={() => set({ ...f, page: page + 1 })}
            >
              <ChevronRight />
            </button>
          </div>
        </footer>
      )}
    </section>
  );
}
