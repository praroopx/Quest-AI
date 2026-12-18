import Link from "next/link";

import { auth, signIn } from "@/auth";

export default async function Home() {
  const session = await auth();
  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col justify-center gap-6 px-6">
      <h1 className="text-4xl font-bold">Quest-AI</h1>
      <p className="text-lg opacity-80">
        Describe an automation in plain English. AI builds it, runs it, and shows every step live.
      </p>
      {session ? (
        <Link href="/workflows" className="w-fit rounded bg-foreground px-4 py-2 text-background">
          Go to your workflows
        </Link>
      ) : (
        <form action={async () => { "use server"; await signIn("github", { redirectTo: "/workflows" }); }}>
          <button className="rounded bg-foreground px-4 py-2 text-background">Sign in with GitHub</button>
        </form>
      )}
    </main>
  );
}
