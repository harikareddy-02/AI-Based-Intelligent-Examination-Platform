"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { API_URL as API_BASE_URL } from "@/api";

type Question = {
  id: number;
  question_text: string;
  question_type: string;
  subject?: string | null;
  difficulty?: string | null;
  marks: number;
};

type Exam = {
  id: number;
  title: string;
  description?: string | null;
  duration_minutes: number;
  created_by: number;
};

export default function AdminDashboard() {
  const router = useRouter();

  const [user, setUser] = useState<any>(null);
  const [questions, setQuestions] = useState<Question[]>([]);
  const [exams, setExams] = useState<Exam[]>([]);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [subject, setSubject] = useState("Python");
  const [duration, setDuration] = useState("30");

  const [randomizationMode, setRandomizationMode] = useState("per_student");
  const [negativeMarking, setNegativeMarking] = useState(true);
  const [webcamMonitoring, setWebcamMonitoring] = useState(true);
  const [gazeTracking, setGazeTracking] = useState(false);
  const [gazeThreshold, setGazeThreshold] = useState("0.7");
  const [maxTabSwitchWarnings, setMaxTabSwitchWarnings] = useState("3");

  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function loadDashboardData(token: string) {
    const headers = {
      Authorization: `Bearer ${token}`,
    };

    const [questionResponse, examResponse] = await Promise.all([
      fetch(`${API_BASE_URL}/questions/`, { headers }),
      fetch(`${API_BASE_URL}/exams/`, { headers }),
    ]);

    if (!questionResponse.ok) {
      throw new Error("Unable to load the question bank.");
    }

    if (!examResponse.ok) {
      throw new Error("Unable to load existing examinations.");
    }

    const questionData = await questionResponse.json();
    const examData = await examResponse.json();

    setQuestions(questionData);
    setExams(examData);
  }

  useEffect(() => {
    const token = localStorage.getItem("access_token");
    const savedUser = localStorage.getItem("user");

    if (!token || !savedUser) {
      router.replace("/");
      return;
    }

    try {
      const parsedUser = JSON.parse(savedUser);

      if (parsedUser.role !== "admin") {
        router.replace("/");
        return;
      }

      setUser(parsedUser);

      loadDashboardData(token).catch((err) => {
        setError(err instanceof Error ? err.message : "Unable to load dashboard.");
      }).finally(() => {
        setLoading(false);
      });
    } catch {
      localStorage.removeItem("user");
      router.replace("/");
    }
  }, [router]);

  function logout() {
    localStorage.removeItem("access_token");
    localStorage.removeItem("user");
    sessionStorage.clear();
    router.replace("/");
  }

  function toggleQuestion(id: number) {
    setSelectedIds((previous) =>
      previous.includes(id)
        ? previous.filter((item) => item !== id)
        : [...previous, id]
    );
  }

  async function createExam(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();

    setMessage("");
    setError("");

    if (selectedIds.length === 0) {
      setError("Please select at least one question.");
      return;
    }

    if (gazeTracking && !webcamMonitoring) {
      setError("Gaze tracking requires webcam monitoring.");
      return;
    }

    const token = localStorage.getItem("access_token");

    if (!token) {
      setError("Your login session has expired. Please log in again.");
      router.replace("/");
      return;
    }

    setCreating(true);

    try {
        const payload = {
        title,
        description: description || null,
        subject: subject || null,
        duration_minutes: Number(duration),
        question_ids: selectedIds,
        difficulty_distribution: {},
        question_type_distribution: {},
        randomization_mode: randomizationMode,
        negative_marking_enabled: negativeMarking,
        webcam_monitoring_enabled: webcamMonitoring,
        gaze_tracking_enabled: gazeTracking,
        gaze_sensitivity_threshold: Number(gazeThreshold),
        max_tab_switch_warnings: Number(maxTabSwitchWarnings),
      };

      const response = await fetch(`${API_BASE_URL}/exams/`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(payload),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          typeof data.detail === "string"
            ? data.detail
            : "Exam creation failed. Please check the submitted details."
        );
      }

      setMessage(`Exam created successfully! Exam ID: ${data.id}`);

      setTitle("");
      setDescription("");
      setSelectedIds([]);

      const refreshedResponse = await fetch(`${API_BASE_URL}/exams/`, {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });

      if (refreshedResponse.ok) {
        setExams(await refreshedResponse.json());
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to create the examination."
      );
    } finally {
      setCreating(false);
    }
  }

  if (!user || loading) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        Loading Admin Dashboard...
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-slate-100">
      <header className="flex flex-wrap items-center justify-between gap-4 bg-indigo-800 p-6 text-white">
        <h1 className="text-2xl font-bold">ExamAI Admin Portal</h1>
        <button
          onClick={logout}
          className="rounded-lg bg-white px-5 py-2 font-semibold text-indigo-800"
        >
          Logout
        </button>
      </header>

      <section className="mx-auto max-w-6xl space-y-8 p-6 md:p-8">
        <div>
          <h2 className="text-3xl font-bold text-slate-800">
            Welcome, {user.full_name || "Administrator"}
          </h2>
          <p className="mt-2 text-slate-600">
            Manage examinations and monitor platform activities.
          </p>
        </div>

        {error && (
          <div className="rounded-lg bg-red-100 p-4 text-red-800">
            {error}
          </div>
        )}

        {message && (
          <div className="rounded-lg bg-green-100 p-4 font-semibold text-green-800">
            {message}
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-3">
          <div className="rounded-xl bg-white p-5 shadow">
            <p className="text-sm text-slate-500">Available Questions</p>
            <p className="mt-2 text-3xl font-bold text-indigo-800">
              {questions.length}
            </p>
          </div>

          <div className="rounded-xl bg-white p-5 shadow">
            <p className="text-sm text-slate-500">Existing Exams</p>
            <p className="mt-2 text-3xl font-bold text-indigo-800">
              {exams.length}
            </p>
          </div>

          <div className="rounded-xl bg-white p-5 shadow">
            <p className="text-sm text-slate-500">Selected Questions</p>
            <p className="mt-2 text-3xl font-bold text-indigo-800">
              {selectedIds.length}
            </p>
          </div>
        </div>

        <form onSubmit={createExam} className="space-y-8">
          <section className="rounded-xl bg-white p-6 shadow">
            <h3 className="text-xl font-bold text-slate-800">
              Create New Examination
            </h3>

            <div className="mt-5 grid gap-5 md:grid-cols-2">
              <div>
                <label className="mb-2 block font-semibold text-slate-700">
                  Exam Title
                </label>
                <input
                  required
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Enter exam title"
                  className="w-full rounded-lg border border-slate-300 p-3 text-slate-800"
                />
              </div>

              <div>
                <label className="mb-2 block font-semibold text-slate-700">
                  Subject
                </label>
                <input
                  value={subject}
                  onChange={(e) => setSubject(e.target.value)}
                  placeholder="Python"
                  className="w-full rounded-lg border border-slate-300 p-3 text-slate-800"
                />
              </div>

              <div>
                <label className="mb-2 block font-semibold text-slate-700">
                  Duration (minutes)
                </label>
                <input
                  type="number"
                  min="1"
                  required
                  value={duration}
                  onChange={(e) => setDuration(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 p-3 text-slate-800"
                />
              </div>

              <div>
                <label className="mb-2 block font-semibold text-slate-700">
                  Randomization
                </label>
                <select
                  value={randomizationMode}
                  onChange={(e) => setRandomizationMode(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 p-3 text-slate-800"
                >
                  <option value="per_student">Different order per student</option>
                  <option value="none">No randomization</option>
                </select>
              </div>

              <div className="md:col-span-2">
                <label className="mb-2 block font-semibold text-slate-700">
                  Description
                </label>
                <textarea
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  rows={3}
                  placeholder="Enter exam description"
                  className="w-full rounded-lg border border-slate-300 p-3 text-slate-800"
                />
              </div>
            </div>
          </section>

          <section className="rounded-xl bg-white p-6 shadow">
            <h3 className="text-xl font-bold text-slate-800">
              Select Questions
            </h3>

            <p className="mt-2 text-sm text-slate-600">
              Select the questions to include in this examination.
            </p>

            {questions.length === 0 ? (
              <p className="mt-5 rounded-lg bg-yellow-50 p-4 text-yellow-800">
                No active questions were found in the question bank.
              </p>
            ) : (
              <div className="mt-5 space-y-3">
                {questions.map((question) => (
                  <label
                    key={question.id}
                    className="flex cursor-pointer items-start gap-3 rounded-lg border border-slate-200 p-4 hover:bg-slate-50"
                  >
                    <input
                      type="checkbox"
                      checked={selectedIds.includes(question.id)}
                      onChange={() => toggleQuestion(question.id)}
                      className="mt-1 h-4 w-4"
                    />

                    <span className="min-w-0 flex-1">
                      <span className="block font-semibold text-slate-800">
                        Question {question.id}: {question.question_text}
                      </span>
                      <span className="mt-1 block text-sm text-slate-500">
                        {question.question_type} | {question.subject || "No subject"} | {question.difficulty || "No difficulty"} | {question.marks} marks
                      </span>
                    </span>
                  </label>
                ))}
              </div>
            )}

            <p className="mt-4 font-semibold text-indigo-800">
              Selected: {selectedIds.length} question(s)
            </p>
          </section>

          <section className="rounded-xl bg-white p-6 shadow">
            <h3 className="text-xl font-bold text-slate-800">
              Examination Settings
            </h3>

            <div className="mt-5 space-y-4">
              <label className="flex items-center gap-3 text-slate-700">
                <input
                  type="checkbox"
                  checked={negativeMarking}
                  onChange={(e) => setNegativeMarking(e.target.checked)}
                  className="h-4 w-4"
                />
                Enable negative marking
              </label>

              <label className="flex items-center gap-3 text-slate-700">
                <input
                  type="checkbox"
                  checked={webcamMonitoring}
                  onChange={(e) => {
                    setWebcamMonitoring(e.target.checked);
                    if (!e.target.checked) setGazeTracking(false);
                  }}
                  className="h-4 w-4"
                />
                Enable webcam monitoring
              </label>

              <label className="flex items-center gap-3 text-slate-700">
                <input
                  type="checkbox"
                  checked={gazeTracking}
                  disabled={!webcamMonitoring}
                  onChange={(e) => setGazeTracking(e.target.checked)}
                  className="h-4 w-4"
                />
                Enable gaze tracking
              </label>

              <div className="grid gap-5 pt-3 md:grid-cols-2">
                <div>
                  <label className="mb-2 block font-semibold text-slate-700">
                    Gaze Sensitivity Threshold (0–1)
                  </label>
                  <input
                    type="number"
                    min="0"
                    max="1"
                    step="0.1"
                    value={gazeThreshold}
                    onChange={(e) => setGazeThreshold(e.target.value)}
                    disabled={!gazeTracking}
                    className="w-full rounded-lg border border-slate-300 p-3 text-slate-800 disabled:bg-slate-100"
                  />
                </div>

                <div>
                  <label className="mb-2 block font-semibold text-slate-700">
                    Maximum Tab-Switch Warnings
                  </label>
                  <input
                    type="number"
                    min="0"
                    value={maxTabSwitchWarnings}
                    onChange={(e) => setMaxTabSwitchWarnings(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 p-3 text-slate-800"
                  />
                </div>
              </div>
            </div>
          </section>

          <button
            type="submit"
            disabled={creating || questions.length === 0}
            className="w-full rounded-xl bg-indigo-700 px-6 py-4 text-lg font-bold text-white hover:bg-indigo-800 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {creating ? "Creating Examination..." : "Create Examination"}
          </button>
        </form>

        <section className="rounded-xl bg-white p-6 shadow">
          <h3 className="text-xl font-bold text-slate-800">
            Existing Examinations
          </h3>

          {exams.length === 0 ? (
            <p className="mt-4 text-slate-500">No examinations found.</p>
          ) : (
            <div className="mt-4 space-y-3">
              {exams.map((exam) => (
                <div
                  key={exam.id}
                  className="rounded-lg border border-slate-200 p-4"
                >
                  <p className="font-semibold text-slate-800">
                    Exam #{exam.id}: {exam.title}
                  </p>
                  <p className="mt-1 text-sm text-slate-500">
                    Duration: {exam.duration_minutes} minutes
                  </p>
                </div>
              ))}
            </div>
          )}
        </section>
      </section>
    </main>
  );
}
