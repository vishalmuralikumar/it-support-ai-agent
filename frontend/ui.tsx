import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  Clock3,
  X,
  UploadCloud,
  Paperclip,
  FileText,
  Inbox,
  Check,
  Star,
} from "lucide-react";
import {
  type Ticket,
  type Attachment,
  people,
  priorities,
  statuses,
  sla,
  articles,
  iso,
  categories,
  types,
  subs,
  assets,
  groups,
} from "./model";
export function Modal({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    el.querySelector<HTMLElement>("[data-focus]")?.focus();
    return () => el.close();
  }, []);
  return (
    <dialog
      aria-label={title}
      ref={ref}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="p-6">
        <div className="line mb-5">
          <h2>{title}</h2>
          <button aria-label="Close" onClick={close}>
            <X />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
export function Avatar({ name }: { name: string }) {
  return (
    <span
      className={
        "avatar " +
        (["violet", "blue", "pink", "amber", "green", "indigo"][
          people.indexOf(name)
        ] || "indigo")
      }
    >
      {name
        .split(" ")
        .map((n) => n[0])
        .join("")}
    </span>
  );
}
export function Status({ t }: { t: Ticket }) {
  return (
    <span
      className={
        "pill " +
        ["violet", "blue", "indigo", "amber", "green", "neutral"][
          statuses.indexOf(t.status)
        ]
      }
    >
      <i />
      {t.status}
    </span>
  );
}
export function Priority({ t }: { t: Ticket }) {
  const p = priorities.indexOf(t.priority);
  if (p < 0) return <small>{t.priority || "Not available"}</small>;
  return (
    <span className="flex items-center gap-2">
      <span className={"bars " + ["muted", "orange", "coral", "danger"][p]}>
        {[0, 1, 2, 3].map((i) => (
          <i
            key={i}
            style={{ height: 5 + i * 3, opacity: i <= p ? 1 : 0.18 }}
          />
        ))}
      </span>
      {t.priority}
    </span>
  );
}
export function SLA({ t, now }: { t: Ticket; now: number }) {
  const [color, value] = sla(t, now);
  return (
    <span
      title={
        color === "red"
          ? "Breached"
          : color === "amber"
            ? "At risk"
            : color === "green"
              ? "On track"
              : "Complete"
      }
      className={"sla " + color}
    >
      {color === "neutral" ? <Check /> : <Clock3 />}
      {value}
    </span>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="empty">
      <Inbox />
      {children}
    </div>
  );
}
export function Options({ values }: { values: readonly string[] }) {
  return values.map((x) => <option key={x}>{x}</option>);
}
export function Stars({ t, rate }: { t: Ticket; rate: (n: number) => void }) {
  return (
    <div className="flex items-center gap-1">
      <span className="mr-2">
        {t.csat_score ? "Your rating" : "Rate support"}
      </span>
      {[1, 2, 3, 4, 5].map((n) => (
        <button
          type="button"
          className="star"
          key={n}
          aria-label={n + " stars"}
          aria-pressed={n === t.csat_score}
          onClick={() => rate(n)}
        >
          <Star fill={n <= (t.csat_score || 0) ? "currentColor" : "none"} />
        </button>
      ))}
    </div>
  );
}
export function Files({
  files,
  remove,
}: {
  files: Attachment[];
  remove?: (id: string) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2">
      {files.map((f) => (
        <div className="chip" key={f.id}>
          {/^image\/(png|jpeg|webp|gif)$/.test(f.mime_type) ? (
            <img className="size-8 object-cover rounded" alt="" src={f.url} />
          ) : (
            <FileText />
          )}
          <a className="truncate" download={f.filename} href={f.url}>
            {f.filename}
          </a>
          {remove && (
            <button
              type="button"
              aria-label={"Remove " + f.filename}
              onClick={() => remove(f.id)}
            >
              <X />
            </button>
          )}
        </div>
      ))}
    </div>
  );
}
export function Upload({
  files,
  change,
  compact = false,
  pending,
}: {
  pending: (reading: boolean) => void;
  files: Attachment[];
  change: (a: Attachment[]) => void;
  compact?: boolean;
}) {
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function add(list: FileList | null) {
    if (!list?.length || busy) return;
    setError("");
    if (
      list.length + files.length > 5 ||
      Array.from(list).some((f) => f.size > 5 * 1024 * 1024)
    )
      return setError("Choose up to five files, each under 5 MB.");
    setBusy(true);
    pending(true);
    try {
      const items = await Promise.all(
        Array.from(list).map(
          (f) =>
            new Promise<Attachment>((resolve, reject) => {
              const reader = new FileReader();
              reader.onload = () =>
                resolve({
                  id: crypto.randomUUID(),
                  filename: f.name,
                  mime_type: f.type,
                  url: String(reader.result),
                });
              reader.onerror = reject;
              reader.readAsDataURL(f);
            }),
        ),
      );
      change([...files, ...items]);
    } catch {
      setError("Could not read the file. Try another one.");
    } finally {
      setBusy(false);
      pending(false);
    }
  }
  return (
    <div
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        add(e.dataTransfer.files);
      }}
    >
      <label className={compact ? "attach" : "drop"} title="Attach files">
        <input
          type="file"
          aria-label="Attach files"
          className="sr-only"
          multiple
          disabled={busy}
          onChange={(e) => {
            add(e.target.files);
            e.target.value = "";
          }}
        />
        {compact ? (
          <Paperclip />
        ) : (
          <>
            <UploadCloud />
            Drop files here or browse · 5 MB per file
          </>
        )}
      </label>
      {busy && <span>Reading files…</span>}
      {error && <p role="alert">{error}</p>}
      <Files
        files={files}
        remove={
          busy ? undefined : (id) => change(files.filter((f) => f.id !== id))
        }
      />
    </div>
  );
}
export const related = (q: string) =>
  articles.filter((a) =>
    q
      .toLowerCase()
      .split(/\s+/)
      .some((w) => w.length > 1 && a.join(" ").toLowerCase().includes(w)),
  );
const extra: Record<string, { key: string; label: string }> = {
  Hardware: { key: "asset_id", label: "Asset ID / laptop serial number" },
  "Software Access": { key: "software", label: "Software name" },
};
export function NewTicket({
  category,
  create,
  portal,
  close,
}: {
  category: string;
  create: (t: Ticket) => void;
  portal: boolean;
  close: () => void;
}) {
  const [cat, setCat] = useState(
      categories.find((c) => c === category) || categories[0],
    ),
    [files, change] = useState<Attachment[]>([]),
    [requester, setRequester] = useState(0),
    [errors, validate] = useState<Record<string, string>>({});
  const [reading, pending] = useState(false);
  const field = extra[cat];
  const schema = [
    { key: "subject", label: "Subject" },
    ...(field ? [field] : []),
    { key: "description", label: "Description" },
  ];
  const c = categories.indexOf(cat);
  return (
    <form
      className="grid gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (reading) return;
        const form = e.currentTarget,
          data = Object.fromEntries(new FormData(form)) as Record<
            string,
            string
          >;
        const invalid = Object.fromEntries(
          schema
            .filter((f) => !data[f.key]?.trim())
            .map((f) => [f.key, "Enter " + f.label.toLowerCase() + "."]),
        );
        validate(invalid);
        if (Object.keys(invalid).length) {
          form
            .querySelector<HTMLElement>(
              "[name=" + Object.keys(invalid)[0] + "]",
            )
            ?.focus();
          return;
        }
        const now = iso(),
          priority = priorities.find((p) => p === data.priority)!,
          type = types.find((t) => t === data.type)!;
        create({
          ticket_id: "",
          subject: data.subject.trim(),
          description: data.description.trim(),
          type,
          category: cat,
          subcategory: data.subcategory,
          tags: [],
          status: "New",
          priority,
          requester_id: requester,
          assignee_id: null,
          assigned_group: groups[[2, 3, 1, 3][c]],
          created_at: now,
          updated_at: now,
          sla_due_at: iso([1440, 480, 120, 60][priorities.indexOf(priority)]),
          first_response_at: null,
          attachments: files,
          asset_id: data.asset_id?.trim() || null,
          software: data.software?.trim(),
          resolution_code: null,
          csat_score: null,
          events: [],
        });
      }}
    >
      {!portal && (
        <label>
          Requester
          <select
            value={requester}
            onChange={(e) => setRequester(+e.target.value)}
          >
            {people.map((p, i) => (
              <option key={p} value={i}>
                {p}
              </option>
            ))}
          </select>
        </label>
      )}
      <div className="grid sm:grid-cols-2 gap-3">
        <label>
          Category
          <select
            value={cat}
            onChange={(e) => setCat(categories[e.target.selectedIndex])}
          >
            <Options values={categories} />
          </select>
        </label>
        <label>
          Subcategory
          <select name="subcategory" key={cat}>
            <Options values={subs[c]} />
          </select>
        </label>
        <label>
          Type
          <select
            name="type"
            key={c}
            defaultValue={c % 2 ? types[1] : types[0]}
          >
            <Options values={types} />
          </select>
        </label>
        <label>
          Priority
          <select name="priority" defaultValue="Medium">
            <Options values={priorities} />
          </select>
        </label>
      </div>
      {schema.map((f) => (
        <label key={f.key}>
          {f.label}
          {f.key === "description" ? (
            <textarea rows={4} maxLength={5000} name={f.key} />
          ) : (
            <input
              data-focus={f.key === "subject" ? true : undefined}
              name={f.key}
              maxLength={150}
              list={f.key === "asset_id" ? "hardware" : undefined}
            />
          )}
          {errors[f.key] && <span role="alert">{errors[f.key]}</span>}
        </label>
      ))}
      <datalist id="hardware">
        {assets
          .filter((a) => a.name === people[requester] && a.id.startsWith("LT"))
          .map((a) => (
            <option key={a.id} value={a.id}>
              {a.model}
            </option>
          ))}
      </datalist>
      <Upload pending={pending} files={files} change={change} />
      <div className="flex justify-end gap-3">
        <button type="button" onClick={close}>
          Cancel
        </button>
        <button className="primary" disabled={reading}>
          Create ticket
        </button>
      </div>
    </form>
  );
}
