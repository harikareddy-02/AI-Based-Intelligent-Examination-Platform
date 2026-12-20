
"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { API_URL } from "@/api";

type User = {
  id: number;
  full_name: string;
  email: string;
  role: string;
  is_active: boolean;
};

type Exam = {
  id: number;
  title: string;
  description: string | null;
  subject: string | null;
  duration_minutes: number;
  start_time: string | null;
  end_time: string | null;
  status: "available" | "upcoming" | "ended";
};

type QuestionResult = {
  question_id: number;
  question_text: string;
  question_type: string;
  maximum_marks: number;
  marks_awarded: number | null;
  answer_text: string | null;
  selected_options: string[] | null;
  feedback: string | null;
  evaluation_status: string;
};

type ExamResult = {
  result_id: number;
  session_id: number;
  exam_id: number;
  exam_title: string;
  total_marks: number;
  obtained_marks: number;
  evaluation_status: string;
  evaluated_at: string | null;
  cohort_percentile: number | null;
  cohort_size: number;
  question_results: QuestionResult[];
};

export default function StudentDashboard() {
  const router = useRouter();

  const [user, setUser] = useState<User | null>(null);
  const [exams, setExams] = useState<Exam[]>([]);
  const [results, setResults] = useState<ExamResult[]>([]);

  const [loading, setLoading] = useState(true);
  const [loadingExams, setLoadingExams] = useState(true);
  const [loadingResults, setLoadingResults] = useState(true);

  const [error, setError] = useState("");
  const [resultsError, setResultsError] = useState("");

  useEffect(() => {
    async function loadDashboard() {
      const token = localStorage.getItem("access_token");

      if (!token) {
        router.replace("/");
        return;
      }

      try {
        const userResponse = await fetch(
          `${API_URL}/auth/me`,
          {
            headers: {
              Authorization: `Bearer ${token}`,
            },
          }
        );

        if (!userResponse.ok) {
          localStorage.removeItem("access_token");
          localStorage.removeItem("user");
          router.replace("/");
          return;
        }

        const userData: User = await userResponse.json();

        if (userData.role !== "student") {
          router.replace("/");
          return;
        }

        setUser(userData);
        setLoading(false);

        try {
          const examResponse = await fetch(
            `${API_URL}/exams/available`,
            {
              headers: {
                Authorization: `Bearer ${token}`,
              },
            }
          );

          if (!examResponse.ok) {
            throw new Error("Unable to load exams.");
          }

          const examData: Exam[] = await examResponse.json();
          setExams(examData);
        } catch (err) {
          setError(
            err instanceof Error ? err.message : "Unable to load exams."
          );
        } finally {
          setLoadingExams(false);
        }

        try {
          const resultResponse = await fetch(
            `${API_URL}/results/my`,
            {
              headers: {
                Authorization: `Bearer ${token}`,
              },
            }
          );

          if (!resultResponse.ok) {
            throw new Error("Unable to load examination results.");
          }

          const resultData: ExamResult[] = await resultResponse.json();
          setResults(resultData);
        } catch (err) {
          setResultsError(
            err instanceof Error
              ? err.message
              : "Unable to load results."
          );
        } finally {
          setLoadingResults(false);
        }
      } catch (err) {
        console.error("Dashboard error:", err);
        setError(
          err instanceof Error ? err.message : "Something went wrong."
        );
        setLoading(false);
        setLoadingExams(false);
        setLoadingResults(false);
      }
    }

    loadDashboard();
  }, [router]);

  function handleLogout() {
    localStorage.removeItem("access_token");
    localStorage.removeItem("user");
    sessionStorage.clear();
    router.replace("/");
  }

  function handleStartExam(exam: Exam) {
    router.push(`/student/exam/${exam.id}`);
  }

  function getStatusStyle(status: Exam["status"]) {
    if (status === "available") {
      return "bg-green-100 text-green-700";
    }
    if (status === "upcoming") {
      return "bg-yellow-100 text-yellow-700";
    }
    return "bg-red-100 text-red-700";
  }

  function getResultStatusStyle(status: string) {
    if (status.toLowerCase() === "evaluated") {
      return "bg-green-100 text-green-700";
    }
    if (status.toLowerCase() === "pending") {
      return "bg-yellow-100 text-yellow-700";
    }
    return "bg-slate-100 text-slate-700";
  }

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-100">
        <p className="text-lg font-semibold text-indigo-700">
          Loading dashboard...
        </p>
      </main>
    );
  }

  if (!user) return null;

  return (
    <main className="min-h-screen bg-slate-100">
      <nav className="flex items-center justify-between bg-indigo-700 px-8 py-5 text-white">
        <h1 className="text-2xl font-bold">ExamAI</h1>
        <button
          onClick={handleLogout}
          className="rounded-lg bg-white px-5 py-2 font-semibold text-indigo-700 hover:bg-indigo-100"
        >
          Logout
        </button>
      </nav>

      <div className="p-8">
        <h2 className="text-3xl font-bold text-slate-800">
          Welcome, {user.full_name}!
        </h2>

        <p className="mt-2 text-slate-500">
          Welcome to your Student Dashboard.
        </p>

        {/* Available Exams */}
        <section className="mt-10">
          <h2 className="text-2xl font-bold text-slate-800">
            Available Exams
          </h2>

          <p className="mt-2 text-slate-500">
            View examinations created by your examiner.
          </p>

          {loadingExams ? (
            <p className="mt-6 text-indigo-700">Loading exams...</p>
          ) : error ? (
            <p className="mt-6 text-red-600">{error}</p>
          ) : exams.length === 0 ? (
            <p className="mt-6 text-slate-500">
              No exams are currently available.
            </p>
          ) : (
            <div className="mt-6 grid gap-6 md:grid-cols-2 lg:grid-cols-3">
              {exams.map((exam) => (
                <div
                  key={exam.id}
                  className="rounded-2xl bg-white p-6 shadow transition hover:shadow-lg"
                >
                  <div className="flex items-start justify-between gap-3">
                    <h3 className="text-lg font-bold text-indigo-700">
                      {exam.title}
                    </h3>

                    <span
                      className={`shrink-0 rounded-full px-3 py-1 text-xs font-semibold ${getStatusStyle(exam.status)}`}
                    >
                      {exam.status.toUpperCase()}
                    </span>
                  </div>

                  <p className="mt-3 text-sm text-slate-500">
                    {exam.description || "No description provided."}
                  </p>

                  <div className="mt-5 space-y-2 text-sm text-slate-700">
                    <p>
                      <strong>Subject:</strong>{" "}
                      {exam.subject || "Not specified"}
                    </p>
                    <p>
                      <strong>Duration:</strong>{" "}
                      {exam.duration_minutes} minutes
                    </p>
                    <p>
                      <strong>Exam ID:</strong> {exam.id}
                    </p>
                  </div>

                  <button
                    onClick={() => handleStartExam(exam)}
                    disabled={exam.status !== "available"}
                    className="mt-6 w-full rounded-lg bg-indigo-600 px-4 py-3 font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-gray-400"
                  >
                    {exam.status === "available"
                      ? "Start Exam"
                      : "Not Available"}
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* My Results */}
        <section className="mt-12">
          <h2 className="text-2xl font-bold text-slate-800">
            My Results
          </h2>

          <p className="mt-2 text-slate-500">
            Check your examination performance and awarded marks.
          </p>

          {loadingResults ? (
            <p className="mt-6 text-indigo-700">
              Loading your results...
            </p>
          ) : resultsError ? (
            <p className="mt-6 text-red-600">{resultsError}</p>
          ) : results.length === 0 ? (
            <div className="mt-6 rounded-2xl bg-white p-6 shadow">
              <p className="text-slate-500">
                You have no examination results yet.
              </p>
            </div>
          ) : (
            <div className="mt-6 grid gap-6 md:grid-cols-2 lg:grid-cols-3">
              {results.map((result) => (
                <div
                  key={result.result_id}
                  className="rounded-2xl bg-white p-6 shadow"
                >
                  <h3 className="text-lg font-bold text-indigo-700">
                    {result.exam_title}
                  </h3>

                  <p className="mt-3 text-sm text-slate-500">
                    Session ID: {result.session_id}
                  </p>

                  <div className="mt-5 rounded-xl bg-indigo-50 p-4">
                    <p className="text-sm text-slate-600">
                      Obtained Marks
                    </p>
                    <p className="mt-1 text-3xl font-bold text-indigo-700">
                      {result.obtained_marks} / {result.total_marks}
                    </p>
                  </div>

                  {/* Cohort Performance */}
                  {result.evaluation_status.toLowerCase() === "evaluated" &&
                    result.cohort_percentile !== null &&
                    result.cohort_percentile !== undefined && (
                      <div className="mt-4 rounded-xl bg-purple-50 p-4">
                        <p className="text-sm font-semibold text-slate-600">
                          Cohort Percentile
                        </p>

                        <p className="mt-1 text-3xl font-bold text-purple-700">
                          {result.cohort_percentile}%
                        </p>

                        <p className="mt-2 text-sm text-slate-600">
                          Compared with {result.cohort_size} evaluated{" "}
                          {result.cohort_size === 1 ? "attempt" : "attempts"}{" "}
                          in this exam.
                        </p>

                        <div className="mt-3 h-2 w-full rounded-full bg-purple-200">
                          <div
                            className="h-2 rounded-full bg-purple-600"
                            style={{
                              width: `${Math.min(
                                100,
                                Math.max(0, result.cohort_percentile)
                              )}%`,
                            }}
                          />
                        </div>
                      </div>
                    )}

                  <div className="mt-4">
                    <span
                      className={`rounded-full px-3 py-1 text-xs font-semibold ${getResultStatusStyle(result.evaluation_status)}`}
                    >
                      {result.evaluation_status.toUpperCase()}
                    </span>
                  </div>

                  {result.evaluated_at && (
                    <p className="mt-4 text-xs text-slate-500">
                      Evaluated on:{" "}
                      {new Date(result.evaluated_at).toLocaleString()}
                    </p>
                  )}

                  {/* Question-wise Performance */}
                  <div className="mt-6 border-t border-slate-200 pt-5">
                    <h4 className="text-lg font-bold text-slate-800">
                      Question-wise Performance
                    </h4>

                    {result.question_results?.length ? (
                      <div className="mt-4 space-y-4">
                        {result.question_results.map((question) => {
                          const marks = question.marks_awarded;

                          const status =
                            marks === null
                              ? "Pending"
                              : marks === question.maximum_marks
                                ? "Correct"
                                : marks === 0
                                  ? "Incorrect"
                                  : "Partially Correct";

                          return (
                            <div
                              key={question.question_id}
                              className="rounded-xl bg-slate-50 p-4"
                            >
                              <p className="font-semibold text-slate-800">
                                {question.question_text}
                              </p>

                              <p className="mt-2 text-sm text-slate-600">
                                Type: {question.question_type}
                              </p>

                              <p className="mt-2 text-sm font-semibold text-indigo-700">
                                Marks: {marks ?? "Pending"} /{" "}
                                {question.maximum_marks}
                              </p>

                              <p className="mt-1 text-sm text-slate-600">
                                Status: {status}
                              </p>

                              {question.feedback && (
                                <div className="mt-3 rounded-lg bg-white p-3">
                                  <p className="text-sm font-semibold text-slate-700">
                                    Examiner Feedback
                                  </p>
                                  <p className="mt-1 text-sm text-slate-600">
                                    {question.feedback}
                                  </p>
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    ) : (
                      <p className="mt-3 text-sm text-slate-500">
                        Question-wise results are not available yet.
                      </p>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* My Profile */}
        <section className="mt-10">
          <div className="rounded-2xl bg-white p-6 shadow">
            <h3 className="text-lg font-semibold text-indigo-700">
              My Profile
            </h3>

            <p className="mt-3 text-slate-600">
              <strong>Name:</strong> {user.full_name}
            </p>

            <p className="mt-2 text-slate-600">
              <strong>Email:</strong> {user.email}
            </p>

            <p className="mt-2 text-slate-600">
              <strong>Role:</strong> {user.role}
            </p>
          </div>
        </section>
      </div>
    </main>
  );
}


