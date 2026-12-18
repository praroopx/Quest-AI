import NextAuth from "next-auth";
import GitHub from "next-auth/providers/github";
import Google from "next-auth/providers/google";

// Google is optional: it is only offered when its credentials are set.
const providers = process.env.AUTH_GOOGLE_ID ? [GitHub, Google] : [GitHub];

export const { handlers, auth, signIn, signOut } = NextAuth({ providers });
