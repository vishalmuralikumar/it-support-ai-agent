import { useState, useEffect, type ReactNode } from "react";
import { Layers } from "lucide-react";
import {
  type Ticket,
  type Entry,
  people,
  agents,
  cities,
  departments,
  assets,
} from "./model";

export const live = !!document.querySelector("meta[name=relay-live]");
const origin =
  document.querySelector<HTMLMetaElement>("meta[name=relay-api]")?.content ||
  "";
const key = "agent-user-token";
export function signOut() {
  sessionStorage.removeItem(key);
  location.replace("/");
}
export async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const token = sessionStorage.getItem(key);
  const response = await fetch(origin + path, {
    method,
    headers: {
      Authorization: "Bearer " + token,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(45000),
  });
  if (response.status === 401) {
    sessionStorage.removeItem(key);
    if (session) location.replace("/");
    throw Error("Sign in with a valid user token.");
  }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "The service could not confirm the change. Refresh before retrying.",
    );
  }
  return response.json();
}
type Person = {
  name: string;
  account_id: string;
  location?: string;
  department?: string;
};
type Workspace = {
  tickets: Ticket[];
  people: Person[];
  agents: Person[];
  staff: boolean;
  editable: string[];
};
export let session: Workspace;
export function editable(field: string) {
  return !live || session.editable.includes(field);
}
export async function refreshDesk() {
  const data = await api<Workspace>("/desk");
  people.splice(0, people.length, ...data.people.map((p) => p.name));
  cities.splice(0, cities.length, ...data.people.map((p) => p.location || ""));
  departments.splice(
    0,
    departments.length,
    ...data.people.map((p) => p.department || ""),
  );
  agents.splice(0, agents.length, ...data.agents.map((p) => p.name));
  assets.splice(
    0,
    assets.length,
    ...data.tickets
      .filter((t) => t.asset_id)
      .map((t) => ({
        name: people[t.requester_id],
        id: t.asset_id!,
        model: t.category,
      })),
  );
  session = data;
  return data.tickets;
}
export function Gate({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(!live);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  async function login() {
    setLoading(true);
    try {
      await refreshDesk();
      setReady(true);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    if (live && sessionStorage.getItem(key)) void login();
  }, []);
  if (ready) return children;
  return (
    <main className="grid min-h-dvh place-items-center p-5">
      <form
        className="card w-full max-w-sm p-8 grid gap-5"
        onSubmit={(e) => {
          e.preventDefault();
          const value = String(
            new FormData(e.currentTarget).get("token") || "",
          ).trim();
          if (value) {
            sessionStorage.setItem(key, value);
            void login();
          }
        }}
      >
        <div className="brand">
          <b>
            <Layers />
          </b>
        </div>
        <h1>Relay IT Support</h1>
        <label>
          User token
          <input
            name="token"
            type="password"
            autoComplete="current-password"
            required
            placeholder="usr_…"
          />
        </label>
        {error && <p role="alert">{error}</p>}
        <button disabled={loading} className="primary">
          {loading ? "Connecting…" : "Sign in"}
        </button>
        <small>
          Use the personal token issued by your service desk. Your Jira
          credentials stay on the server.
        </small>
      </form>
    </main>
  );
}
export async function submit(t: Ticket) {
  const {
    subject,
    description,
    category,
    subcategory,
    priority,
    type,
    asset_id,
    software,
    attachments,
  } = t;
  return api<{ key: string; warning?: string }>("/desk", "POST", {
    subject,
    description,
    category,
    subcategory,
    priority,
    type,
    asset_id,
    software,
    attachments,
    requester: session.people[t.requester_id].account_id,
  });
}
export async function savePatch(id: string, patch: Partial<Ticket>) {
  const path = "/desk/" + encodeURIComponent(id);
  if (patch.events) {
    const { kind, text, files } = patch.events.at(-1)!;
    return api(path + "/comments", "POST", { kind, text, files });
  }
  if (patch.csat_score)
    return api(path + "/rating", "POST", { score: patch.csat_score });
  if ("assignee_id" in patch)
    return api(path, "PATCH", {
      assignee:
        patch.assignee_id == null
          ? null
          : session.agents[patch.assignee_id].account_id,
    });
  return api(path, "PATCH", patch);
}
export function getEvents(id: string) {
  return api<Entry[]>("/desk/" + encodeURIComponent(id) + "/events");
}
