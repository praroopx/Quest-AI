import Link from "next/link";
import { redirect } from "next/navigation";

import { auth, signOut } from "@/auth";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const session = await auth();
  if (!session) redirect("/");
  return (
    <div className="mx-auto max-w-5xl px-6 py-6">
      <header className="mb-8 flex items-center justify-between">
        <Link href="/workflows" className="font-bold">Quest-AI</Link>
        <form action={async () => { "use server"; await signOut({ redirectTo: "/" }); }}>
          <button className="text-sm opacity-70 hover:opacity-100">Sign out {session.user?.email}</button>
        </form>
      </header>
      {children}
    </div>
  );
}
