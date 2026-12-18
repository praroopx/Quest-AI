import { SignJWT } from "jose";

/** Short-lived HS256 token the FastAPI side verifies with the same API_JWT_SECRET. */
export async function mintApiToken(
  user: { email: string; name?: string | null },
  secret: string,
): Promise<string> {
  return new SignJWT({ email: user.email, name: user.name ?? null })
    .setProtectedHeader({ alg: "HS256" })
    .setExpirationTime("5m")
    .sign(new TextEncoder().encode(secret));
}
