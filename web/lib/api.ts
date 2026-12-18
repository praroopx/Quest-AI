import { auth } from "@/auth";
import { mintApiToken } from "@/lib/api-token";

/** Server-side only: calls the FastAPI backend as the signed-in user. */
export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const session = await auth();
  if (!session?.user?.email) throw new Error("Not signed in");
  const token = await mintApiToken(
    { email: session.user.email, name: session.user.name },
    process.env.API_JWT_SECRET!,
  );
  return fetch(`${process.env.API_URL}${path}`, {
    ...init,
    cache: "no-store",
    headers: { ...init.headers, Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
  });
}

/** FastAPI puts errors in `detail`, either a string or a list of strings. */
export async function errorMessage(res: Response): Promise<string> {
  const body = await res.json().catch(() => ({}));
  const d = body.detail;
  if (Array.isArray(d)) return d.map((e) => (typeof e === "string" ? e : e.msg)).join("\n");
  return typeof d === "string" ? d : `Request failed (${res.status})`;
}
