
"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { API_URL as API_BASE_URL } from "@/api";
import { API_URL } from "@/api";

export default function Home() {
  const [role, setRole] = useState("student");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  const router = useRouter();

  async function handleLogin(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();

    setMessage("");
    setLoading(true);

    try {
      const response = await fetch(`${API_BASE_URL}/auth/login`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          email,
          password,
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Login failed");
      }

      if (!data.access_token) {
        throw new Error("Login response did not contain an access token.");
      }

      localStorage.setItem("access_token", data.access_token);

      const userResponse = await fetch(`${API_BASE_URL}/auth/me`, {
        method: "GET",
        headers: {
          Authorization: `Bearer ${data.access_token}`,
        },
      });

      const user = await userResponse.json();

      if (!userResponse.ok) {
        localStorage.removeItem("access_token");
        throw new Error(user.detail || "Unable to get user details");
      }

      if (user.role !== role) {
        localStorage.removeItem("access_token");
        localStorage.removeItem("user");

        throw new Error(
          `Your account is registered as ${user.role}. Please select the correct role.`
        );
      }

      localStorage.setItem("user", JSON.stringify(user));

      if (user.role === "student") {
        router.push("/student/dashboard");
      } else if (user.role === "examiner") {
        router.push("/examiner/dashboard");
      } else if (user.role === "admin") {
        router.push("/admin/dashboard");
      } else {
        throw new Error("Invalid user role");
      }
    } catch (error) {
      console.error("Login error:", error);

      if (error instanceof TypeError) {
        setMessage(
          "Cannot connect to the backend. Check that FastAPI is running and CORS is configured correctly."
        );
      } else if (error instanceof Error) {
        setMessage(error.message);
      } else {
        setMessage("Unable to connect to the server.");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-950 p-6">
      <div className="flex w-full max-w-5xl flex-col overflow-hidden rounded-3xl bg-white shadow-2xl md:flex-row">

        <div className="flex flex-col justify-between bg-indigo-700 p-12 text-white md:w-1/2">
          <div>
            <h1 className="text-3xl font-bold">ExamAI</h1>
            <p className="mt-2 text-indigo-200">
              Intelligent Examination Platform
            </p>
          </div>

          <div className="my-12">
            <h2 className="text-4xl font-bold leading-tight">
              Smarter Exams.
              <br />
              Fairer Results.
            </h2>

            <p className="mt-5 leading-7 text-indigo-100">
              Experience secure online examinations with
              intelligent monitoring and performance analysis.
            </p>
          </div>

          <p className="text-sm text-indigo-200">
            AI Powered Examination System
          </p>
        </div>

        <div className="w-full p-8 sm:p-12 md:w-1/2">
          <h2 className="text-3xl font-bold text-slate-800">
            Welcome Back!
          </h2>

          <p className="mt-2 text-slate-500">
            Sign in to access your account.
          </p>

          <form onSubmit={handleLogin} className="mt-8 space-y-5">

            <div>
              <label className="mb-2 block text-sm font-semibold text-slate-700">
                Select Your Role
              </label>

              <select
                value={role}
                onChange={(e) => setRole(e.target.value)}
                className="w-full rounded-xl border border-slate-300 p-3 text-slate-700 outline-none focus:border-indigo-600"
              >
                <option value="student">Student</option>
                <option value="examiner">Examiner</option>
                <option value="admin">Admin</option>
              </select>
            </div>

            <div>
              <label className="mb-2 block text-sm font-semibold text-slate-700">
                Email Address
              </label>

              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="Enter your email"
                className="w-full rounded-xl border border-slate-300 p-3 text-slate-700 outline-none focus:border-indigo-600"
              />
            </div>

            <div>
              <label className="mb-2 block text-sm font-semibold text-slate-700">
                Password
              </label>

              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
                className="w-full rounded-xl border border-slate-300 p-3 text-slate-700 outline-none focus:border-indigo-600"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-xl bg-indigo-700 py-3 font-semibold text-white transition hover:bg-indigo-800 disabled:opacity-60"
            >
              {loading ? "Signing In..." : "Sign In"}
            </button>

            {message && (
              <p className="rounded-lg bg-red-50 p-3 text-center text-sm text-red-700">
                {message}
              </p>
            )}
          </form>

          <p className="mt-8 text-center text-xs text-slate-400">
            Secure Examination Portal
          </p>
        </div>
      </div>
    </main>
  );
}
