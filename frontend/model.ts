import sample from "./sample.json";
export const statuses = [
  "New",
  "Open",
  "In Progress",
  "Pending User",
  "Resolved",
  "Closed",
] as const;
export const priorities = ["Low", "Medium", "High", "Critical"] as const;
export const types = [
  "Incident",
  "Service Request",
  "Bug",
  "Change Request",
] as const;
export const categories = [
  "Hardware",
  "Software Access",
  "VPN & Network",
  "Password Reset",
] as const;
export const subs = [
  ["Laptop", "Monitor", "Peripheral", "Printer"],
  ["License", "Permissions", "Installation"],
  ["VPN", "Wi-Fi", "Connectivity"],
  ["Account locked", "MFA", "Credentials"],
];
export const groups = [
  "Service Desk",
  "Infrastructure",
  "Workplace IT",
  "Identity & Access",
];
export const codes = ["Fixed", "Duplicate", "Won't Fix"] as const;
export const agents = ["Alex Morgan", "Jordan Reed", "Priya Shah"];
export const people = [
  "Olivia Bennett",
  "Ethan Chen",
  "Sophia Patel",
  "Marcus Brooks",
  "Amelia Davis",
  "Noah Wilson",
];
export const departments = [
  "Finance",
  "Design",
  "Engineering",
  "Marketing",
  "Operations",
  "People",
];
export const cities = [
  "Paris",
  "London",
  "Berlin",
  "Austin",
  "Dublin",
  "Toronto",
];
export const assets = people.flatMap((name, i) =>
  ["Dell Latitude 7450", "Microsoft 365"].map((model, n) => ({
    name,
    model,
    id: (n ? "SW-" : "LT-") + (8010 + i),
  })),
);
export const articles = [
  [
    "Troubleshoot a VPN connection",
    "VPN & Network",
    "Check that your internet connection works without the VPN. Reconnect using your work profile. If the connection drops again, record the error and time, then include them in your ticket.",
  ],
  [
    "Request software access or a license",
    "Software Access",
    "Choose Software Access and enter the product name. Include the project, access level and duration so the team can route the approval.",
  ],
  [
    "Reset your password and unlock your account",
    "Password Reset",
    "Use the password reset link on your company sign-in page and verify your identity with your registered device. Never send a password or verification code in a ticket.",
  ],
  [
    "Fix a flickering laptop screen",
    "Hardware",
    "Disconnect the dock and check the built-in display. Reconnect one monitor at a time. Include the laptop serial number and affected display in your report.",
  ],
  [
    "Reconnect an offline printer",
    "Hardware",
    "Check power and connectivity. Open your printer queue and resume paused jobs. Report the printer location if it remains offline.",
  ],
  [
    "Set up multi-factor authentication on a new phone",
    "Password Reset",
    "Open security settings from a signed-in device, add the new authenticator and verify it before removing the old one. Contact support if you lost your device.",
  ],
];
export type Attachment = {
  id: string;
  url: string;
  filename: string;
  mime_type: string;
};
export type Entry = {
  kind: "Public Reply" | "Internal Note" | "System";
  author: string;
  at: string;
  text: string;
  files?: Attachment[];
};
export type Ticket = {
  ticket_id: string;
  link?: string;
  subject: string;
  description: string;
  type: (typeof types)[number];
  category: (typeof categories)[number];
  subcategory: string;
  tags: string[];
  status: (typeof statuses)[number];
  priority: (typeof priorities)[number];
  requester_id: number;
  assignee_id: number | null;
  assigned_group: string;
  created_at: string;
  updated_at: string;
  sla_due_at: string;
  first_response_at: string | null;
  attachments: Attachment[];
  asset_id: string | null;
  resolution_code: (typeof codes)[number] | null;
  csat_score: number | null;
  events: Entry[];
  software?: string;
};
export const iso = (minutes = 0) =>
  new Date(Date.now() + minutes * 60000).toISOString();
export const date = (s: string) =>
  new Date(s).toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
export const done = (t: Ticket) => ["Resolved", "Closed"].includes(t.status);
export function seed(): Ticket[] {
  return (
    sample as [
      string,
      string,
      string,
      number,
      number,
      number,
      number,
      number | null,
      number,
    ][]
  ).map(
    (
      [
        ticket_id,
        subject,
        description,
        requester_id,
        c,
        p,
        s,
        assignee_id,
        due,
      ],
      i,
    ) => {
      const start = -50 - i * 47,
        events: Entry[] = [];
      if (assignee_id !== null)
        events.push({
          kind: "System",
          author: "System",
          at: iso(start + 3),
          text: "Assigned to " + agents[assignee_id],
        });
      const replied = s >= 2 && assignee_id !== null;
      if (replied)
        events.push({
          kind: "Public Reply",
          author: agents[assignee_id!],
          at: iso(start + 8 + (i % 6) * 4),
          text:
            s >= 4
              ? "The issue has been fixed. Please confirm everything is working."
              : i === 0
                ? "Hi Olivia, I’m checking the VPN logs. Does this also happen when you connect using a mobile hotspot?"
                : "Could you share the time this last happened and any error message you saw?",
        });
      if (!i)
        events.push({
          kind: "Internal Note",
          author: agents[0],
          at: iso(-18),
          text: "Gateway logs show a session timeout. Check the client version before escalating to Infrastructure.",
        });
      return {
        ticket_id,
        subject,
        description,
        requester_id,
        category: categories[c],
        subcategory: subs[c][0],
        tags: [["device", "access", "network", "identity"][c]],
        priority: priorities[p],
        status: statuses[s],
        type: ticket_id.startsWith("REQ") ? "Service Request" : "Incident",
        assignee_id,
        assigned_group: groups[assignee_id ?? 0],
        created_at: iso(start),
        updated_at: events.at(-1)?.at ?? iso(start),
        sla_due_at: iso(due),
        first_response_at: replied ? events[1].at : null,
        attachments: [],
        asset_id: assets[requester_id * 2 + Number(c === 1)].id,
        resolution_code: s >= 4 ? "Fixed" : null,
        csat_score: s >= 4 && i !== 8 ? (i === 14 ? 4 : 5) : null,
        events,
      };
    },
  );
}
export function sla(t: Ticket, now: number) {
  if (!t.sla_due_at) return ["neutral", "No SLA"];
  const min = Math.ceil((Date.parse(t.sla_due_at) - now) / 60000),
    n = Math.abs(min);
  return done(t)
    ? ["neutral", "Complete"]
    : [
        min <= 0 ? "red" : min <= 60 ? "amber" : "green",
        (n >= 60 ? Math.floor(n / 60) + "h " : "") +
          (n % 60) +
          "m" +
          (min <= 0 ? " overdue" : ""),
      ];
}
const demoDb = () =>
  new Promise<IDBDatabase>((resolve, reject) => {
    const req = indexedDB.open("relay-demo", 1);
    req.onupgradeneeded = () => req.result.createObjectStore("desk");
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
export async function storage(tickets?: Ticket[]) {
  const connection = await demoDb();
  return new Promise<Ticket[] | undefined>((resolve, reject) => {
    const tx = connection.transaction(
      "desk",
      tickets ? "readwrite" : "readonly",
    );
    const store = tx.objectStore("desk");
    const req = tickets ? store.put(tickets, "tickets") : store.get("tickets");
    tx.oncomplete = () => {
      connection.close();
      resolve(tickets ? undefined : (req.result as Ticket[]));
    };
    tx.onabort = () => reject(tx.error);
  });
}
