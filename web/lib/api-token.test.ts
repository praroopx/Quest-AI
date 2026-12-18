import { jwtVerify } from "jose";
import { expect, test } from "vitest";

import { mintApiToken } from "./api-token";

test("mintApiToken signs claims the API expects", async () => {
  const secret = "s".repeat(32);
  const t = await mintApiToken({ email: "a@x.com", name: "A" }, secret);
  const { payload } = await jwtVerify(t, new TextEncoder().encode(secret), { algorithms: ["HS256"] });
  expect(payload.email).toBe("a@x.com");
  expect(payload.exp! - Math.floor(Date.now() / 1000)).toBeLessThanOrEqual(300);
});
