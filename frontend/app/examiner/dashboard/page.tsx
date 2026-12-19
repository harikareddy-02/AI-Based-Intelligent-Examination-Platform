

"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

export default function ExaminerDashboard() {
  const router = useRouter();
  const [user, setUser] = useState<any>(null);

  useEffect(() => {
    const token = localStorage.getItem("access_token");
    const storedUser = localStorage.getItem("user");

    if (!token || !storedUser) {
      router.push("/");
      return;
    }

    const parsedUser = JSON.parse(storedUser);

    if (parsedUser.role !== "examiner" && parsedUser.role !== "admin") {
      router.push("/");
      return;
    }

    setUser(parsedUser);
  }, [router]);

  function logout() {
    localStorage.removeItem("access_token");
    localStorage.removeItem("user");
    router.push("/");
  }

  if (!user) {
    return <div className="p-10">Loading dashboard...</div>;
  }

  return (
    <main className="min-h-screen bg-slate-100 p-6">
      <header className="flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-indigo-700 p-6 text-white">
        <div>
          <h1 className="text-3xl font-bold">Examiner Portal</h1>
          <p className="mt-2 text-indigo-100">
            AI Intelligent Examination Platform
          </p>
        </div>

        <button
          onClick={logout}
          className="rounded-lg bg-white px-5 py-2 font-semibold text-indigo-700 hover:bg-indigo-100"
        >
          Logout
        </button>
      </header>

      <section className="mt-8">
        <h2 className="text-2xl font-bold text-slate-800">
          Welcome, {user.full_name}
        </h2>

        <p className="mt-2 text-slate-600">
          Manage submitted examinations and evaluate student answers.
        </p>
      </section>

      <section className="mt-8 grid gap-6 md:grid-cols-2">
        <div className="rounded-2xl bg-white p-6 shadow">
          <div className="text-3xl">📝</div>
          <h3 className="mt-4 text-xl font-bold text-slate-800">
            Manual Grading
          </h3>

          <p className="mt-2 text-slate-600">
            Review subjective answers, view uploaded images, award marks
            and provide feedback.
          </p>

          <button
            onClick={() => router.push("/examiner/grading")}
            className="mt-6 rounded-lg bg-indigo-700 px-5 py-3 font-semibold text-white hover:bg-indigo-800"
          >
            Open Grading Portal
          </button>
        </div>
      </section>
    </main>
  );
}
