export type Field =
  | "name" | "first_name" | "last_name" | "phone" | "email"
  | "date_of_birth" | "address" | "locality" | "pincode";

export const FIELD_LABELS: Record<Field, string> = {
  name: "Full name",
  first_name: "First name",
  last_name: "Last name",
  phone: "Phone",
  email: "Email",
  date_of_birth: "Birth date",
  address: "Address",
  locality: "Area or city",
  pincode: "PIN code",
};
export const FIELDS = Object.keys(FIELD_LABELS) as Field[];

export type Mapping = Partial<Record<Field, string>>;
export type Clean = Partial<Record<Field, string>>;
export type Status = "uploaded" | "queued" | "processing" | "ready" | "approved" | "failed";

export interface Import {
  id: string;
  filename: string;
  status: Status;
  headers: string[];
  suggested: Partial<Record<Field, { column: string; confidence: number }>>;
  mapping: Mapping | null;
  preview: string[][];
  error: string | null;
  report: { date_order: { day_first: boolean; certain: boolean } | null } | null;
  counts?: { rows: number; people: number; rows_with_issues: number; merges: number; reviews: number };
}
export type PairRow = Clean & { row: number };
export interface Pair {
  id: number;
  score: number;
  reasons: string[];
  first: PairRow;
  second: PairRow;
}
export interface Merge extends Pair {
  source: "automatic" | "person";
  undone: boolean;
}
export interface SourceRow {
  row: number;
  raw: Record<string, string>;
  clean: Clean;
  issues: { field: Field; message: string }[];
}
export type Person = Clean & { source_rows: number[] };
export type Answer = "same" | "different";

function explain(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((d) => (typeof d === "string" ? d : (d?.msg ?? ""))).join(". ");
  return "";
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  let reply: Response;
  try {
    reply = await fetch(`/api/imports${path}`, {
      method,
      ...(body instanceof FormData
        ? { body }
        : body !== undefined && { body: JSON.stringify(body), headers: { "Content-Type": "application/json" } }),
    });
  } catch {
    throw new Error("DataRescue can't be reached. Check that it is running, then try again.");
  }
  if (!reply.ok) {
    const problem = await reply.json().catch(() => null);
    throw new Error(explain(problem?.detail) || `The request failed (${reply.status}). Try again.`);
  }
  return reply.json();
}

const page = (limit: number, offset: number) => `limit=${limit}&offset=${offset}`;

export const api = {
  upload(file: File) {
    const form = new FormData();
    form.append("file", file);
    return call<{ id: string }>("POST", "", form);
  },
  get: (id: string) => call<Import>("GET", `/${id}`),
  start: (id: string, mapping: Mapping) => call("POST", `/${id}/start`, { mapping }),
  reviews: (id: string, limit: number) => call<Pair[]>("GET", `/${id}/reviews?${page(limit, 0)}`),
  answer: (id: string, review: number, decision: Answer) =>
    call("POST", `/${id}/reviews/${review}`, { decision }),
  takeBack: (id: string, review: number) => call("DELETE", `/${id}/reviews/${review}`),
  merges: (id: string, limit: number, offset: number) => call<Merge[]>("GET", `/${id}/merges?${page(limit, offset)}`),
  undo: (id: string, merge: number) => call("POST", `/${id}/merges/${merge}/undo`),
  issues: (id: string, limit: number, offset: number) =>
    call<SourceRow[]>("GET", `/${id}/rows?only_issues=true&${page(limit, offset)}`),
  people: (id: string, limit: number, offset: number) => call<Person[]>("GET", `/${id}/people?${page(limit, offset)}`),
  approve: (id: string) => call("POST", `/${id}/approve`),
  exportUrl: (id: string) => `/api/imports/${id}/export.csv`,
};
