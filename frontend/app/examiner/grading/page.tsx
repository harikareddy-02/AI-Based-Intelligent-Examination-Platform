
"use client";

import { useEffect, useState } from "react";
import type { MouseEvent } from "react";
import { useRouter } from "next/navigation";
import { API_URL as API_BASE_URL } from "@/api";
type PendingAnswer = {
  answer_id: number;
  session_id: number;
  exam_id: number;
  question_id: number;
  student_name: string;
  student_email: string;
  exam_title: string;
  question_text: string;
  question_type: string;
  answer_text: string | null;
  image_path: string | null;
  maximum_marks: number;
  marks_awarded: number | null;
  feedback: string | null;
  tab_switch_count?: number;
  termination_reason?: string | null;
};

type ExamResult = {
  result_id: number;
  session_id: number;
  exam_id: number;
  exam_title: string;
  student_id: number;
  total_marks: number;
  obtained_marks: number;
  evaluation_status: string;
  evaluated_at: string | null;
  tab_switch_count: number;
  termination_reason: string | null;
};

type KeyPoint = {
  key_point: string;
  coverage_percentage: number;
  missing_keywords: string[];
};

type EvaluationSuggestion = {
  message: string;
  answer_id: number;
  question_id: number;
  question_text: string;
  answer_source: string;
  student_answer: string;
  evaluation_method: string;
  suggested_marks: number;
  maximum_marks: number;
  match_percentage: number;
  matched_key_points: KeyPoint[];
  missed_key_points: KeyPoint[];
  justification: string;
  requires_examiner_approval: boolean;
};

type ImageAnnotation = {
  id: number;
  answer_id: number;
  examiner_id: number;
  annotation_type: "highlight" | "note";
  x_position: number;
  y_position: number;
  annotation_text: string | null;
  created_at?: string;
  updated_at?: string;
};

export default function GradingPage() {
  const router = useRouter();

  const [answers, setAnswers] = useState<PendingAnswer[]>([]);
  const [marks, setMarks] = useState<Record<number, string>>({});
  const [feedback, setFeedback] = useState<Record<number, string>>({});
  const [images, setImages] = useState<Record<number, string>>({});
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState("");

  // Bulk grading state
  const [selectedAnswers, setSelectedAnswers] = useState<number[]>([]);
  const [bulkSubmitting, setBulkSubmitting] = useState(false);

  const [sessionIdInput, setSessionIdInput] = useState("");
  const [examResult, setExamResult] = useState<ExamResult | null>(null);
  const [resultLoading, setResultLoading] = useState(false);
  const [resultError, setResultError] = useState("");

  const [suggestions, setSuggestions] = useState<
    Record<number, EvaluationSuggestion>
  >({});
  const [suggestionLoading, setSuggestionLoading] = useState<
    Record<number, boolean>
  >({});
  const [suggestionErrors, setSuggestionErrors] = useState<
    Record<number, string>
  >({});

  // Persistent image annotation state
  const [annotations, setAnnotations] = useState<
    Record<number, ImageAnnotation[]>
  >({});

  const [annotationMode, setAnnotationMode] = useState<
    Record<number, "highlight" | "note" | null>
  >({});

  useEffect(() => {
    const token = localStorage.getItem("access_token");
    const storedUser = localStorage.getItem("user");

    if (!token || !storedUser) {
      router.push("/");
      return;
    }

    try {
      const user = JSON.parse(storedUser);

      if (user.role !== "examiner" && user.role !== "admin") {
        router.push("/");
        return;
      }
    } catch {
      router.push("/");
      return;
    }

    async function loadAnswers() {
      try {
        const response = await fetch(
          `${API_BASE_URL}/grading/pending`,
          {
            headers: {
              Authorization: `Bearer ${token}`,
            },
          }
        );

        if (!response.ok) {
          throw new Error("Unable to load pending answers.");
        }

        const data = await response.json();
        setAnswers(data.answers || []);
      } catch (error) {
        setMessage(
          error instanceof Error
            ? error.message
            : "Something went wrong."
        );
      } finally {
        setLoading(false);
      }
    }

    loadAnswers();
  }, [router]);

  // Load uploaded images and their saved annotations.
  useEffect(() => {
    const token = localStorage.getItem("access_token");
    if (!token) return;

    let cancelled = false;
    const objectUrls: string[] = [];

    async function loadImages() {
      const imageAnswers = answers.filter(
        (answer) => answer.image_path
      );

      for (const answer of imageAnswers) {
        try {
          const response = await fetch(
            `${API_BASE_URL}/grading/answers/${answer.answer_id}/image`,
            {
              headers: {
                Authorization: `Bearer ${token}`,
              },
            }
          );

          if (!response.ok) continue;

          const blob = await response.blob();
          const imageUrl = URL.createObjectURL(blob);

          if (cancelled) {
            URL.revokeObjectURL(imageUrl);
            continue;
          }

          objectUrls.push(imageUrl);

          setImages((previous) => ({
            ...previous,
            [answer.answer_id]: imageUrl,
          }));

          // Retrieve annotations already saved in the database.
          try {
            const annotationResponse = await fetch(
              `${API_BASE_URL}/grading/answers/${answer.answer_id}/annotations`,
              {
                headers: {
                  Authorization: `Bearer ${token}`,
                },
              }
            );

            if (annotationResponse.ok) {
              const savedAnnotations =
                await annotationResponse.json();

              if (!cancelled) {
                setAnnotations((previous) => ({
                  ...previous,
                  [answer.answer_id]: savedAnnotations,
                }));
              }
            }
          } catch {
            // Keep the image available if annotations cannot load.
          }
        } catch {
          // Keep the grading page available if an image fails.
        }
      }
    }

    loadImages();

    return () => {
      cancelled = true;
      objectUrls.forEach((url) => URL.revokeObjectURL(url));
    };
  }, [answers]);

  // Add a highlight or text note and save it permanently.
  async function addImageAnnotation(
    answerId: number,
    event: MouseEvent<HTMLDivElement>
  ) {
    const mode = annotationMode[answerId];

    if (!mode) return;

    const token = localStorage.getItem("access_token");

    if (!token) {
      router.push("/");
      return;
    }

    const rect = event.currentTarget.getBoundingClientRect();

    if (!rect.width || !rect.height) return;

    const x = Math.max(
      0,
      Math.min(
        100,
        ((event.clientX - rect.left) / rect.width) * 100
      )
    );

    const y = Math.max(
      0,
      Math.min(
        100,
        ((event.clientY - rect.top) / rect.height) * 100
      )
    );

    let noteText: string | null = null;

    if (mode === "note") {
      const enteredText = window.prompt("Enter your annotation:");

      if (!enteredText || !enteredText.trim()) return;

      noteText = enteredText.trim();
    }

    try {
      const response = await fetch(
        `${API_BASE_URL}/grading/answers/${answerId}/annotations`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({
            annotation_type: mode,
            x_position: x,
            y_position: y,
            annotation_text: noteText,
          }),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Unable to save annotation."
        );
      }

      setAnnotations((previous) => ({
        ...previous,
        [answerId]: [
          ...(previous[answerId] || []),
          data as ImageAnnotation,
        ],
      }));

      setAnnotationMode((previous) => ({
        ...previous,
        [answerId]: null,
      }));

      setMessage(`Annotation saved for Answer ${answerId}.`);
    } catch (error) {
      setMessage(
        error instanceof Error
          ? error.message
          : "Unable to save annotation."
      );
    }
  }

  // Delete saved annotations from the backend.
  async function clearImageAnnotations(answerId: number) {
    const token = localStorage.getItem("access_token");

    if (!token) {
      router.push("/");
      return;
    }

    const existingAnnotations = annotations[answerId] || [];

    if (existingAnnotations.length === 0) return;

    if (!window.confirm("Delete all annotations on this image?")) {
      return;
    }

    let deletedCount = 0;
    const remainingAnnotations: ImageAnnotation[] = [];

    for (const annotation of existingAnnotations) {
      try {
        const response = await fetch(
          `${API_BASE_URL}/grading/annotations/${annotation.id}`,
          {
            method: "DELETE",
            headers: {
              Authorization: `Bearer ${token}`,
            },
          }
        );

        if (response.ok) {
          deletedCount++;
        } else {
          remainingAnnotations.push(annotation);
        }
      } catch {
        remainingAnnotations.push(annotation);
      }
    }

    setAnnotations((previous) => ({
      ...previous,
      [answerId]: remainingAnnotations,
    }));

    setAnnotationMode((previous) => ({
      ...previous,
      [answerId]: null,
    }));

    setMessage(
      `${deletedCount} annotation(s) deleted.` +
        (remainingAnnotations.length
          ? ` ${remainingAnnotations.length} annotation(s) could not be deleted.`
          : "")
    );
  }

  // Edit the text of an existing note.
  async function editImageAnnotation(
    answerId: number,
    annotation: ImageAnnotation
  ) {
    if (annotation.annotation_type !== "note") return;

    const token = localStorage.getItem("access_token");

    if (!token) {
      router.push("/");
      return;
    }

    const updatedText = window.prompt(
      "Edit annotation:",
      annotation.annotation_text || ""
    );

    if (!updatedText || !updatedText.trim()) return;

    try {
      const response = await fetch(
        `${API_BASE_URL}/grading/annotations/${annotation.id}`,
        {
          method: "PUT",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({
            annotation_type: "note",
            x_position: annotation.x_position,
            y_position: annotation.y_position,
            annotation_text: updatedText.trim(),
          }),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Unable to update annotation."
        );
      }

      setAnnotations((previous) => ({
        ...previous,
        [answerId]: (previous[answerId] || []).map((item) =>
          item.id === annotation.id
            ? (data as ImageAnnotation)
            : item
        ),
      }));

      setMessage(`Annotation ${annotation.id} updated.`);
    } catch (error) {
      setMessage(
        error instanceof Error
          ? error.message
          : "Unable to update annotation."
      );
    }
  }

  async function lookupExamResult() {
    const token = localStorage.getItem("access_token");
    const sessionId = Number(sessionIdInput.trim());

    setResultError("");
    setExamResult(null);

    if (!token) {
      router.push("/");
      return;
    }

    if (
      !sessionIdInput.trim() ||
      !Number.isInteger(sessionId) ||
      sessionId <= 0
    ) {
      setResultError("Please enter a valid session ID.");
      return;
    }

    try {
      setResultLoading(true);

      const response = await fetch(
        `${API_BASE_URL}/results/${sessionId}`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Unable to load this examination result."
        );
      }

      setExamResult(data as ExamResult);
    } catch (error) {
      setResultError(
        error instanceof Error
          ? error.message
          : "Unable to retrieve the examination result."
      );
    } finally {
      setResultLoading(false);
    }
  }

  async function suggestEvaluation(answerId: number) {
    const token = localStorage.getItem("access_token");

    if (!token) {
      router.push("/");
      return;
    }

    setSuggestionErrors((previous) => ({
      ...previous,
      [answerId]: "",
    }));

    setSuggestionLoading((previous) => ({
      ...previous,
      [answerId]: true,
    }));

    try {
      const response = await fetch(
        `${API_BASE_URL}/grading/answers/${answerId}/suggest-evaluation`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Unable to generate AI evaluation."
        );
      }

      setSuggestions((previous) => ({
        ...previous,
        [answerId]: data as EvaluationSuggestion,
      }));
    } catch (error) {
      setSuggestionErrors((previous) => ({
        ...previous,
        [answerId]:
          error instanceof Error
            ? error.message
            : "Unable to generate evaluation suggestion.",
      }));
    } finally {
      setSuggestionLoading((previous) => ({
        ...previous,
        [answerId]: false,
      }));
    }
  }

  function applySuggestedMarks(answerId: number) {
    const suggestion = suggestions[answerId];

    if (!suggestion) return;

    setMarks((previous) => ({
      ...previous,
      [answerId]: String(suggestion.suggested_marks),
    }));

    setMessage(
      `AI suggested marks copied for Answer ${answerId}. Please review before submitting.`
    );
  }

  async function submitGrade(
    answerId: number,
    maximumMarks: number
  ) {
    const token = localStorage.getItem("access_token");
    const enteredMarks = Number(marks[answerId]);

    if (!token) {
      router.push("/");
      return;
    }

    if (
      marks[answerId] === undefined ||
      marks[answerId].trim() === "" ||
      !Number.isFinite(enteredMarks) ||
      enteredMarks < 0 ||
      enteredMarks > maximumMarks
    ) {
      setMessage(`Enter marks between 0 and ${maximumMarks}.`);
      return;
    }

    try {
      setMessage("");

      const response = await fetch(
        `${API_BASE_URL}/grading/answers/${answerId}`,
        {
          method: "PUT",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({
            marks_awarded: enteredMarks,
            feedback: feedback[answerId] || "",
          }),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Grading failed.");
      }

      setMessage(`Answer ${answerId} graded successfully!`);

      setAnswers((previous) =>
        previous.filter(
          (answer) => answer.answer_id !== answerId
        )
      );

      setSelectedAnswers((previous) =>
        previous.filter((id) => id !== answerId)
      );
    } catch (error) {
      setMessage(
        error instanceof Error
          ? error.message
          : "Unable to submit grade."
      );
    }
  }

  // Select or deselect one answer.
  function toggleAnswerSelection(answerId: number) {
    setSelectedAnswers((previous) =>
      previous.includes(answerId)
        ? previous.filter((id) => id !== answerId)
        : [...previous, answerId]
    );
  }

  // Select or deselect all pending answers.
  function toggleSelectAll() {
    if (selectedAnswers.length === answers.length) {
      setSelectedAnswers([]);
    } else {
      setSelectedAnswers(
        answers.map((answer) => answer.answer_id)
      );
    }
  }

  // Submit multiple grades using the existing validated grading endpoint.
  async function submitBulkGrades() {
    const token = localStorage.getItem("access_token");

    if (!token) {
      router.push("/");
      return;
    }

    const selected = answers.filter((answer) =>
      selectedAnswers.includes(answer.answer_id)
    );

    if (selected.length === 0) {
      setMessage("Please select at least one answer.");
      return;
    }

    // Validate every selected answer before submitting any grade.
    for (const answer of selected) {
      const value = marks[answer.answer_id];

      if (
        value === undefined ||
        value.trim() === "" ||
        !Number.isFinite(Number(value)) ||
        Number(value) < 0 ||
        Number(value) > answer.maximum_marks
      ) {
        setMessage(
          `Enter valid marks for Answer ${answer.answer_id} (0-${answer.maximum_marks}).`
        );
        return;
      }
    }

    try {
      setBulkSubmitting(true);
      setMessage("");

      let successCount = 0;
      const failedAnswers: number[] = [];

      // Sequential requests ensure each result update is processed.
      for (const answer of selected) {
        try {
          const response = await fetch(
            `${API_BASE_URL}/grading/answers/${answer.answer_id}`,
            {
              method: "PUT",
              headers: {
                "Content-Type": "application/json",
                Authorization: `Bearer ${token}`,
              },
              body: JSON.stringify({
                marks_awarded: Number(marks[answer.answer_id]),
                feedback: feedback[answer.answer_id] || "",
              }),
            }
          );

          if (!response.ok) {
            failedAnswers.push(answer.answer_id);
            continue;
          }

          successCount++;
        } catch {
          failedAnswers.push(answer.answer_id);
        }
      }

      const successfulIds = selected
        .filter(
          (answer) =>
            !failedAnswers.includes(answer.answer_id)
        )
        .map((answer) => answer.answer_id);

      setAnswers((previous) =>
        previous.filter(
          (answer) => !successfulIds.includes(answer.answer_id)
        )
      );

      setSelectedAnswers([]);

      setMessage(
        `${successCount} answer(s) graded successfully.` +
          (failedAnswers.length
            ? ` Failed Answer IDs: ${failedAnswers.join(", ")}. Please retry them individually.`
            : "")
      );
    } finally {
      setBulkSubmitting(false);
    }
  }

  // Group pending answers by exam and question.
  const groupedAnswers = answers.reduce<
    {
      key: string;
      exam_title: string;
      question_id: number;
      question_text: string;
      question_type: string;
      answers: PendingAnswer[];
    }[]
  >((groups, answer) => {
    const key = `${answer.exam_id}-${answer.question_id}`;
    const existingGroup = groups.find((group) => group.key === key);

    if (existingGroup) {
      existingGroup.answers.push(answer);
    } else {
      groups.push({
        key,
        exam_title: answer.exam_title,
        question_id: answer.question_id,
        question_text: answer.question_text,
        question_type: answer.question_type,
        answers: [answer],
      });
    }

    return groups;
  }, []);

  if (loading) {
    return (
      <main className="p-10 text-slate-700">
        Loading pending answers...
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-slate-100 p-6">
      <header className="flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-indigo-700 p-6 text-white">
        <div>
          <h1 className="text-3xl font-bold">
            Manual Grading Portal
          </h1>
          <p className="mt-2 text-indigo-100">
            Review and evaluate submitted student answers.
          </p>
        </div>

        <button
          onClick={() => router.push("/examiner/dashboard")}
          className="rounded-lg bg-white px-5 py-2 font-semibold text-indigo-700"
        >
          Back to Dashboard
        </button>
      </header>

      {message && (
        <div className="mt-5 rounded-lg bg-white p-4 text-slate-800 shadow">
          {message}
        </div>
      )}

      {/* Examination Result Lookup */}
      <section className="mt-8 rounded-2xl bg-white p-6 shadow">
        <h2 className="text-2xl font-bold text-slate-800">
          Examination Session Result
        </h2>

        <p className="mt-2 text-slate-600">
          Enter a session ID to view the student's examination
          result, tab-switch count and automatic termination reason.
        </p>

        <div className="mt-5 flex flex-wrap gap-3">
          <input
            type="number"
            min="1"
            value={sessionIdInput}
            onChange={(event) =>
              setSessionIdInput(event.target.value)
            }
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                lookupExamResult();
              }
            }}
            placeholder="Enter session ID (example: 79)"
            className="min-w-0 flex-1 rounded-lg border border-slate-300 p-3 text-slate-800"
          />

          <button
            onClick={lookupExamResult}
            disabled={resultLoading}
            className="rounded-lg bg-indigo-700 px-6 py-3 font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
          >
            {resultLoading ? "Searching..." : "View Result"}
          </button>
        </div>

        {resultError && (
          <div className="mt-4 rounded-lg bg-red-50 p-4 text-red-700">
            {resultError}
          </div>
        )}

        {examResult && (
          <div className="mt-6 rounded-xl border border-slate-200 p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-xl font-bold text-slate-800">
                  {examResult.exam_title}
                </h3>
                <p className="mt-1 text-sm text-slate-500">
                  Exam ID: {examResult.exam_id}
                </p>
              </div>

              <span className="rounded-full bg-green-100 px-3 py-1 text-sm font-semibold text-green-800">
                Result Found
              </span>
            </div>

            <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-lg bg-slate-50 p-4">
                <p className="text-sm text-slate-500">Session ID</p>
                <p className="mt-1 text-xl font-bold text-slate-800">
                  {examResult.session_id}
                </p>
              </div>

              <div className="rounded-lg bg-slate-50 p-4">
                <p className="text-sm text-slate-500">Tab Switches</p>
                <p className="mt-1 text-xl font-bold text-slate-800">
                  {examResult.tab_switch_count}
                </p>
              </div>

              <div className="rounded-lg bg-slate-50 p-4">
                <p className="text-sm text-slate-500">Total Marks</p>
                <p className="mt-1 text-xl font-bold text-slate-800">
                  {examResult.total_marks}
                </p>
              </div>

              <div className="rounded-lg bg-slate-50 p-4">
                <p className="text-sm text-slate-500">Obtained Marks</p>
                <p className="mt-1 text-xl font-bold text-slate-800">
                  {examResult.obtained_marks}
                </p>
              </div>
            </div>

            <div className="mt-5">
              <p className="font-semibold text-slate-700">
                Evaluation Status
              </p>
              <p className="mt-1 text-slate-600">
                {examResult.evaluation_status}
              </p>
            </div>

            {examResult.termination_reason ? (
              <div className="mt-5 rounded-xl border border-amber-300 bg-amber-50 p-5">
                <h4 className="font-bold text-amber-900">
                  Examination Stopped Automatically
                </h4>
                <p className="mt-2 font-semibold text-amber-800">
                  Reason for termination
                </p>
                <p className="mt-1 text-amber-900">
                  {examResult.termination_reason}
                </p>
              </div>
            ) : (
              <div className="mt-5 rounded-lg bg-slate-50 p-4 text-slate-600">
                No automatic termination reason was recorded for
                this examination session.
              </div>
            )}
          </div>
        )}
      </section>

      {/* Pending Manual Grading */}
      <section className="mt-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-2xl font-bold text-slate-800">
              Pending Answers ({answers.length})
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              Select multiple answers to grade them together.
            </p>
          </div>

          {answers.length > 0 && (
            <label className="flex items-center gap-2 font-medium text-slate-700">
              <input
                type="checkbox"
                checked={
                  answers.length > 0 &&
                  selectedAnswers.length === answers.length
                }
                onChange={toggleSelectAll}
                className="h-5 w-5"
              />
              Select All
            </label>
          )}
        </div>

        {answers.length > 0 && (
          <div className="mt-4 flex flex-wrap items-center gap-4 rounded-xl bg-indigo-50 p-4">
            <p className="font-semibold text-indigo-900">
              {selectedAnswers.length} answer(s) selected
            </p>

            <button
              type="button"
              onClick={submitBulkGrades}
              disabled={
                selectedAnswers.length === 0 || bulkSubmitting
              }
              className="rounded-lg bg-green-700 px-6 py-3 font-semibold text-white hover:bg-green-800 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {bulkSubmitting
                ? "Submitting Grades..."
                : "Submit Selected Grades"}
            </button>
          </div>
        )}

        {answers.length === 0 ? (
          <div className="mt-5 rounded-xl bg-white p-8 text-center text-slate-600 shadow">
            No pending answers found.
          </div>
        ) : (
          <div className="mt-5 space-y-8">
            {groupedAnswers.map((group) => (
              <section
                key={group.key}
                className="rounded-2xl border border-indigo-200 bg-indigo-50 p-5"
              >
                <div className="mb-5">
                  <p className="text-sm font-semibold text-indigo-700">
                    {group.exam_title} | Question {group.question_id}
                  </p>
                  <h3 className="mt-2 text-lg font-bold text-slate-900">
                    {group.question_text}
                  </h3>
                  <p className="mt-2 text-sm text-slate-600">
                    {group.question_type} | {group.answers.length} pending student answer(s)
                  </p>
                </div>

                <div className="space-y-6">
                  {group.answers.map((answer) => (
                    <article
                      key={answer.answer_id}
                      className="rounded-2xl bg-white p-6 shadow"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <label className="flex items-center gap-3">
                          <input
                            type="checkbox"
                            checked={selectedAnswers.includes(
                              answer.answer_id
                            )}
                            onChange={() =>
                              toggleAnswerSelection(answer.answer_id)
                            }
                            className="h-5 w-5"
                          />
                          <span className="font-semibold text-indigo-700">
                            Select for bulk grading
                          </span>
                        </label>

                        <span className="h-fit rounded-full bg-amber-100 px-3 py-1 text-sm font-semibold text-amber-800">
                          Pending
                        </span>
                      </div>

                      <div className="mt-4">
                        <h3 className="text-xl font-bold text-slate-800">
                          {answer.exam_title}
                        </h3>

                        <p className="mt-1 text-sm text-slate-500">
                          Student: {answer.student_name} (
                          {answer.student_email})
                        </p>

                        <p className="mt-1 text-sm text-slate-500">
                          Session ID: {answer.session_id}
                        </p>

                        <p className="mt-1 text-sm text-slate-500">
                          Answer ID: {answer.answer_id}
                        </p>
                      </div>

                      {(answer.tab_switch_count !== undefined ||
                        answer.termination_reason) && (
                        <div className="mt-4 rounded-lg bg-amber-50 p-4">
                          <p className="font-semibold text-amber-900">
                            Proctoring Information
                          </p>
                          <p className="mt-1 text-sm text-amber-800">
                            Tab switches: {answer.tab_switch_count ?? 0}
                          </p>
                          {answer.termination_reason && (
                            <p className="mt-2 text-sm font-semibold text-amber-900">
                              Termination reason: {answer.termination_reason}
                            </p>
                          )}
                        </div>
                      )}

                      <div className="mt-5 rounded-lg bg-slate-50 p-4">
                        <p className="text-sm font-semibold text-indigo-700">
                          {answer.question_type}
                        </p>

                        <p className="mt-2 font-semibold text-slate-800">
                          {answer.question_text}
                        </p>

                        {answer.answer_text && (
                          <div className="mt-4">
                            <p className="font-semibold text-slate-700">
                              Student Answer
                            </p>
                            <p className="mt-2 whitespace-pre-wrap text-slate-700">
                              {answer.answer_text}
                            </p>
                          </div>
                        )}

                        {answer.image_path && (
                          <div className="mt-4">
                            <p className="mb-2 font-semibold text-slate-700">
                              Uploaded Answer Image
                            </p>

                            {images[answer.answer_id] ? (
                              <>
                                <div className="mb-3 flex flex-wrap gap-2">
                                  <button
                                    type="button"
                                    onClick={() =>
                                      setAnnotationMode((previous) => ({
                                        ...previous,
                                        [answer.answer_id]:
                                          previous[answer.answer_id] === "highlight"
                                            ? null
                                            : "highlight",
                                      }))
                                    }
                                    className={`rounded-lg px-4 py-2 text-sm font-semibold ${
                                      annotationMode[answer.answer_id] === "highlight"
                                        ? "bg-yellow-500 text-white"
                                        : "border border-yellow-400 bg-yellow-50 text-yellow-800"
                                    }`}
                                  >
                                    {annotationMode[answer.answer_id] === "highlight"
                                      ? "Cancel Highlight"
                                      : "Highlight Area"}
                                  </button>

                                  <button
                                    type="button"
                                    onClick={() =>
                                      setAnnotationMode((previous) => ({
                                        ...previous,
                                        [answer.answer_id]:
                                          previous[answer.answer_id] === "note"
                                            ? null
                                            : "note",
                                      }))
                                    }
                                    className={`rounded-lg px-4 py-2 text-sm font-semibold ${
                                      annotationMode[answer.answer_id] === "note"
                                        ? "bg-red-600 text-white"
                                        : "border border-red-300 bg-red-50 text-red-700"
                                    }`}
                                  >
                                    {annotationMode[answer.answer_id] === "note"
                                      ? "Cancel Note"
                                      : "Add Text Note"}
                                  </button>

                                  <button
                                    type="button"
                                    onClick={() =>
                                      clearImageAnnotations(answer.answer_id)
                                    }
                                    disabled={
                                      !(annotations[answer.answer_id]?.length)
                                    }
                                    className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 disabled:cursor-not-allowed disabled:opacity-40"
                                  >
                                    Clear Annotations
                                  </button>
                                </div>

                                <p className="mb-3 text-sm text-slate-600">
                                  {annotationMode[answer.answer_id] === "highlight"
                                    ? "Click on the image to mark an area for highlighting."
                                    : annotationMode[answer.answer_id] === "note"
                                      ? "Click on the image to add a text note."
                                      : "Choose Highlight Area or Add Text Note to annotate this image."}
                                </p>

                                <div
                                  onClick={(event) =>
                                    addImageAnnotation(answer.answer_id, event)
                                  }
                                  className={`relative inline-block max-w-full ${
                                    annotationMode[answer.answer_id]
                                      ? "cursor-crosshair"
                                      : "cursor-default"
                                  }`}
                                >
                                  <img
                                    src={images[answer.answer_id]}
                                    alt="Student uploaded answer"
                                    className="block max-h-96 max-w-full rounded-lg border object-contain"
                                  />

                                  {(annotations[answer.answer_id] || []).map(
                                    (annotation) => (
                                      <div
                                        key={annotation.id}
                                        className="pointer-events-none absolute"
                                        style={{
                                          left: `${annotation.x_position}%`,
                                          top: `${annotation.y_position}%`,
                                          transform: "translate(-50%, -50%)",
                                        }}
                                      >
                                        {annotation.annotation_type === "highlight" ? (
                                          <div className="h-8 w-12 rounded-md border-2 border-yellow-500 bg-yellow-300/50" />
                                        ) : (
                                          <div className="max-w-40 rounded-md border border-red-700 bg-red-600 px-2 py-1 text-xs font-semibold text-white shadow">
                                            {annotation.annotation_text}
                                          </div>
                                        )}
                                      </div>
                                    )
                                  )}
                                </div>

                                {(annotations[answer.answer_id]?.length || 0) > 0 && (
                                  <div className="mt-4 rounded-lg border border-slate-200 bg-white p-3">
                                    <p className="font-semibold text-slate-700">
                                      Image Annotations (
                                      {annotations[answer.answer_id].length})
                                    </p>

                                    <ul className="mt-2 space-y-2 text-sm text-slate-600">
                                      {annotations[answer.answer_id].map(
                                        (annotation, index) => (
                                          <li
                                            key={annotation.id}
                                            className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-50 p-3"
                                          >
                                            <span>
                                              {index + 1}.{" "}
                                              {annotation.annotation_type === "highlight"
                                                ? "Highlighted area"
                                                : `Note: ${annotation.annotation_text}`}
                                            </span>

                                            {annotation.annotation_type === "note" && (
                                              <button
                                                type="button"
                                                onClick={() =>
                                                  editImageAnnotation(
                                                    answer.answer_id,
                                                    annotation
                                                  )
                                                }
                                                className="rounded-md bg-indigo-100 px-3 py-1 text-indigo-800 hover:bg-indigo-200"
                                              >
                                                Edit
                                              </button>
                                            )}
                                          </li>
                                        )
                                      )}
                                    </ul>
                                  </div>
                                )}

                                <p className="mt-2 text-xs text-slate-500">
                                  Annotations are saved permanently and
                                  will remain available when you reopen
                                  this grading page.
                                </p>
                              </>
                            ) : (
                              <p className="text-sm text-slate-500">
                                Loading image...
                              </p>
                            )}
                          </div>
                        )}
                      </div>

                      {/* AI Evaluation */}
                      <div className="mt-5 rounded-xl border border-indigo-200 bg-indigo-50 p-5">
                        <h4 className="text-lg font-bold text-indigo-900">
                          AI-Assisted Answer Evaluation
                        </h4>

                        <p className="mt-1 text-sm text-indigo-800">
                          Generate an offline evaluation suggestion for
                          the examiner to review.
                        </p>

                        <button
                          type="button"
                          onClick={() =>
                            suggestEvaluation(answer.answer_id)
                          }
                          disabled={
                            !!suggestionLoading[answer.answer_id]
                          }
                          className="mt-4 rounded-lg bg-indigo-700 px-5 py-3 font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
                        >
                          {suggestionLoading[answer.answer_id]
                            ? "Generating Suggestion..."
                            : "Suggest AI Evaluation"}
                        </button>

                        {suggestionErrors[answer.answer_id] && (
                          <div className="mt-4 rounded-lg bg-red-100 p-3 text-sm text-red-800">
                            {suggestionErrors[answer.answer_id]}
                          </div>
                        )}

                        {suggestions[answer.answer_id] && (
                          <div className="mt-5 rounded-lg border border-indigo-200 bg-white p-5">
                            <h5 className="text-lg font-bold text-slate-800">
                              Evaluation Suggestion
                            </h5>

                            <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
                              <div className="rounded-lg bg-indigo-50 p-3">
                                <p className="text-sm text-slate-600">
                                  Suggested Marks
                                </p>
                                <p className="mt-1 text-2xl font-bold text-indigo-800">
                                  {suggestions[answer.answer_id].suggested_marks}
                                  {" / "}
                                  {suggestions[answer.answer_id].maximum_marks}
                                </p>
                              </div>

                              <div className="rounded-lg bg-slate-50 p-3">
                                <p className="text-sm text-slate-600">
                                  Match Percentage
                                </p>
                                <p className="mt-1 text-2xl font-bold text-slate-800">
                                  {suggestions[answer.answer_id].match_percentage}%
                                </p>
                              </div>

                              <div className="rounded-lg bg-slate-50 p-3">
                                <p className="text-sm text-slate-600">
                                  Answer Source
                                </p>
                                <p className="mt-1 font-semibold text-slate-800">
                                  {suggestions[answer.answer_id].answer_source}
                                </p>
                              </div>
                            </div>

                            <div className="mt-4">
                              <p className="font-semibold text-slate-800">
                                Evaluation Justification
                              </p>
                              <p className="mt-2 whitespace-pre-wrap text-slate-700">
                                {suggestions[answer.answer_id].justification}
                              </p>
                            </div>

                            <div className="mt-4">
                              <p className="font-semibold text-green-800">
                                Matched Key Points
                              </p>

                              {suggestions[answer.answer_id].matched_key_points.length > 0 ? (
                                <ul className="mt-2 list-disc space-y-2 pl-6 text-slate-700">
                                  {suggestions[answer.answer_id].matched_key_points.map(
                                    (point, index) => (
                                      <li key={index}>
                                        <p className="font-medium">
                                          {point.key_point}
                                        </p>
                                        <p className="text-sm text-green-700">
                                          Coverage: {point.coverage_percentage}%
                                        </p>
                                        {point.missing_keywords?.length > 0 && (
                                          <p className="text-sm text-slate-500">
                                            Missing keywords:{" "}
                                            {point.missing_keywords.join(", ")}
                                          </p>
                                        )}
                                      </li>
                                    )
                                  )}
                                </ul>
                              ) : (
                                <p className="mt-2 text-sm text-slate-500">
                                  No matched key points returned.
                                </p>
                              )}
                            </div>

                            <div className="mt-4">
                              <p className="font-semibold text-red-800">
                                Missed Key Points
                              </p>

                              {suggestions[answer.answer_id].missed_key_points.length > 0 ? (
                                <ul className="mt-2 list-disc space-y-2 pl-6 text-slate-700">
                                  {suggestions[answer.answer_id].missed_key_points.map(
                                    (point, index) => (
                                      <li key={index}>
                                        <p className="font-medium">
                                          {point.key_point}
                                        </p>
                                        <p className="text-sm text-red-700">
                                          Coverage: {point.coverage_percentage}%
                                        </p>
                                        {point.missing_keywords?.length > 0 && (
                                          <p className="text-sm text-slate-500">
                                            Missing keywords:{" "}
                                            {point.missing_keywords.join(", ")}
                                          </p>
                                        )}
                                      </li>
                                    )
                                  )}
                                </ul>
                              ) : (
                                <p className="mt-2 text-sm text-slate-500">
                                  No missed key points returned.
                                </p>
                              )}
                            </div>

                            <p className="mt-4 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
                              Examiner approval is required. The suggested
                              marks have not been saved to the result.
                            </p>

                            <button
                              type="button"
                              onClick={() =>
                                applySuggestedMarks(answer.answer_id)
                              }
                              className="mt-4 rounded-lg bg-green-700 px-5 py-3 font-semibold text-white hover:bg-green-800"
                            >
                              Use Suggested Marks
                            </button>
                          </div>
                        )}
                      </div>

                      {/* Individual marks and feedback */}
                      <div className="mt-5">
                        <p className="font-semibold text-slate-700">
                          Maximum Marks: {answer.maximum_marks}
                        </p>

                        <label className="mt-4 block font-semibold text-slate-700">
                          Marks Awarded
                        </label>

                        <input
                          type="number"
                          min="0"
                          max={answer.maximum_marks}
                          step="0.5"
                          value={marks[answer.answer_id] ?? ""}
                          onChange={(event) =>
                            setMarks((previous) => ({
                              ...previous,
                              [answer.answer_id]: event.target.value,
                            }))
                          }
                          placeholder={`Enter marks (0-${answer.maximum_marks})`}
                          className="mt-2 w-full rounded-lg border border-slate-300 p-3 text-slate-800"
                        />

                        <label className="mt-4 block font-semibold text-slate-700">
                          Feedback
                        </label>

                        <textarea
                          rows={3}
                          value={feedback[answer.answer_id] ?? ""}
                          onChange={(event) =>
                            setFeedback((previous) => ({
                              ...previous,
                              [answer.answer_id]: event.target.value,
                            }))
                          }
                          placeholder="Enter feedback for the student..."
                          className="mt-2 w-full rounded-lg border border-slate-300 p-3 text-slate-800"
                        />

                        <button
                          type="button"
                          onClick={() =>
                            submitGrade(
                              answer.answer_id,
                              answer.maximum_marks
                            )
                          }
                          className="mt-5 rounded-lg bg-indigo-700 px-6 py-3 font-semibold text-white hover:bg-indigo-800"
                        >
                          Submit Grade
                        </button>
                      </div>
                    </article>
                  ))}
                </div>
              </section>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
