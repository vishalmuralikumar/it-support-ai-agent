import { editable, live } from "./live";
import { useEffect, useRef, useState, Fragment } from "react";
import {
  ArrowLeft,
  Lock,
  Globe,
  Bold,
  Italic,
  Code2,
  Send,
  Zap,
  History,
  PanelRight,
  ChevronDown,
} from "lucide-react";
import {
  type Ticket,
  type Attachment,
  type Entry,
  people,
  agents,
  assets,
  departments,
  cities,
  groups,
  priorities,
  statuses,
  subs,
  categories,
  codes,
  types,
  date,
  iso,
  done,
} from "./model";
import {
  Avatar,
  SLA,
  Status,
  Files,
  Upload,
  Options,
  Stars,
  Empty,
} from "./ui";
const macros = [
  "Thanks for reaching out. I’m investigating this now and will update you shortly.",
  "Could you send a screenshot of the error with any sensitive details removed?",
  "Please restart your device and let us know if the issue persists.",
  "We’ve applied a fix. Could you confirm that everything is working?",
];
function Rich({ text }: { text: string }) {
  return (
    <div className="whitespace-pre-wrap wrap-anywhere">
      {text
        .split(/(```[\s\S]*?```|\*\*[^*]+\*\*|_[^_\n]+_)/g)
        .map((s, i) =>
          i % 2 === 0 ? (
            <Fragment key={i}>{s}</Fragment>
          ) : s.startsWith("```") ? (
            <pre key={i}>{s.slice(3, -3)}</pre>
          ) : s.startsWith("**") ? (
            <strong key={i}>{s.slice(2, -2)}</strong>
          ) : (
            <em key={i}>{s.slice(1, -1)}</em>
          ),
        )}
    </div>
  );
}
type Draft = { reading?: boolean; text: string; files: Attachment[] };
export type Update = (
  t: Ticket,
  patch: Partial<Ticket>,
  message?: string,
) => Promise<boolean | undefined>;
export function Detail({
  shortcut,
  t,
  queue,
  open,
  back,
  portal,
  update,
  now,
}: {
  shortcut: { current: string };
  t: Ticket;
  queue: Ticket[];
  open: (t: Ticket) => void;
  back: () => void;
  portal: boolean;
  update: Update;
  now: number;
}) {
  const [note, setNote] = useState(false),
    [drafts, setDrafts] = useState<Record<string, Draft>>({}),
    [macro, setMacro] = useState(false),
    [q, search] = useState(""),
    [panel, setPanel] = useState(false),
    [filter, setFilter] = useState("");
  const input = useRef<HTMLTextAreaElement>(null),
    timeline = useRef<HTMLDivElement>(null),
    current = useRef<HTMLButtonElement>(null);
  const id = t.ticket_id,
    who = people[t.requester_id],
    key = id + note,
    draft = drafts[key] || { text: "", files: [] };
  function edit(p: Partial<Draft>) {
    setDrafts((old) => ({ ...old, [key]: { ...draft, ...old[key], ...p } }));
  }
  function mode(internal: boolean) {
    setNote(internal);
    setMacro(false);
    input.current?.focus();
  }
  async function post() {
    if (draft.reading || (!draft.text.trim() && !draft.files.length)) return;
    const at = iso();
    const entry: Entry = {
      kind: note ? "Internal Note" : "Public Reply",
      author: portal ? who : agents[0],
      at,
      text: draft.text.trim(),
      files: draft.files,
    };
    const saved = await update(
      t,
      {
        events: [...t.events, entry],
        attachments: note ? t.attachments : [...t.attachments, ...draft.files],
        first_response_at:
          !portal && !note && !t.first_response_at ? at : t.first_response_at,
      },
      note ? "Private note added" : "Public reply posted",
    );
    if (saved === false) return;
    edit({ text: "", files: [] });
    setMacro(false);
  }
  function insert(start: string, end = "") {
    const el = input.current!,
      a = el.selectionStart,
      b = el.selectionEnd;
    edit({
      text:
        draft.text.slice(0, a) +
        start +
        draft.text.slice(a, b) +
        end +
        draft.text.slice(b),
    });
    requestAnimationFrame(() => {
      el.focus();
      el.setSelectionRange(a + start.length, b + start.length);
    });
  }
  useEffect(() => {
    setNote(false);
    setMacro(false);
    setPanel(false);
    current.current?.scrollIntoView({ block: "nearest" });
  }, [id]);
  useEffect(() => {
    const el = timeline.current!;
    el.scrollTop = el.scrollHeight;
  }, [id, t.events.length]);
  useEffect(() => {
    function statusMenu() {
      setPanel(true);
      requestAnimationFrame(() => {
        const el = document.querySelector<HTMLSelectElement>("#status");
        el?.focus();
        try {
          el?.showPicker();
        } catch {}
      });
    }
    if (shortcut.current) {
      const k = shortcut.current;
      shortcut.current = "";
      if (k === "s") statusMenu();
      else mode(k === "n");
    }
    function handle(e: KeyboardEvent) {
      if (document.querySelector("dialog[open],.dropdown")) return;
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
        e.preventDefault();
        post();
        return;
      }
      if (
        e.ctrlKey ||
        e.metaKey ||
        e.altKey ||
        (e.target as HTMLElement).closest(
          "input,textarea,select,[contenteditable]",
        )
      )
        return;
      const k = e.key.toLowerCase();
      if (k === "r" || (k === "n" && !portal)) {
        e.preventDefault();
        mode(k === "n");
      }
      if (!portal && k === "a") update(t, { assignee_id: 0 });
      if (!portal && k === "e") update(t, { status: "Resolved" });
      if (!portal && k === "s") statusMenu();
      if (k === "j" || k === "k") {
        const i = visible.indexOf(t);
        const next = visible[i + (k === "j" ? 1 : -1)];
        if (next) open(next);
      }
    }
    window.addEventListener("keydown", handle);
    return () => window.removeEventListener("keydown", handle);
  });
  const visible = queue.filter((x) =>
    (x.ticket_id + " " + x.subject)
      .toLowerCase()
      .includes(filter.toLowerCase()),
  );
  const initial = t.attachments.filter(
    (f) => !t.events.some((e) => e.files?.some((file) => file.id === f.id)),
  );
  const mine = assets.filter((a) => a.name === who);
  const properties = [
    ["status", "Status", statuses],
    ["priority", "Priority", priorities],
    ["type", "Type", types],
    ["category", "Category", categories],
    ["subcategory", "Subcategory", subs[categories.indexOf(t.category)] || []],
    ["assigned_group", "Assigned group", groups],
  ] as const;
  return (
    <div className={"detail " + (portal ? "portal-detail" : "")}>
      {!portal && (
        <aside className="mini">
          <div className="p-4">
            <button onClick={back}>
              <ArrowLeft />
              Ticket queue
            </button>
            <input
              placeholder="Find in queue"
              aria-label="Find in queue"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            />
          </div>
          {visible.map((x) => (
            <button
              ref={x === t ? current : null}
              className="mini-row"
              key={x.ticket_id}
              aria-current={x === t}
              onClick={() => open(x)}
            >
              <span className="line">
                <span className="flex items-center gap-2">
                  <i className={"dot " + x.priority} />
                  {x.ticket_id}
                </span>
                <SLA t={x} now={now} />
              </span>
              <strong>{x.subject}</strong>
            </button>
          ))}
          {!visible.length && <Empty>No matching tickets</Empty>}
        </aside>
      )}
      <div className="thread">
        <div className="p-5 border-b">
          <div className="line">
            <button onClick={back}>
              <ArrowLeft />
              {id}
            </button>
            <Status t={t} />
            {!portal && (
              <button
                className="contextBtn"
                aria-label="Ticket properties"
                onClick={() => setPanel(!panel)}
              >
                <PanelRight />
              </button>
            )}
          </div>
          {live && t.link && (
            <a className="link" href={t.link} rel="noreferrer" target="_blank">
              Open in Jira
            </a>
          )}
          <h2 className="mt-2">{t.subject}</h2>
          {t.software && <small>Software · {t.software}</small>}
          {portal && done(t) && (
            <Stars
              t={t}
              rate={(n) =>
                update(t, { csat_score: n }, "Thanks for your feedback")
              }
            />
          )}
        </div>
        <div ref={timeline} className="timeline">
          <article>
            <div className="by">
              <Avatar name={who} />
              {who}
              <small>{date(t.created_at)}</small>
            </div>
            <p className="whitespace-pre-wrap">{t.description}</p>
            <Files files={initial} />
          </article>
          {t.events
            .filter((e) => !portal || e.kind === "Public Reply")
            .map((e, i) =>
              e.kind === "System" ? (
                <div key={i} className="audit">
                  <History />
                  {e.text} · {date(e.at)}
                </div>
              ) : (
                <article
                  key={i}
                  className={e.kind === "Internal Note" ? "note" : ""}
                >
                  <div className="by">
                    <Avatar name={e.author} />
                    {e.author}
                    <small>{date(e.at)}</small>
                  </div>
                  <small className="flex gap-2 items-center mb-2">
                    {e.kind === "Internal Note" ? <Lock /> : <Globe />}
                    {e.kind}
                  </small>
                  <Rich text={e.text} />
                  <Files files={e.files || []} />
                </article>
              ),
            )}
        </div>
        <div className={"composer " + (note ? "note" : "")}>
          {!portal && (
            <div className="flex flex-wrap gap-1">
              <button aria-pressed={!note} onClick={() => mode(false)}>
                <Globe />
                Public Reply
              </button>
              <button aria-pressed={note} onClick={() => mode(true)}>
                <Lock />
                Internal Note
              </button>
            </div>
          )}
          <textarea
            ref={input}
            aria-label="Message"
            value={draft.text}
            placeholder={
              note ? "Add a private note for agents…" : "Write a reply…"
            }
            onChange={(e) => edit({ text: e.target.value })}
          />
          {/\*\*|_|\x60{3}/.test(draft.text) && (
            <div className="preview">
              <Rich text={draft.text} />
            </div>
          )}
          <div className="flex items-center gap-1 flex-wrap relative">
            {(
              [
                ["Bold", Bold, "**"],
                ["Italic", Italic, "_"],
                ["Code block", Code2, "```"],
              ] as const
            ).map(([label, Icon, s]) => (
              <button
                key={label}
                title={label}
                aria-label={label}
                onClick={() => insert(s, s)}
              >
                <Icon />
              </button>
            ))}
            <Upload
              key={key}
              pending={(reading) => edit({ reading })}
              compact
              files={draft.files}
              change={(files) => edit({ files })}
            />
            {!portal && (
              <button
                aria-label="Macros"
                onClick={() => {
                  setMacro(!macro);
                  search("");
                }}
              >
                <Zap />
                <ChevronDown />
              </button>
            )}
            {macro && (
              <div className="macro card">
                <input
                  autoFocus
                  placeholder="Search canned responses"
                  value={q}
                  onChange={(e) => search(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Escape") setMacro(false);
                  }}
                />
                {macros
                  .filter((m) => m.toLowerCase().includes(q.toLowerCase()))
                  .map((m) => (
                    <button
                      key={m}
                      onClick={() => {
                        insert(m);
                        setMacro(false);
                      }}
                    >
                      {m}
                    </button>
                  ))}
                {!macros.some((m) =>
                  m.toLowerCase().includes(q.toLowerCase()),
                ) && <p>No responses found</p>}
              </div>
            )}
            <button
              className="primary ml-auto"
              disabled={
                draft.reading || (!draft.text.trim() && !draft.files.length)
              }
              onClick={post}
            >
              <Send />
              {note ? "Add note" : "Send"}
            </button>
          </div>
        </div>
      </div>
      {!portal && (
        <aside className={"properties " + (panel ? "shown" : "")} key={id}>
          <div className="line">
            <h3>Ticket properties</h3>
            <button className="contextBtn" onClick={() => setPanel(false)}>
              Done
            </button>
          </div>
          {properties.map(([k, label, options]) => (
            <label key={k}>
              {label}
              <select
                id={k}
                disabled={!editable(k)}
                value={t[k]}
                onChange={(e) =>
                  update(t, {
                    [k]: e.target.value,
                    ...(k === "category"
                      ? { subcategory: subs[e.target.selectedIndex][0] }
                      : {}),
                  })
                }
              >
                {!(options as readonly string[]).includes(t[k]) && (
                  <option value={t[k]}>{t[k] || "Managed in Jira"}</option>
                )}
                <Options values={options} />
              </select>
            </label>
          ))}
          <label>
            Assignee
            <select
              value={t.assignee_id ?? ""}
              onChange={(e) =>
                update(t, {
                  assignee_id: e.target.value === "" ? null : +e.target.value,
                })
              }
            >
              <option value="">Unassigned</option>
              {agents.map((a, i) => (
                <option key={a} value={i}>
                  {a}
                </option>
              ))}
            </select>
          </label>
          <label>
            Tags
            <input
              key={t.tags.join()}
              defaultValue={t.tags.join(", ")}
              placeholder="Comma-separated"
              onBlur={(e) =>
                update(t, {
                  tags: e.target.value
                    .split(",")
                    .map((s) => s.trim())
                    .filter(Boolean),
                })
              }
            />
          </label>
          <label>
            SLA due
            <input
              disabled={!editable("sla_due_at")}
              type="datetime-local"
              key={t.sla_due_at}
              defaultValue={
                !t.sla_due_at
                  ? ""
                  : new Date(
                      Date.parse(t.sla_due_at) -
                        new Date(t.sla_due_at).getTimezoneOffset() * 60000,
                    )
                      .toISOString()
                      .slice(0, 16)
              }
              onBlur={(e) => {
                if (e.target.value && e.target.value !== e.target.defaultValue)
                  update(t, {
                    sla_due_at: new Date(e.target.value).toISOString(),
                  });
              }}
            />
          </label>
          <label>
            Resolution code
            <select
              disabled={!editable("resolution_code")}
              value={t.resolution_code ?? ""}
              onChange={(e) =>
                update(t, {
                  resolution_code: codes[e.target.selectedIndex - 1] ?? null,
                })
              }
            >
              <option value="">None</option>
              <Options values={codes} />
            </select>
          </label>
          <div className="card p-3 grid gap-2">
            <h3>Requester</h3>
            <div className="by">
              <Avatar name={who} />
              {who}
            </div>
            <small>
              {departments[t.requester_id]} · {cities[t.requester_id]}
            </small>
            <label>
              Linked asset
              <select
                disabled={!editable("asset_id")}
                value={t.asset_id || ""}
                onChange={(e) =>
                  update(t, { asset_id: e.target.value || null })
                }
              >
                <option value="">None</option>
                {t.asset_id && !mine.some((a) => a.id === t.asset_id) && (
                  <option>{t.asset_id}</option>
                )}
                {mine.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.id} · {a.model}
                  </option>
                ))}
              </select>
            </label>
            {mine.map((a) => (
              <small key={a.id}>
                {a.id} · {a.model}
              </small>
            ))}
            <strong>Recent tickets</strong>
            {queue
              .filter((x) => x !== t && x.requester_id === t.requester_id)
              .slice(0, 3)
              .map((x) => (
                <button key={x.ticket_id} onClick={() => open(x)}>
                  {x.ticket_id} · {x.subject}
                </button>
              ))}
            {!queue.some(
              (x) => x !== t && x.requester_id === t.requester_id,
            ) && <small>No other tickets</small>}
          </div>
        </aside>
      )}
    </div>
  );
}
