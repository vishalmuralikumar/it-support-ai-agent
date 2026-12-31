import {
  Gate,
  live,
  session,
  signOut,
  refreshDesk,
  getEvents,
  submit,
  savePatch,
} from "./live";
import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Layers,
  LayoutDashboard,
  Ticket as TicketIcon,
  BookOpen,
  Monitor,
  Users,
  Settings,
  PanelLeft,
  Search,
  Plus,
  Bell,
  Moon,
  Sun,
  ChevronDown,
  Keyboard,
  Menu,
  CheckCircle2,
  ArrowUpRight,
  MessagesSquare,
  Wifi,
  KeyRound,
  AppWindow,
  ArrowRight,
  Headphones,
  CalendarDays,
  ChevronRight,
} from "lucide-react";
import {
  type Ticket,
  people,
  agents,
  departments,
  cities,
  articles,
  assets,
  categories,
  date,
  iso,
  storage,
  seed,
  done,
} from "./model";
import { Queue, initial, filtered, Metrics } from "./queue";
import { Modal, NewTicket, Empty, Avatar, related } from "./ui";
import { Detail } from "./detail";
const pages = [
  ["Dashboard", LayoutDashboard],
  ["Ticket Queue", TicketIcon],
  ["Knowledge Base", BookOpen],
  ["Assets", Monitor],
  ["Users", Users],
  ["Settings", Settings],
] as const;
const shortcuts = [
  ["/ or Ctrl / ⌘ K", "Command palette"],
  ["J / K", "Next / previous ticket"],
  ["Enter", "Open highlighted ticket"],
  ["R", "Public reply"],
  ["N", "Internal note"],
  ["A", "Assign to me"],
  ["E", "Resolve"],
  ["S", "Choose status"],
  ["Ctrl / ⌘ Enter", "Send reply or note"],
];
const display = (k: string, v: unknown) =>
  k === "assignee_id"
    ? v == null
      ? "Unassigned"
      : agents[Number(v)]
    : k === "sla_due_at"
      ? date(String(v))
      : String(v || "None");
declare const PUBLIC_DEMO: boolean;
const publicDemo = typeof PUBLIC_DEMO !== "undefined" && PUBLIC_DEMO;
function App() {
  const [tickets, setTickets] = useState<Ticket[]>([]),
    [loaded, load] = useState(false),
    [failure, fail] = useState(false);
  const [dark, theme] = useState(() => localStorage.theme === "dark"),
    [collapsed, collapse] = useState(false),
    [mobile, menu] = useState(false);
  const [portal, role] = useState(live && !session.staff),
    [page, setPage] = useState("Dashboard"),
    [selected, select] = useState(""),
    [focus, highlight] = useState("");
  const [modal, show] = useState(""),
    [dropdown, drop] = useState(""),
    [category, choose] = useState(""),
    [article, read] = useState(articles[0]),
    [user, profile] = useState(0);
  const [f, set] = useState(initial),
    [query, search] = useState(""),
    [cmd, type] = useState(""),
    [index, point] = useState(0);
  const [toast, notify] = useState(""),
    [now, tick] = useState(Date.now()),
    [readAt, mark] = useState(Number(localStorage.readAt || 0));
  const timeout = useRef<number>(0),
    shortcut = useRef("");
  const writing = useRef(false);
  const [problem, setProblem] = useState("");
  const [revision, reload] = useState(0);
  useEffect(() => {
    if (live) {
      setTickets(session.tickets);
      load(true);
    } else
      storage()
        .then((data) => setTickets(data ?? seed()))
        .catch(() => {
          fail(true);
          setTickets(seed());
        })
        .finally(() => load(true));
    const timer = setInterval(() => tick(Date.now()), 15000);
    return () => clearInterval(timer);
  }, []);
  useEffect(() => {
    if (loaded && !live) storage(tickets).catch(() => fail(true));
  }, [tickets, loaded]);
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.theme = dark ? "dark" : "light";
  }, [dark]);
  function flash(text: string) {
    notify(text);
    clearTimeout(timeout.current);
    timeout.current = window.setTimeout(() => notify(""), 3200);
  }
  const name = portal ? people[0] : agents[0];
  const allowed = portal
    ? tickets.filter((t) => t.requester_id === 0)
    : tickets;
  const rows = filtered(allowed, f, now),
    active = allowed.find((t) => t.ticket_id === selected);
  useEffect(() => {
    if (!live || !selected) return;
    let cancelled = false;
    getEvents(selected)
      .then((events) => {
        if (!cancelled)
          setTickets((old) =>
            old.map((t) => (t.ticket_id === selected ? { ...t, events } : t)),
          );
      })
      .catch((e) => {
        if (!cancelled) setProblem(e.message);
      });
    return () => {
      cancelled = true;
    };
  }, [selected, revision]);
  async function sync() {
    try {
      setTickets(await refreshDesk());
      reload((n) => n + 1);
      setProblem("");
    } catch (e) {
      setProblem((e as Error).message);
    }
  }
  const inQueue = page === "Dashboard" || page === "Ticket Queue";
  function close() {
    show("");
    drop("");
    menu(false);
  }
  function go(p: string) {
    close();
    select("");
    setPage(p);
    search("");
    set(initial);
    highlight("");
  }
  function open(t: Ticket) {
    close();
    select(t.ticket_id);
    highlight(t.ticket_id);
  }
  function newTicket(c = "") {
    close();
    choose(c);
    show("New Ticket");
  }
  function kb(a: string[]) {
    close();
    read(a);
    show("Article");
  }
  function person(i: number) {
    close();
    profile(i);
    show("User profile");
  }
  function palette() {
    close();
    type("");
    point(0);
    show("Command palette");
  }
  function changeRole(p: boolean) {
    role(p);
    go("Dashboard");
    flash(p ? "End-user portal" : "Agent workspace");
  }
  async function create(t: Ticket) {
    if (live) {
      if (writing.current) return;
      writing.current = true;
      try {
        const result = await submit(t);
        go("Dashboard");
        flash(result.warning || result.key + " created");
        await sync();
        select(result.key);
      } catch (e) {
        window.alert((e as Error).message);
      } finally {
        writing.current = false;
      }
      return;
    }
    const prefix = t.type === "Service Request" ? "REQ" : "INC";
    const n =
      1 +
      Math.max(
        0,
        ...tickets
          .filter((x) => x.ticket_id.startsWith(prefix))
          .map((x) => Number(x.ticket_id.split("-")[1])),
      );
    const ticket = {
      ...t,
      ticket_id: prefix + "-" + String(n).padStart(4, "0"),
    };
    setTickets([ticket, ...tickets]);
    go("Dashboard");
    open(ticket);
    flash(ticket.ticket_id + " created");
  }
  async function modify(
    ids: string[],
    patch: Partial<Ticket>,
    message?: string,
  ) {
    if (live) {
      if (writing.current) {
        flash("Please wait for the last change");
        return false;
      }
      writing.current = true;
      let saved = 0;
      try {
        for (const id of ids) {
          await savePatch(id, patch);
          saved++;
        }
        if (patch.csat_score)
          setTickets((old) =>
            old.map((t) =>
              ids.includes(t.ticket_id) ? { ...t, ...patch } : t,
            ),
          );
        else await sync();
        flash(message || saved + " updated");
        return true;
      } catch (e) {
        if (saved) await sync();
        setProblem(
          saved + " of " + ids.length + " saved. " + (e as Error).message,
        );
        return false;
      } finally {
        writing.current = false;
      }
    }
    const at = iso();
    setTickets((old) =>
      old.map((t) => {
        if (!ids.includes(t.ticket_id)) return t;
        const next = { ...t, ...patch, updated_at: at };
        if (done(t) && !done(next)) {
          next.csat_score = null;
          next.resolution_code = null;
        }
        if (!patch.events && !portal) {
          const changes = (Object.keys(patch) as (keyof Ticket)[])
            .filter((k) => String(patch[k]) !== String(t[k]))
            .map(
              (k) =>
                k.replaceAll("_", " ") +
                " from " +
                display(k, t[k]) +
                " to " +
                display(k, patch[k]),
            );
          if (!changes.length) return t;
          next.events = [
            ...t.events,
            {
              author: name,
              kind: "System",
              at,
              text: name + " changed " + changes.join(", "),
            },
          ];
        }
        return next;
      }),
    );
    flash(
      message ||
        (ids.length > 1
          ? ids.length + " tickets updated"
          : ids[0] +
            (patch.assignee_id === 0 ? " assigned to you" : " updated")),
    );
  }
  const actions = [
    { label: "New Ticket", run: () => newTicket() },
    ...pages
      .filter(
        ([p]) => !portal || !["Assets", "Users", "Ticket Queue"].includes(p),
      )
      .map(([p]) => ({ label: p, run: () => go(p) })),
    ...allowed.map((t) => ({
      label: t.ticket_id + " · " + t.subject,
      run: () => open(t),
    })),
    ...articles.map((a) => ({ label: a[0], run: () => kb(a) })),
    ...(portal
      ? []
      : people.map((p, i) => ({
          label: p + " · " + departments[i],
          run: () => person(i),
        }))),
    {
      label: "Toggle theme",
      run: () => {
        theme(!dark);
        close();
      },
    },
    { label: "Keyboard shortcuts", run: () => show("Keyboard shortcuts") },
  ].filter((a) =>
    a.label.toLowerCase().includes(cmd.trim().toLowerCase().replace(/^#/, "")),
  );
  useEffect(() => {
    function handle(e: KeyboardEvent) {
      const k = e.key.toLowerCase();
      if (k === "escape") {
        drop("");
        menu(false);
      }
      if (
        modal ||
        (e.target instanceof HTMLElement &&
          e.target.closest("input,textarea,select,[contenteditable]"))
      )
        return;
      if ((k === "k" && (e.ctrlKey || e.metaKey)) || k === "/") {
        e.preventDefault();
        palette();
        return;
      }
      if (e.ctrlKey || e.metaKey || e.altKey || dropdown) return;
      const list = rows;
      if (!active && !inQueue) return;
      const i = list.findIndex((t) => t.ticket_id === (selected || focus));
      if (active) return;
      if (k === "j" || k === "k") {
        e.preventDefault();
        const t =
          list[
            i < 0
              ? k === "j"
                ? 0
                : list.length - 1
              : Math.max(0, Math.min(list.length - 1, i + (k === "j" ? 1 : -1)))
          ];
        if (t) highlight(t.ticket_id);
      } else if (i >= 0) {
        if (k === "enter" && !(e.target as HTMLElement)?.closest("button,a"))
          open(list[i]);
        if (!portal && (k === "a" || k === "e"))
          modify(
            [list[i].ticket_id],
            k === "a" ? { assignee_id: 0 } : { status: "Resolved" },
          );
        if (k === "r" || (!portal && (k === "n" || k === "s"))) {
          e.preventDefault();
          shortcut.current = k;
          open(list[i]);
        }
      }
    }
    const outside = (e: PointerEvent) => {
      if (!(e.target as HTMLElement).closest(".popup")) drop("");
    };
    window.addEventListener("keydown", handle);
    document.addEventListener("pointerdown", outside);
    return () => {
      window.removeEventListener("keydown", handle);
      document.removeEventListener("pointerdown", outside);
    };
  });
  useEffect(() => {
    document
      .querySelector(".commands [aria-selected=true]")
      ?.scrollIntoView({ block: "nearest" });
  }, [index, cmd]);
  const notices = allowed
    .slice()
    .sort((a, b) => b.updated_at.localeCompare(a.updated_at))
    .slice(0, 4);
  const unread = notices.filter(
    (t) => Date.parse(t.updated_at) > readAt,
  ).length;
  const title = portal && page === "Dashboard" ? "Self-service portal" : page;
  const match = (s: string) => s.toLowerCase().includes(query.toLowerCase());
  const results = related(query);
  const nav = portal
    ? ([["Dashboard", Headphones], pages[2], pages[5]] as const)
    : pages;
  return (
    <div
      className={
        "shell " +
        (collapsed || active ? "narrow " : "") +
        (mobile ? "mobile " : "")
      }
    >
      {mobile && (
        <button
          className="shade"
          aria-label="Close navigation"
          onClick={() => menu(false)}
        />
      )}
      <aside className="rail">
        <button
          className="brand"
          aria-label="Relay home"
          onClick={() => go("Dashboard")}
        >
          <b>
            <Layers />
          </b>
          <span>Relay</span>
        </button>
        <nav>
          <small>Workspace</small>
          {nav.map(([p, I]) => (
            <button
              key={p}
              title={p}
              aria-label={p}
              aria-current={
                (page === p && !active) || (p === "Ticket Queue" && !!active)
              }
              onClick={() => go(p)}
            >
              <I />
              <span>{p === "Dashboard" && portal ? "My portal" : p}</span>
              {p === "Ticket Queue" && (
                <b>{tickets.filter((t) => !done(t)).length}</b>
              )}
            </button>
          ))}
          {!publicDemo && <a href="/assistant" title="AI assistant">
            <MessagesSquare />
            <span>AI assistant</span>
            <ArrowUpRight className="external" />
          </a>}
        </nav>
        <div className="mt-auto">
          <button
            title="Keyboard shortcuts"
            onClick={() => show("Keyboard shortcuts")}
          >
            <Keyboard />
            <span>Shortcuts</span>
          </button>
          <button
            title="Collapse sidebar"
            className="collapseBtn"
            onClick={() => collapse(!collapsed)}
          >
            <PanelLeft />
            <span>Collapse sidebar</span>
          </button>
          <div className="workspace">
            <Avatar name={name} />
            <div>
              <strong>{name}</strong>
              <small>{portal ? "End user" : "Support agent"}</small>
            </div>
          </div>
        </div>
      </aside>
      <div className="body">
        <header>
          <button
            className="menu"
            aria-label="Navigation"
            onClick={() => menu(true)}
          >
            <Menu />
          </button>
          <button
            className="global"
            aria-label="Global search"
            onClick={palette}
          >
            <Search />
            <span>Search tickets, articles{portal ? "" : " or users"}…</span>
            <kbd>Ctrl K</kbd>
          </button>
          <button
            className="primary create"
            aria-label="New Ticket"
            onClick={() => newTicket()}
          >
            <Plus />
            <span>New Ticket</span>
          </button>
          {live ? (
            <button aria-label="Refresh Jira" onClick={() => void sync()}>
              Refresh
            </button>
          ) : (
            <div className="role">
              {["Agent", "End-User"].map((r, i) => (
                <button
                  key={r}
                  aria-pressed={portal === !!i}
                  onClick={() => changeRole(!!i)}
                >
                  {r}
                </button>
              ))}
            </div>
          )}
          <button
            aria-label="Toggle theme"
            title="Toggle theme"
            onClick={() => {
              theme(!dark);
              flash(dark ? "Light mode" : "Dark mode");
            }}
          >
            {dark ? <Sun /> : <Moon />}
          </button>
          <div className="popup">
            <button
              aria-label="Notifications"
              onClick={() => drop(dropdown === "alerts" ? "" : "alerts")}
            >
              <Bell />
              {!!unread && <b>{unread}</b>}
            </button>
            {dropdown === "alerts" && (
              <div className="dropdown card">
                <div className="line">
                  <strong>Notifications</strong>
                  <button
                    onClick={() => {
                      localStorage.readAt = Date.now();
                      mark(Date.now());
                      flash("Notifications read");
                    }}
                  >
                    Mark all read
                  </button>
                </div>
                {notices.map((t) => (
                  <button key={t.ticket_id} onClick={() => open(t)}>
                    {Date.parse(t.updated_at) > readAt ? "● " : ""}
                    {t.ticket_id} · {t.subject}
                  </button>
                ))}
              </div>
            )}
          </div>
          <div className="popup">
            <button
              aria-label="Profile"
              onClick={() => drop(dropdown === "profile" ? "" : "profile")}
            >
              <Avatar name={name} />
              <ChevronDown />
            </button>
            {dropdown === "profile" && (
              <div className="dropdown card">
                <strong>{name}</strong>
                <small>
                  {portal ? "End user" : "Support agent"} ·{" "}
                  {live ? "Jira Service Management" : "Demo workspace"}
                </small>
                {live && <button onClick={signOut}>Sign out</button>}
                <button onClick={() => go("Settings")}>Settings</button>
                <button
                  onClick={() => {
                    drop("");
                    show("Keyboard shortcuts");
                  }}
                >
                  Keyboard shortcuts
                </button>
                {!publicDemo && <a href="/assistant">Authenticated AI assistant ↗</a>}
              </div>
            )}
          </div>
        </header>
        {publicDemo && (
          <div style={{ background: "var(--light)", color: "var(--ink)", textAlign: "center", fontSize: 13, padding: "6px 12px" }}>
            <strong>Public demo</strong> · Use fictional data only. Changes stay in this browser.
          </div>
        )}
        {problem && (
          <div role="alert" className="p-3">
            {problem}
            <button onClick={() => setProblem("")}>Dismiss</button>
          </div>
        )}
        {failure && (
          <p role="alert">
            Browser storage unavailable. Changes may be lost on refresh.
          </p>
        )}
        <main>
          {!loaded ? (
            <div className="p-8 grid gap-5 animate-pulse">
              {[1, 2, 3, 4].map((i) => (
                <div key={i} className="card h-28" />
              ))}
            </div>
          ) : active ? (
            <Detail
              shortcut={shortcut}
              t={active}
              queue={allowed}
              open={open}
              back={() => {
                select("");
                highlight("");
              }}
              portal={portal}
              now={now}
              update={(t, p, m) => modify([t.ticket_id], p, m)}
            />
          ) : (
            <div className="content">
              {!(portal && inQueue) && (
                <div className="line heading">
                  <h1>{title}</h1>
                  {inQueue && (
                    <div className="flex items-center gap-4">
                      <small className="live">
                        <i />
                        {live ? "Jira" : "Live demo"}
                      </small>
                      <span className="today">
                        <CalendarDays />
                        {new Date(now).toLocaleDateString("en-US", {
                          weekday: "short",
                          month: "short",
                          day: "numeric",
                          year: "numeric",
                        })}
                      </span>
                    </div>
                  )}
                </div>
              )}
              {inQueue && (
                <>
                  {portal ? (
                    <>
                      <div className="hero">
                        <small>SELF-SERVICE PORTAL</small>
                        <h1>How can we help, {name.split(" ")[0]}?</h1>
                        <div className="searchbox">
                          <Search />
                          <input
                            placeholder="Describe your issue…"
                            value={query}
                            onChange={(e) => search(e.target.value)}
                          />
                        </div>
                        {query && (
                          <div className="suggest">
                            {results.map((a) => (
                              <button key={a[0]} onClick={() => kb(a)}>
                                <BookOpen />
                                {a[0]}
                              </button>
                            ))}
                            {!results.length && (
                              <p>No articles found. Try a category below.</p>
                            )}
                          </div>
                        )}
                      </div>
                      <div className="quick">
                        {[Monitor, AppWindow, Wifi, KeyRound].map((I, i) => (
                          <button
                            className="card"
                            key={i}
                            onClick={() => newTicket(categories[i])}
                          >
                            <b
                              className={
                                ["blue", "violet", "green", "amber"][i]
                              }
                            >
                              <I />
                            </b>
                            {i ? categories[i] : "Hardware Issue"}
                            <ChevronRight />
                          </button>
                        ))}
                      </div>
                    </>
                  ) : (
                    page === "Dashboard" && (
                      <Metrics tickets={tickets} now={now} />
                    )
                  )}
                  <Queue
                    {...{
                      tickets: allowed,
                      rows,
                      f,
                      set: (v) => {
                        highlight("");
                        set(v);
                      },
                      open,
                      bulk: modify,
                      now,
                      portal,
                      focus,
                    }}
                  />
                </>
              )}
              {!inQueue && page !== "Settings" && (
                <>
                  <div className="searchbox">
                    <Search />
                    <input
                      placeholder={"Search " + page}
                      value={query}
                      onChange={(e) => search(e.target.value)}
                    />
                  </div>
                  <div className="directory">
                    {page === "Knowledge Base" &&
                      articles
                        .filter((a) => match(a.join(" ")))
                        .map((a) => (
                          <button
                            className="card"
                            key={a[0]}
                            onClick={() => kb(a)}
                          >
                            <BookOpen />
                            <strong>{a[0]}</strong>
                            <small>{a[1]}</small>
                          </button>
                        ))}
                    {page === "Users" &&
                      people.map(
                        (p, i) =>
                          match(p + departments[i] + cities[i]) && (
                            <button
                              className="card"
                              key={p}
                              onClick={() => person(i)}
                            >
                              <Avatar name={p} />
                              <strong>{p}</strong>
                              <small>
                                {departments[i]} · {cities[i]}
                              </small>
                            </button>
                          ),
                      )}
                    {page === "Assets" &&
                      assets
                        .filter((a) => match(a.id + a.name + a.model))
                        .map((a) => (
                          <button
                            className="card"
                            key={a.id}
                            onClick={() => person(people.indexOf(a.name))}
                          >
                            <Monitor />
                            <strong>{a.model}</strong>
                            <small>
                              {a.id} · {a.name}
                            </small>
                          </button>
                        ))}
                  </div>
                </>
              )}
              {page === "Settings" && (
                <section className="card p-6 grid gap-5">
                  <h2>Preferences</h2>
                  <label className="flex gap-3">
                    <input
                      type="checkbox"
                      checked={dark}
                      onChange={() => theme(!dark)}
                    />
                    Dark mode
                  </label>
                  {live ? (
                    <p>
                      Tickets are stored in Jira Service Management. Your
                      account determines access.
                    </p>
                  ) : (
                    <p>
                      This demo stores tickets and files in this browser. Anyone
                      using this profile can switch roles. Use fictional
                      information only.
                    </p>
                  )}
                  {!publicDemo && <a className="link" href="/assistant">
                    Open authenticated support chats ↗
                  </a>}
                  <button
                    className="outlineBtn w-fit"
                    hidden={portal || live}
                    onClick={() => show("Reset demo")}
                  >
                    Reset demo data
                  </button>
                </section>
              )}
            </div>
          )}
        </main>
      </div>
      {modal && (
        <Modal title={modal} close={close}>
          {modal === "New Ticket" && (
            <NewTicket {...{ category, portal, create, close }} />
          )}
          {modal === "Keyboard shortcuts" &&
            shortcuts
              .filter(([k]) => !portal || !["A", "N", "E", "S"].includes(k))
              .map(([k, v]) => (
                <div key={k} className="line py-2">
                  <kbd>{k}</kbd>
                  {v}
                </div>
              ))}
          {modal === "Article" && (
            <div className="grid gap-4">
              <h2>{article[0]}</h2>
              <p>{article[2]}</p>
              <button
                className="primary w-fit"
                onClick={() => newTicket(article[1])}
              >
                Still need help? New Ticket
              </button>
            </div>
          )}
          {modal === "User profile" && !portal && (
            <div className="grid gap-3">
              <h2>{people[user]}</h2>
              <p>
                {departments[user]} · {cities[user]}
              </p>
              {assets
                .filter((a) => a.name === people[user])
                .map((a) => (
                  <small key={a.id}>
                    {a.id} · {a.model}
                  </small>
                ))}
              <h3>Tickets</h3>
              {tickets
                .filter((t) => t.requester_id === user)
                .map((t) => (
                  <button key={t.ticket_id} onClick={() => open(t)}>
                    {t.ticket_id} · {t.subject}
                  </button>
                ))}
            </div>
          )}
          {!live && modal === "Reset demo" && (
            <>
              <p>
                Replace all local demo tickets and attachments with sample data?
              </p>
              <button
                className="primary mt-4"
                onClick={() => {
                  setTickets(seed());
                  go("Dashboard");
                  flash("Demo reset");
                }}
              >
                Reset tickets
              </button>
            </>
          )}
          {modal === "Command palette" && (
            <>
              <input
                data-focus
                role="combobox"
                aria-label="Search commands"
                aria-controls="commands"
                aria-expanded="true"
                aria-activedescendant={"cmd" + index}
                placeholder="Search or type a command…"
                value={cmd}
                onChange={(e) => {
                  type(e.target.value);
                  point(0);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    actions[index]?.run();
                  }
                  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
                    e.preventDefault();
                    point(
                      (index +
                        (e.key === "ArrowDown" ? 1 : -1) +
                        actions.length) %
                        (actions.length || 1),
                    );
                  }
                }}
              />
              <div id="commands" role="listbox" className="commands">
                {actions.map((a, i) => (
                  <button
                    id={"cmd" + i}
                    key={i}
                    role="option"
                    aria-selected={index === i}
                    onClick={a.run}
                  >
                    {a.label}
                    <ArrowRight />
                  </button>
                ))}
                {!actions.length && (
                  <Empty>No results. Try a shorter search.</Empty>
                )}
              </div>
            </>
          )}
        </Modal>
      )}
      {toast && (
        <div className="toast" role="status">
          <CheckCircle2 />
          {toast}
        </div>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(
  <Gate>
    <App />
  </Gate>,
);
