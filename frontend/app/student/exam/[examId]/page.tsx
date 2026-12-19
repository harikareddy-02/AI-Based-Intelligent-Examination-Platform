
"use client";

import { useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { API_URL as API_BASE_URL, WS_URL } from "@/api";

type Option = {
  id: number;
  option_text: string;
};

type Question = {
  id: number;
  question_text: string;
  question_type: string;
  subject: string | null;
  subject_tags: string[] | null;
  difficulty: string;
  marks: number;
  negative_marks: number;
  options: Option[];
};

type SubmissionResult = {
  message: string;
  session_id: number;
  total_marks: number;
  obtained_marks: number;
  evaluation_status: string;
};

function estimateGazeDirection(
  landmarks: any[]
): "center" | "left" | "right" | "up" | "down" | "unknown" {
  if (!landmarks || landmarks.length < 478) {
    return "unknown";
  }

  function averagePoint(indices: number[]) {
    const points = indices.map((index) => landmarks[index]);

    return {
      x: points.reduce((sum, point) => sum + point.x, 0) / points.length,
      y: points.reduce((sum, point) => sum + point.y, 0) / points.length,
    };
  }

  function horizontalRatio(
    irisIndices: number[],
    cornerA: number,
    cornerB: number
  ) {
    const iris = averagePoint(irisIndices);
    const x1 = landmarks[cornerA].x;
    const x2 = landmarks[cornerB].x;
    const width = Math.abs(x2 - x1);

    if (width < 0.001) return null;

    return (iris.x - Math.min(x1, x2)) / width;
  }

  function verticalRatio(
    irisIndices: number[],
    upper: number,
    lower: number
  ) {
    const iris = averagePoint(irisIndices);
    const y1 = landmarks[upper].y;
    const y2 = landmarks[lower].y;
    const height = Math.abs(y2 - y1);

    if (height < 0.001) return null;

    return (iris.y - Math.min(y1, y2)) / height;
  }

  const leftHorizontal = horizontalRatio([468, 469, 470, 471, 472], 33, 133);
  const rightHorizontal = horizontalRatio([473, 474, 475, 476, 477], 362, 263);

  const leftVertical = verticalRatio([468, 469, 470, 471, 472], 159, 145);
  const rightVertical = verticalRatio([473, 474, 475, 476, 477], 386, 374);

  if (
    leftHorizontal === null ||
    rightHorizontal === null ||
    leftVertical === null ||
    rightVertical === null
  ) {
    return "unknown";
  }

  const horizontal = (leftHorizontal + rightHorizontal) / 2;
  const vertical = (leftVertical + rightVertical) / 2;

  const horizontalDeviation = Math.abs(horizontal - 0.5);
  const verticalDeviation = Math.abs(vertical - 0.5);

  if (horizontalDeviation > verticalDeviation) {
    if (horizontal < 0.35) return "left";
    if (horizontal > 0.65) return "right";
  } else {
    if (vertical < 0.35) return "up";
    if (vertical > 0.65) return "down";
  }

  return "center";
}

export default function StudentExamPage() {
  const hasStartedRef = useRef(false);
  const submissionLockRef = useRef(false);
  const hasAutoSubmittedRef = useRef(false);
  const proctorSocketRef = useRef<WebSocket | null>(null);
    // Secure examination: prevent copying, pasting and right-click
  useEffect(() => {
    const preventContextMenu = (event: MouseEvent) => {
      event.preventDefault();
    };

    const preventClipboard = (event: ClipboardEvent) => {
      event.preventDefault();
    };

    const preventSelection = (event: Event) => {
      const target = event.target as HTMLElement;

      // Allow normal selection inside answer fields.
      if (
        target instanceof HTMLInputElement ||
        target instanceof HTMLTextAreaElement ||
        target.isContentEditable
      ) {
        return;
      }

      event.preventDefault();
    };

    document.addEventListener("contextmenu", preventContextMenu);
    document.addEventListener("copy", preventClipboard);
    document.addEventListener("cut", preventClipboard);
    document.addEventListener("paste", preventClipboard);
    document.addEventListener("selectstart", preventSelection);

    return () => {
      document.removeEventListener("contextmenu", preventContextMenu);
      document.removeEventListener("copy", preventClipboard);
      document.removeEventListener("cut", preventClipboard);
      document.removeEventListener("paste", preventClipboard);
      document.removeEventListener("selectstart", preventSelection);
    };
  }, []);

  // Webcam and face detection references
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const faceCountRef = useRef<number | null>(null);
  const gazeDirectionRef = useRef<string>("unknown");

  const [gazeDirection, setGazeDirection] = useState("unknown");

  const [proctorStatus, setProctorStatus] = useState("Connecting...");
  const [cameraStatus, setCameraStatus] = useState("Camera not started");

  const [faceCount, setFaceCount] = useState<number | null>(null);

  // Face violation warning
  const [faceWarning, setFaceWarning] = useState(false);
  const faceWarningShownRef = useRef(false);

  // Tab-switch tracking
  const [tabSwitchCount, setTabSwitchCount] = useState(0);
  const [maxTabSwitchWarnings, setMaxTabSwitchWarnings] = useState(3);

  // Automatic termination reason
  const [terminationReason, setTerminationReason] = useState("");

  const params = useParams();
  const router = useRouter();
  const examId = params.examId as string;

  const [questions, setQuestions] = useState<Question[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [examReady, setExamReady] = useState(false);
  const [duration, setDuration] = useState(0);
  const [subject, setSubject] = useState("");
  const [remainingSeconds, setRemainingSeconds] = useState(0);
  const [timerLoading, setTimerLoading] = useState(true);

  // MCQ and multi-select states
  const [selectedOptions, setSelectedOptions] = useState<
    Record<number, number[]>
  >({});

  // Short-answer and long-answer states
  const [textAnswers, setTextAnswers] = useState<
    Record<number, string>
  >({});

  // Flagged questions
  const [flaggedQuestions, setFlaggedQuestions] = useState<
    Record<number, boolean>
  >({});

  const [saving, setSaving] = useState<Record<number, boolean>>({});
  const [answerStatus, setAnswerStatus] = useState<
    Record<number, string>
  >({});

  // Image upload states
  const [selectedFiles, setSelectedFiles] = useState<
    Record<number, File | null>
  >({});

  const [uploading, setUploading] = useState<
    Record<number, boolean>
  >({});

  const [uploadStatus, setUploadStatus] = useState<
    Record<number, string>
  >({});

  // Image preview and selection
  const [previewUrls, setPreviewUrls] = useState<Record<number, string>>({});
  const previewUrlsRef = useRef<Record<number, string>>({});

  useEffect(() => {
    return () => {
      Object.values(previewUrlsRef.current).forEach((url) => {
        URL.revokeObjectURL(url);
      });
    };
  }, []);

  const handleImageSelection = (questionId: number, file: File | null) => {
    if (!file) return;

    const allowedTypes = ["image/jpeg", "image/png", "image/webp"];

    if (!allowedTypes.includes(file.type)) {
      setUploadStatus((previous) => ({
        ...previous,
        [questionId]: "Only JPG, PNG and WEBP images are allowed.",
      }));
      return;
    }

    if (file.size > 5 * 1024 * 1024) {
      setUploadStatus((previous) => ({
        ...previous,
        [questionId]: "Image size must be less than 5 MB.",
      }));
      return;
    }

    const oldUrl = previewUrlsRef.current[questionId];

    if (oldUrl) URL.revokeObjectURL(oldUrl);

    const newUrl = URL.createObjectURL(file);
    previewUrlsRef.current[questionId] = newUrl;

    setPreviewUrls((previous) => ({
      ...previous,
      [questionId]: newUrl,
    }));

    setSelectedFiles((previous) => ({
      ...previous,
      [questionId]: file,
    }));

    setUploadStatus((previous) => ({
      ...previous,
      [questionId]: "",
    }));
  };

  const removeSelectedImage = (questionId: number) => {
    const oldUrl = previewUrlsRef.current[questionId];

    if (oldUrl) {
      URL.revokeObjectURL(oldUrl);
      delete previewUrlsRef.current[questionId];
    }

    setPreviewUrls((previous) => {
      const updated = { ...previous };
      delete updated[questionId];
      return updated;
    });

    setSelectedFiles((previous) => ({
      ...previous,
      [questionId]: null,
    }));

    setUploadStatus((previous) => ({
      ...previous,
      [questionId]: "",
    }));
  };

  // Determine whether a question has an answer
  const isQuestionAnswered = (question: Question): boolean => {
    const type = question.question_type.toLowerCase();

    if (type === "mcq" || type === "multi_select") {
      return (selectedOptions[question.id] || []).length > 0;
    }

    if (type === "short_answer" || type === "long_answer") {
      return Boolean(textAnswers[question.id]?.trim());
    }

    if (type === "image_upload") {
      return Boolean(
        uploadStatus[question.id]?.includes("successfully")
      );
    }

    return false;
  };

  const toggleFlagQuestion = (questionId: number) => {
    setFlaggedQuestions((previous) => ({
      ...previous,
      [questionId]: !previous[questionId],
    }));
  };

  const goToQuestion = (questionId: number) => {
    document
      .getElementById(`question-${questionId}`)
      ?.scrollIntoView({
        behavior: "smooth",
        block: "start",
      });
  };

  // Final submission states
  const [submitting, setSubmitting] = useState(false);
  const [isSubmitted, setIsSubmitted] = useState(false);
  const [submissionError, setSubmissionError] = useState("");
  const [autoSubmitMessage, setAutoSubmitMessage] = useState("");
  const [submissionResult, setSubmissionResult] =
    useState<SubmissionResult | null>(null);

  // STEP 1: Start examination and load questions
  useEffect(() => {
    async function startAndLoadExam() {
      const studentToken = localStorage.getItem("access_token");

      if (!studentToken) {
        router.replace("/");
        return;
      }

      try {
        const startResponse = await fetch(
          `${API_BASE_URL}/exams/${examId}/start`,
          {
            method: "POST",
            headers: {
              Authorization: `Bearer ${studentToken}`,
              "Content-Type": "application/json",
            },
          }
        );

        const startData = await startResponse.json();

        if (!startResponse.ok) {
          throw new Error(
            startData.detail || "Unable to start examination."
          );
        }

        const examToken = startData.exam_access_token;

        if (!examToken) {
          throw new Error("Exam access token was not received.");
        }

        sessionStorage.setItem("exam_access_token", examToken);
        sessionStorage.setItem("current_exam_id", examId);

        if (startData.session_id) {
          sessionStorage.setItem(
            "exam_session_id",
            String(startData.session_id)
          );
        }

        // Fetch examination questions
        const questionResponse = await fetch(
          `${API_BASE_URL}/exams/${examId}/questions`,
          {
            headers: {
              Authorization: `Bearer ${examToken}`,
            },
          }
        );

        const questionData = await questionResponse.json();

        if (!questionResponse.ok) {
          throw new Error(
            questionData.detail ||
              "Unable to load examination questions."
          );
        }

        setQuestions(questionData.questions || []);
        setDuration(questionData.duration_minutes || 0);
        setSubject(questionData.subject || "Examination");

        // Fetch server-calculated remaining time
        const timerResponse = await fetch(
          `${API_BASE_URL}/exams/${examId}/remaining-time`,
          {
            headers: {
              Authorization: `Bearer ${examToken}`,
            },
          }
        );

        const timerData = await timerResponse.json();

        if (!timerResponse.ok) {
          throw new Error(
            timerData.detail || "Unable to fetch examination time."
          );
        }

        setRemainingSeconds(
          Math.max(0, timerData.remaining_seconds)
        );

        setTimerLoading(false);
        setExamReady(true);
      } catch (err) {
        console.error("Exam loading error:", err);

        setError(
          err instanceof Error
            ? err.message
            : "Something went wrong."
        );
      } finally {
        setLoading(false);
      }
    }

    if (hasStartedRef.current) return;

    hasStartedRef.current = true;
    startAndLoadExam();
  }, [examId, router]);

  // STEP 2: MediaPipe webcam face detection
  useEffect(() => {
    if (!examReady || isSubmitted) return;

    let cancelled = false;
    let stream: MediaStream | null = null;
    let detector: any = null;
    let faceLandmarker: any = null;
    let animationFrameId: number | null = null;
    let lastDetectionTime = 0;

    async function startFaceDetection() {
      try {
        if (!navigator.mediaDevices?.getUserMedia) {
          throw new Error(
            "Your browser does not support webcam access."
          );
        }

        setCameraStatus("Requesting webcam permission...");

        stream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: "user",
            width: { ideal: 640 },
            height: { ideal: 480 },
          },
          audio: false,
        });

        if (cancelled) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }

        const video = videoRef.current;

        if (!video) {
          throw new Error("Webcam video element is unavailable.");
        }

        video.srcObject = stream;
        await video.play();

        if (cancelled) return;

        setCameraStatus("Loading face detection model...");

        const visionModule = await import("@mediapipe/tasks-vision");

        if (cancelled) return;

        const vision = await visionModule.FilesetResolver.forVisionTasks(
          "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.2.3/wasm"
        );

        if (cancelled) return;

        detector = await visionModule.FaceDetector.createFromOptions(
          vision,
          {
            baseOptions: {
              modelAssetPath:
                "https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite",
            },
            runningMode: "VIDEO",
            minDetectionConfidence: 0.5,
          }
        );

        // Initialize FaceLandmarker for gaze tracking
        faceLandmarker =
          await visionModule.FaceLandmarker.createFromOptions(
            vision,
            {
              baseOptions: {
                modelAssetPath:
                  "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
              },
              runningMode: "VIDEO",
              numFaces: 1,
              minFaceDetectionConfidence: 0.5,
              minFacePresenceConfidence: 0.5,
              minTrackingConfidence: 0.5,
            }
          );

        if (cancelled) {
          detector.close();
          faceLandmarker.close();
          return;
        }

        setCameraStatus("Camera active - face detection running");

        const detectFaces = () => {
          if (cancelled) return;

          const currentVideo = videoRef.current;

          if (
            currentVideo &&
            detector &&
            currentVideo.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA
          ) {
            const now = performance.now();

            if (now - lastDetectionTime >= 200) {
              lastDetectionTime = now;

              try {
                const results = detector.detectForVideo(
                  currentVideo,
                  now
                );

                const detectedCount = results.detections.length;

                faceCountRef.current = detectedCount;

                setFaceCount((previous) =>
                  previous === detectedCount
                    ? previous
                    : detectedCount
                );

                // Show a warning when no face or multiple faces are detected.
                if (detectedCount === 0 || detectedCount > 1) {
                  if (!faceWarningShownRef.current) {
                    faceWarningShownRef.current = true;
                    setFaceWarning(true);
                  }
                } else {
                  faceWarningShownRef.current = false;
                  setFaceWarning(false);
                }

                // Detect facial landmarks and estimate gaze direction
                try {
                  const gazeResults = faceLandmarker.detectForVideo(
                    currentVideo,
                    now
                  );

                  if (
                    gazeResults.faceLandmarks &&
                    gazeResults.faceLandmarks.length > 0
                  ) {
                    const direction = estimateGazeDirection(
                      gazeResults.faceLandmarks[0]
                    );

                    gazeDirectionRef.current = direction;

                    setGazeDirection((previous) =>
                      previous === direction ? previous : direction
                    );
                  } else {
                    gazeDirectionRef.current = "unknown";
                    setGazeDirection("unknown");
                  }
                } catch (gazeError) {
                  console.error("Gaze detection error:", gazeError);

                  gazeDirectionRef.current = "unknown";
                  setGazeDirection("unknown");
                }
              } catch (detectionError) {
                console.error(
                  "Face detection error:",
                  detectionError
                );

                faceCountRef.current = null;
                setFaceCount(null);
                setCameraStatus("Face detection error");
              }
            }
          }

          animationFrameId = requestAnimationFrame(detectFaces);
        };

        detectFaces();
      } catch (err) {
        console.error("Webcam initialization error:", err);

        faceCountRef.current = null;
        setFaceCount(null);

        setCameraStatus(
          err instanceof Error
            ? err.message
            : "Unable to initialize webcam."
        );
      }
    }

    startFaceDetection();

    return () => {
      cancelled = true;

      if (animationFrameId !== null) {
        cancelAnimationFrame(animationFrameId);
      }

      if (stream) {
        stream.getTracks().forEach((track) => track.stop());
      }

      if (detector) {
        detector.close();
      }

      if (faceLandmarker) {
        faceLandmarker.close();
      }

      if (videoRef.current) {
        videoRef.current.srcObject = null;
      }

      faceCountRef.current = null;
    };
  }, [examReady, isSubmitted]);

  // STEP 3: WebSocket-based browser and face monitoring
  useEffect(() => {
    if (!examReady || isSubmitted) return;

    const examToken = sessionStorage.getItem("exam_access_token");

    if (!examToken) {
      setProctorStatus("Authentication token unavailable");
      return;
    }

    const socket = new WebSocket(`${WS_URL}/proctor/ws`);

    proctorSocketRef.current = socket;

    let heartbeatInterval: ReturnType<typeof setInterval> | null = null;
    let active = true;
    let examTerminated = false;

    let lastHeartbeatTime = 0;
    const MIN_HEARTBEAT_GAP_MS = 1000;

    const sendHeartbeat = () => {
      if (!active || socket.readyState !== WebSocket.OPEN) {
        return;
      }

      const now = Date.now();

      if (now - lastHeartbeatTime < MIN_HEARTBEAT_GAP_MS) {
        return;
      }

      const signals: {
        tab_visible: boolean;
        window_focused: boolean;
        face_count?: number;
        gaze_direction?: string;
      } = {
        tab_visible: document.visibilityState === "visible",
        window_focused: document.hasFocus(),
        gaze_direction: gazeDirectionRef.current,
      };

      if (faceCountRef.current !== null) {
        signals.face_count = faceCountRef.current;
      }

      socket.send(
        JSON.stringify({
          type: "heartbeat",
          signals,
        })
      );

      lastHeartbeatTime = now;
    };

    socket.onopen = () => {
      if (!active) return;

      setProctorStatus("Authenticating...");

      socket.send(
        JSON.stringify({
          type: "authenticate",
          token: examToken,
        })
      );

      heartbeatInterval = setInterval(sendHeartbeat, 10000);
    };

    socket.onmessage = (event) => {
      if (!active) return;

      try {
        const data = JSON.parse(event.data);

        if (data.type === "authenticated") {
          setProctorStatus("Monitoring active");
        } else if (data.type === "heartbeat_ack") {
          setProctorStatus("Monitoring active");

          if (typeof data.tab_switch_count === "number") {
            setTabSwitchCount(data.tab_switch_count);
          }

          if (
            typeof data.max_tab_switch_warnings === "number" &&
            data.max_tab_switch_warnings > 0
          ) {
            setMaxTabSwitchWarnings(
              data.max_tab_switch_warnings
            );
          }
        } else if (data.type === "exam_terminated") {
          examTerminated = true;

          const reason =
            data.reason ||
            data.message ||
            "Exam stopped automatically due to tab switches.";

          setTerminationReason(reason);
          setAutoSubmitMessage(reason);
          setProctorStatus("Exam automatically terminated");

          if (typeof data.tab_switch_count === "number") {
            setTabSwitchCount(data.tab_switch_count);
          }

          if (
            typeof data.max_tab_switch_warnings === "number" &&
            data.max_tab_switch_warnings > 0
          ) {
            setMaxTabSwitchWarnings(
              data.max_tab_switch_warnings
            );
          }

          // The backend has already submitted the exam.
          // Do not send another submission request.
          submissionLockRef.current = true;
          hasAutoSubmittedRef.current = true;

          setSubmitting(false);
          setSubmissionError("");

          if (data.submission) {
            setSubmissionResult({
              message: data.message || reason,
              session_id: data.submission.session_id,
              total_marks: data.submission.total_marks,
              obtained_marks: data.submission.obtained_marks,
              evaluation_status:
                data.submission.evaluation_status,
            });
          }

          setIsSubmitted(true);

          sessionStorage.removeItem("exam_access_token");
          sessionStorage.removeItem("current_exam_id");
          sessionStorage.removeItem("exam_session_id");

          socket.close();
        } else if (data.type === "error") {
          setProctorStatus("Monitoring warning");
        }
      } catch (messageError) {
        console.error("Proctoring message error:", messageError);
        setProctorStatus("Monitoring active");
      }
    };

    socket.onerror = () => {
      if (active && !examTerminated) {
        setProctorStatus("Monitoring connection error");
      }
    };

    socket.onclose = () => {
      if (active && !examTerminated) {
        setProctorStatus("Monitoring disconnected");
      }
    };

    document.addEventListener("visibilitychange", sendHeartbeat);
    window.addEventListener("focus", sendHeartbeat);
    window.addEventListener("blur", sendHeartbeat);

    return () => {
      active = false;

      if (heartbeatInterval !== null) {
        clearInterval(heartbeatInterval);
      }

      document.removeEventListener("visibilitychange", sendHeartbeat);
      window.removeEventListener("focus", sendHeartbeat);
      window.removeEventListener("blur", sendHeartbeat);

      if (socket.readyState !== WebSocket.CLOSED) {
        socket.close();
      }

      if (proctorSocketRef.current === socket) {
        proctorSocketRef.current = null;
      }
    };
  }, [examReady, isSubmitted]);

  // STEP 4: Countdown timer
  useEffect(() => {
    if (timerLoading || remainingSeconds <= 0 || isSubmitted) {
      return;
    }

    const timer = setInterval(() => {
      setRemainingSeconds((previous) =>
        Math.max(0, previous - 1)
      );
    }, 1000);

    return () => clearInterval(timer);
  }, [timerLoading, remainingSeconds, isSubmitted]);

  // STEP 5: Select MCQ or multi-select options
  function handleOptionSelect(
    question: Question,
    optionId: number
  ) {
    if (isSubmitted || remainingSeconds <= 0) return;

    const type = question.question_type.toLowerCase();

    setSelectedOptions((previous) => {
      const current = previous[question.id] || [];

      if (type === "mcq") {
        return {
          ...previous,
          [question.id]: [optionId],
        };
      }

      if (type === "multi_select") {
        const updated = current.includes(optionId)
          ? current.filter((id) => id !== optionId)
          : [...current, optionId];

        return {
          ...previous,
          [question.id]: updated,
        };
      }

      return previous;
    });

    setAnswerStatus((previous) => ({
      ...previous,
      [question.id]: "",
    }));
  }

  // STEP 6: Save MCQ and multi-select answers
  async function handleSaveAnswer(question: Question) {
    if (isSubmitted || remainingSeconds <= 0) return;

    const selected = selectedOptions[question.id] || [];

    if (selected.length === 0) {
      setAnswerStatus((previous) => ({
        ...previous,
        [question.id]: "Please select an option first.",
      }));
      return;
    }

    const examToken = sessionStorage.getItem("exam_access_token");

    if (!examToken) {
      setAnswerStatus((previous) => ({
        ...previous,
        [question.id]: "Exam session expired. Please log in again.",
      }));
      return;
    }

    setSaving((previous) => ({
      ...previous,
      [question.id]: true,
    }));

    setAnswerStatus((previous) => ({
      ...previous,
      [question.id]: "",
    }));

    try {
      const response = await fetch(
        `${API_BASE_URL}/answers/${question.id}`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${examToken}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            answer_text: null,
            selected_options: selected,
          }),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Unable to save answer."
        );
      }

      setAnswerStatus((previous) => ({
        ...previous,
        [question.id]: "Answer saved successfully!",
      }));
    } catch (err) {
      setAnswerStatus((previous) => ({
        ...previous,
        [question.id]:
          err instanceof Error
            ? err.message
            : "Unable to save answer.",
      }));
    } finally {
      setSaving((previous) => ({
        ...previous,
        [question.id]: false,
      }));
    }
  }

  // STEP 7: Save short-answer and long-answer responses
  async function handleSaveTextAnswer(question: Question) {
    if (isSubmitted || remainingSeconds <= 0) return;

    const answer = textAnswers[question.id] || "";

    if (!answer.trim()) {
      setAnswerStatus((previous) => ({
        ...previous,
        [question.id]: "Please enter your answer first.",
      }));
      return;
    }

    const examToken = sessionStorage.getItem("exam_access_token");

    if (!examToken) {
      setAnswerStatus((previous) => ({
        ...previous,
        [question.id]: "Exam session expired. Please log in again.",
      }));
      return;
    }

    setSaving((previous) => ({
      ...previous,
      [question.id]: true,
    }));

    setAnswerStatus((previous) => ({
      ...previous,
      [question.id]: "",
    }));

    try {
      const response = await fetch(
        `${API_BASE_URL}/answers/${question.id}`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${examToken}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            answer_text: answer.trim(),
            selected_options: [],
          }),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Unable to save answer."
        );
      }

      setAnswerStatus((previous) => ({
        ...previous,
        [question.id]: "Answer saved successfully!",
      }));
    } catch (err) {
      setAnswerStatus((previous) => ({
        ...previous,
        [question.id]:
          err instanceof Error
            ? err.message
            : "Unable to save answer.",
      }));
    } finally {
      setSaving((previous) => ({
        ...previous,
        [question.id]: false,
      }));
    }
  }

  // STEP 8: Upload image answer
  async function handleImageUpload(questionId: number) {
    if (isSubmitted || remainingSeconds <= 0) return;

    const file = selectedFiles[questionId];

    if (!file) {
      setUploadStatus((previous) => ({
        ...previous,
        [questionId]: "Please select an image first.",
      }));
      return;
    }

    const allowedTypes = [
      "image/jpeg",
      "image/png",
      "image/webp",
    ];

    if (!allowedTypes.includes(file.type)) {
      setUploadStatus((previous) => ({
        ...previous,
        [questionId]: "Only JPG, PNG and WEBP images are allowed.",
      }));
      return;
    }

    if (file.size > 5 * 1024 * 1024) {
      setUploadStatus((previous) => ({
        ...previous,
        [questionId]: "Image size must be less than 5 MB.",
      }));
      return;
    }

    const examToken = sessionStorage.getItem("exam_access_token");

    if (!examToken) {
      setUploadStatus((previous) => ({
        ...previous,
        [questionId]: "Exam session expired. Please log in again.",
      }));
      return;
    }

    setUploading((previous) => ({
      ...previous,
      [questionId]: true,
    }));

    setUploadStatus((previous) => ({
      ...previous,
      [questionId]: "",
    }));

    try {
      const formData = new FormData();
      formData.append("file", file);

      const response = await fetch(
        `${API_BASE_URL}/answers/${questionId}/upload-image`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${examToken}`,
          },
          body: formData,
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Image upload failed."
        );
      }

      setUploadStatus((previous) => ({
        ...previous,
        [questionId]: "Image uploaded successfully!",
      }));
    } catch (err) {
      setUploadStatus((previous) => ({
        ...previous,
        [questionId]:
          err instanceof Error
            ? err.message
            : "Upload failed.",
      }));
    } finally {
      setUploading((previous) => ({
        ...previous,
        [questionId]: false,
      }));
    }
  }

  // STEP 9: Final exam submission
  async function handleSubmitExam(isAutomatic = false) {
    if (
      isSubmitted ||
      submissionLockRef.current
    ) {
      return;
    }

    if (!isAutomatic) {
      const hasSavingAnswers = Object.values(saving).some(Boolean);
      const hasUploadingImages = Object.values(uploading).some(Boolean);

      if (hasSavingAnswers || hasUploadingImages) {
        setSubmissionError(
          "Please wait until all answer saving and image uploads are finished."
        );
        return;
      }

      const confirmed = window.confirm(
        "Are you sure you want to submit your examination? You cannot change your answers after submission."
      );

      if (!confirmed) return;
    }

    const examToken = sessionStorage.getItem("exam_access_token");

    if (!examToken) {
      setSubmissionError(
        "Exam access token is missing. The exam may already have been submitted by the server. Please check your result or contact your examiner."
      );
      return;
    }

    submissionLockRef.current = true;

    setSubmitting(true);
    setSubmissionError("");

    if (isAutomatic) {
      setAutoSubmitMessage(
        "Time is over! Automatically submitting your examination..."
      );
    }

    try {
      const response = await fetch(
        `${API_BASE_URL}/answers/submit`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${examToken}`,
            "Content-Type": "application/json",
          },
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Unable to submit examination."
        );
      }

      setSubmissionResult(data as SubmissionResult);
      setIsSubmitted(true);
      setAutoSubmitMessage("");

      sessionStorage.removeItem("exam_access_token");
      sessionStorage.removeItem("current_exam_id");
      sessionStorage.removeItem("exam_session_id");
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : "Something went wrong while submitting.";

      setSubmissionError(message);

      if (isAutomatic) {
        setAutoSubmitMessage(
          "Automatic submission could not be confirmed. Please contact your examiner."
        );
      }

      submissionLockRef.current = false;
    } finally {
      setSubmitting(false);
    }
  }

  // STEP 10: Automatically submit when timer reaches zero
  useEffect(() => {
    if (
      timerLoading ||
      remainingSeconds > 0 ||
      isSubmitted ||
      submitting ||
      hasAutoSubmittedRef.current
    ) {
      return;
    }

    hasAutoSubmittedRef.current = true;
    handleSubmitExam(true);
  }, [
    remainingSeconds,
    timerLoading,
    isSubmitted,
    submitting,
  ]);

  // Loading screen
  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-100">
        <div className="rounded-xl bg-white p-8 text-center shadow">
          <p className="text-lg font-semibold text-indigo-700">
            Starting your examination...
          </p>

          <p className="mt-2 text-sm text-slate-500">
            Preparing your questions. Please wait.
          </p>
        </div>
      </main>
    );
  }

  // Error screen
  if (error) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-100 p-6">
        <div className="rounded-xl bg-white p-8 shadow">
          <h2 className="text-xl font-bold text-red-600">
            Unable to Start Exam
          </h2>

          <p className="mt-3 text-slate-600">
            {error}
          </p>

          <button
            onClick={() => router.push("/student/dashboard")}
            className="mt-5 rounded-lg bg-indigo-700 px-5 py-2 text-white"
          >
            Back to Dashboard
          </button>
        </div>
      </main>
    );
  }

  // Main examination interface
  return (
    <main className="min-h-screen bg-slate-100">
      {/* AI Proctoring Warning Modal */}
      {faceWarning && !isSubmitted && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/60 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 text-center shadow-2xl">
            <div className="mb-4 text-5xl">âš ï¸</div>

            <h2 className="text-xl font-bold text-red-600">
              Proctoring Warning
            </h2>

            <p className="mt-3 text-slate-700">
              {faceCount === 0
                ? "Your face is not visible. Please stay in front of the webcam."
                : "Multiple faces detected. Only the registered candidate should be visible."}
            </p>

            <button
              type="button"
              onClick={() => setFaceWarning(false)}
              className="mt-6 rounded-lg bg-indigo-600 px-6 py-3 font-semibold text-white hover:bg-indigo-700"
            >
              I Understand
            </button>
          </div>
        </div>
      )}

      {/* Navigation bar */}
      <nav className="flex items-center justify-between bg-indigo-700 px-8 py-5 text-white">
        <h1 className="text-2xl font-bold">
          ExamAI
        </h1>

        <div className="text-right">
          <p className="text-sm">
            Duration: {duration} minutes
          </p>

          <p
            className={`mt-1 text-xl font-bold ${
              timerLoading
                ? "text-white"
                : remainingSeconds <= 60
                ? "text-red-300"
                : remainingSeconds <= 300
                ? "text-amber-300"
                : "text-white"
            }`}
          >
            {timerLoading
              ? "Loading timer..."
              : `${Math.floor(remainingSeconds / 60)
                  .toString()
                  .padStart(2, "0")}:${(remainingSeconds % 60)
                  .toString()
                  .padStart(2, "0")}`}
          </p>
        </div>
      </nav>

      {/* Examination details */}
      <div className="mx-auto max-w-4xl p-6">
        <h2 className="text-3xl font-bold text-slate-800">
          {subject} Examination
        </h2>

        <p className="mt-2 text-slate-500">
          Total Questions: {questions.length}
        </p>

        {/* Webcam and face monitoring panel */}
        {!isSubmitted && (
          <div className="mt-6 rounded-xl border border-indigo-200 bg-white p-5 shadow">

            {/* Tab-switch counter */}
            <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 p-4">
              <div className="flex items-center justify-between gap-3">
                <span className="font-semibold text-slate-800">
                  Tab switches
                </span>

                <span className="text-lg font-bold text-amber-700">
                  {tabSwitchCount}/{maxTabSwitchWarnings}
                </span>
              </div>

              <p className="mt-1 text-sm text-slate-600">
                Switching away from the examination tab is monitored.
              </p>

              {tabSwitchCount > 0 &&
                tabSwitchCount < maxTabSwitchWarnings && (
                  <p className="mt-2 font-semibold text-amber-700">
                    Warning: You have switched tabs {tabSwitchCount} time(s).
                    The examination will automatically stop after{" "}
                    {maxTabSwitchWarnings} switches.
                  </p>
                )}

              {tabSwitchCount >= maxTabSwitchWarnings && (
                <p className="mt-2 font-semibold text-red-700">
                  Maximum tab-switch limit reached. Your examination is being stopped.
                </p>
              )}
            </div>

            {/* Persistent multiple-face warning */}
            {faceCount !== null && faceCount > 1 && (
              <div className="mb-4 rounded-lg border-2 border-red-400 bg-red-50 p-4">
                <p className="font-bold text-red-700">
                  âš  Multiple Faces Detected
                </p>

                <p className="mt-1 text-sm text-red-700">
                  Only the registered candidate should be visible.
                  Please ensure no other person is in front of the webcam.
                </p>
              </div>
            )}

            {/* Persistent no-face warning */}
            {faceCount === 0 && (
              <div className="mb-4 rounded-lg border border-amber-300 bg-amber-50 p-4">
                <p className="font-bold text-amber-700">
                  âš  Face Not Detected
                </p>

                <p className="mt-1 text-sm text-amber-700">
                  Please stay in front of the webcam during your examination.
                </p>
              </div>
            )}

            <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h3 className="font-bold text-slate-800">
                  AI Proctoring - Face Monitoring
                </h3>

                <p className="mt-1 text-sm text-slate-500">
                  Your webcam is used to detect face presence during the examination.
                </p>

                <p className="mt-3 text-sm font-semibold text-indigo-700">
                  Camera: {cameraStatus}
                </p>

                <p className="mt-1 text-sm font-semibold text-slate-700">
                  Faces detected:{" "}
                  {faceCount === null
                    ? "Waiting for detection..."
                    : faceCount}
                </p>

                <p className="mt-1 text-sm font-semibold text-indigo-700">
                  Gaze direction: {gazeDirection}
                </p>

                <p className="mt-1 text-sm text-slate-500">
                  Proctoring connection: {proctorStatus}
                </p>
              </div>

              <div className="w-full overflow-hidden rounded-lg bg-slate-900 sm:w-48">
                <video
                  ref={videoRef}
                  autoPlay
                  muted
                  playsInline
                  className="aspect-video w-full object-cover"
                />
              </div>
            </div>
          </div>
        )}

        {/* Question navigation panel */}
        {!isSubmitted && questions.length > 0 && (
          <section className="mt-6 rounded-2xl border border-slate-200 bg-white p-5 shadow">
            <h3 className="text-lg font-bold text-slate-800">
              Question Navigation
            </h3>

            <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div className="rounded-lg bg-green-50 p-3 text-center">
                <p className="text-2xl font-bold text-green-700">
                  {questions.filter(isQuestionAnswered).length}
                </p>
                <p className="text-sm text-green-700">Answered</p>
              </div>

              <div className="rounded-lg bg-slate-100 p-3 text-center">
                <p className="text-2xl font-bold text-slate-700">
                  {questions.filter((question) => !isQuestionAnswered(question)).length}
                </p>
                <p className="text-sm text-slate-600">Unanswered</p>
              </div>

              <div className="rounded-lg bg-amber-50 p-3 text-center">
                <p className="text-2xl font-bold text-amber-700">
                  {questions.filter((question) => flaggedQuestions[question.id]).length}
                </p>
                <p className="text-sm text-amber-700">Flagged</p>
              </div>
            </div>

            <div className="mt-5 flex flex-wrap gap-3">
              {questions.map((question, index) => {
                const answered = isQuestionAnswered(question);
                const flagged = Boolean(flaggedQuestions[question.id]);

                return (
                  <button
                    key={question.id}
                    type="button"
                    onClick={() => goToQuestion(question.id)}
                    className={`flex h-14 min-w-14 flex-col items-center justify-center rounded-lg border-2 px-3 transition hover:scale-105 ${
                      flagged
                        ? "border-amber-500 bg-amber-100 text-amber-800"
                        : answered
                        ? "border-green-500 bg-green-100 text-green-800"
                        : "border-slate-300 bg-slate-100 text-slate-700"
                    }`}
                    title={
                      flagged
                        ? "Flagged for review"
                        : answered
                        ? "Answered"
                        : "Unanswered"
                    }
                  >
                    <span className="font-bold">{index + 1}</span>
                    <span className="text-[10px]">
                      {flagged ? "Flagged" : answered ? "Answered" : "Pending"}
                    </span>
                  </button>
                );
              })}
            </div>

            <div className="mt-4 flex flex-wrap gap-4 text-xs text-slate-600">
              <span className="flex items-center gap-2">
                <span className="h-3 w-3 rounded bg-green-500"></span>
                Answered
              </span>

              <span className="flex items-center gap-2">
                <span className="h-3 w-3 rounded bg-slate-300"></span>
                Unanswered
              </span>

              <span className="flex items-center gap-2">
                <span className="h-3 w-3 rounded bg-amber-500"></span>
                Flagged
              </span>
            </div>
          </section>
        )}

        {/* Submission result */}
        {isSubmitted && (submissionResult || terminationReason) && (
          <div className="mt-8 rounded-2xl border border-green-200 bg-white p-8 shadow">
            <div className="text-center">
              <div className={`mx-auto flex h-16 w-16 items-center justify-center rounded-full text-3xl ${
                terminationReason
                  ? "bg-red-100 text-red-700"
                  : "bg-green-100 text-green-700"
              }`}>
                {terminationReason ? "!" : "âœ“"}
              </div>

              <h2 className={`mt-4 text-2xl font-bold ${
                terminationReason
                  ? "text-red-700"
                  : "text-green-700"
              }`}>
                {terminationReason
                  ? "Examination Stopped Automatically"
                  : "Examination Submitted Successfully!"}
              </h2>

              <p className="mt-2 text-slate-600">
                {terminationReason
                  ? "Your examination was automatically submitted by the proctoring system."
                  : "Your examination has been submitted."}
              </p>
            </div>

            {terminationReason && (
              <div className="mt-5 rounded-xl border border-red-300 bg-red-50 p-4 text-center">
                <p className="font-semibold text-red-700">
                  Reason for termination
                </p>

                <p className="mt-2 text-sm text-red-700">
                  {terminationReason}
                </p>
              </div>
            )}

            {submissionResult && (
              <>
                <div className="mt-8 grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div className="rounded-xl bg-indigo-50 p-5 text-center">
                    <p className="text-sm text-slate-600">
                      Total Marks
                    </p>

                    <p className="mt-2 text-3xl font-bold text-indigo-700">
                      {submissionResult.total_marks}
                    </p>
                  </div>

                  <div className="rounded-xl bg-green-50 p-5 text-center">
                    <p className="text-sm text-slate-600">
                      Obtained Marks
                    </p>

                    <p className="mt-2 text-3xl font-bold text-green-700">
                      {submissionResult.obtained_marks}
                    </p>
                  </div>
                </div>

                <div className="mt-5 rounded-xl bg-slate-50 p-4 text-center">
                  <p className="text-sm text-slate-500">
                    Evaluation Status
                  </p>

                  <p className="mt-1 font-semibold text-slate-800">
                    {submissionResult.evaluation_status}
                  </p>
                </div>

                <p className="mt-5 text-center text-sm text-slate-500">
                  Session ID: {submissionResult.session_id}
                </p>
              </>
            )}

            <button
              type="button"
              onClick={() => router.push("/student/dashboard")}
              className="mt-6 w-full rounded-lg bg-indigo-700 px-6 py-3 font-semibold text-white hover:bg-indigo-800"
            >
              Back to Dashboard
            </button>
          </div>
        )}

        {/* Questions */}
        {!isSubmitted && (
          <>
            {questions.length === 0 ? (
              <p className="mt-8 rounded-xl bg-white p-6 text-slate-600">
                No questions are assigned to this examination.
              </p>
            ) : (
              <div className="mt-8 space-y-6">
                {questions.map((question, index) => {
                  const type = question.question_type.toLowerCase();
                  const selected = selectedOptions[question.id] || [];

                  return (
                    <div
                      key={question.id}
                      id={`question-${question.id}`}
                      className="scroll-mt-6 rounded-2xl bg-white p-6 shadow"
                    >
                      <div className="flex justify-between gap-4">
                        <h3 className="text-lg font-semibold text-slate-800">
                          Question {index + 1}
                        </h3>

                        <button
                          type="button"
                          onClick={() => toggleFlagQuestion(question.id)}
                          disabled={remainingSeconds <= 0}
                          className={`rounded-lg px-3 py-1 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-50 ${
                            flaggedQuestions[question.id]
                              ? "bg-amber-100 text-amber-800"
                              : "bg-slate-100 text-slate-700 hover:bg-amber-50"
                          }`}
                        >
                          {flaggedQuestions[question.id]
                            ? "Unflag Question"
                            : "Flag for Review"}
                        </button>

                        <span className="text-sm font-semibold text-indigo-700">
                          {question.marks} Marks
                        </span>
                      </div>

                      <p className="mt-4 text-slate-700">
                        {question.question_text}
                      </p>

                      <p className="mt-3 text-xs text-slate-400">
                        {question.difficulty} | {question.question_type}
                      </p>

                      {/* MCQ and multi-select options */}
                      {(type === "mcq" || type === "multi_select") && (
                        <div className="mt-5 space-y-3">
                          <p className="text-sm font-semibold text-slate-600">
                            {type === "mcq"
                              ? "Select one option:"
                              : "Select all applicable options:"}
                          </p>

                          {question.options.map((option) => {
                            const isSelected = selected.includes(option.id);

                            return (
                              <label
                                key={option.id}
                                className={`flex cursor-pointer items-center gap-3 rounded-lg border p-4 transition ${
                                  isSelected
                                    ? "border-indigo-600 bg-indigo-50"
                                    : "border-slate-200 hover:border-indigo-300"
                                }`}
                              >
                                <input
                                  type={
                                    type === "mcq" ? "radio" : "checkbox"
                                  }
                                  name={`question-${question.id}`}
                                  checked={isSelected}
                                  disabled={remainingSeconds <= 0}
                                  onChange={() =>
                                    handleOptionSelect(question, option.id)
                                  }
                                  className="h-4 w-4 accent-indigo-700"
                                />

                                <span className="text-slate-700">
                                  {option.option_text}
                                </span>
                              </label>
                            );
                          })}

                          <button
                            type="button"
                            onClick={() => handleSaveAnswer(question)}
                            disabled={
                              saving[question.id] ||
                              remainingSeconds <= 0
                            }
                            className="mt-3 rounded-lg bg-indigo-700 px-5 py-2 font-semibold text-white hover:bg-indigo-800 disabled:bg-slate-400"
                          >
                            {saving[question.id]
                              ? "Saving..."
                              : "Save Answer"}
                          </button>

                          {answerStatus[question.id] && (
                            <p
                              className={`mt-2 text-sm font-semibold ${
                                answerStatus[question.id].includes("successfully")
                                  ? "text-green-700"
                                  : "text-red-600"
                              }`}
                            >
                              {answerStatus[question.id]}
                            </p>
                          )}
                        </div>
                      )}

                      {/* Short-answer and long-answer section */}
                      {(type === "short_answer" || type === "long_answer") && (
                        <div className="mt-6">
                          <label className="mb-2 block font-semibold text-slate-700">
                            {type === "short_answer"
                              ? "Enter your short answer:"
                              : "Enter your detailed answer:"}
                          </label>

                          <textarea
                            value={textAnswers[question.id] || ""}
                            disabled={remainingSeconds <= 0}
                            onChange={(event) => {
                              setTextAnswers((previous) => ({
                                ...previous,
                                [question.id]: event.target.value,
                              }));

                              setAnswerStatus((previous) => ({
                                ...previous,
                                [question.id]: "",
                              }));
                            }}
                            placeholder={
                              type === "short_answer"
                                ? "Write your answer here..."
                                : "Write your detailed answer here..."
                            }
                            rows={type === "short_answer" ? 4 : 8}
                            className="w-full rounded-xl border border-slate-300 p-4 text-slate-700 outline-none focus:border-indigo-600 focus:ring-2 focus:ring-indigo-100 disabled:bg-slate-100"
                          />

                          <p className="mt-2 text-sm text-slate-500">
                            Words: {(textAnswers[question.id] || "")
                              .trim()
                              .split(/\s+/)
                              .filter(Boolean).length}
                          </p>

                          <button
                            type="button"
                            onClick={() => handleSaveTextAnswer(question)}
                            disabled={
                              saving[question.id] ||
                              remainingSeconds <= 0
                            }
                            className="mt-3 rounded-lg bg-indigo-700 px-5 py-2 font-semibold text-white hover:bg-indigo-800 disabled:bg-slate-400"
                          >
                            {saving[question.id]
                              ? "Saving..."
                              : "Save Answer"}
                          </button>

                          {answerStatus[question.id] && (
                            <p
                              className={`mt-3 text-sm font-semibold ${
                                answerStatus[question.id].includes("successfully")
                                  ? "text-green-700"
                                  : "text-red-600"
                              }`}
                            >
                              {answerStatus[question.id]}
                            </p>
                          )}
                        </div>
                      )}

                      {/* Image upload section */}
                      {type === "image_upload" && (
                        <div
                          className="mt-6 rounded-xl border-2 border-dashed border-indigo-300 bg-indigo-50 p-5"
                          onDragOver={(event) => event.preventDefault()}
                          onDrop={(event) => {
                            event.preventDefault();
                            const file = event.dataTransfer.files?.[0] || null;
                            handleImageSelection(question.id, file);
                          }}
                        >
                          <h4 className="font-semibold text-indigo-800">
                            Upload Your Answer
                          </h4>

                          <p className="mt-2 text-sm text-slate-600">
                            Drag and drop your answer image here, or select an image from your device.
                          </p>

                          <label className="mt-4 flex cursor-pointer flex-col items-center justify-center rounded-lg border border-indigo-300 bg-white p-6 text-center hover:bg-indigo-100">
                            <span className="font-semibold text-indigo-700">
                              Choose Image / Use Camera
                            </span>

                            <span className="mt-1 text-xs text-slate-500">
                              JPG, PNG or WEBP - Maximum 5 MB
                            </span>

                            <input
                              type="file"
                              accept="image/jpeg,image/png,image/webp"
                              capture="environment"
                              disabled={remainingSeconds <= 0}
                              className="mt-3 block w-full text-sm"
                              onChange={(event) => {
                                const file = event.target.files?.[0] || null;
                                handleImageSelection(question.id, file);
                                event.target.value = "";
                              }}
                            />
                          </label>

                          {selectedFiles[question.id] && (
                            <div className="mt-4 rounded-lg border border-indigo-200 bg-white p-3">
                              <p className="text-sm font-semibold text-slate-700">
                                Selected: {selectedFiles[question.id]?.name}
                              </p>

                              {previewUrls[question.id] && (
                                <img
                                  src={previewUrls[question.id]}
                                  alt="Selected answer preview"
                                  className="mt-3 max-h-64 w-full rounded-lg border border-slate-200 object-contain"
                                />
                              )}

                              <button
                                type="button"
                                disabled={uploading[question.id]}
                                onClick={() => removeSelectedImage(question.id)}
                                className="mt-3 rounded-lg border border-red-300 px-3 py-1 text-sm font-semibold text-red-600 hover:bg-red-50 disabled:opacity-50"
                              >
                                Remove / Choose Another
                              </button>
                            </div>
                          )}

                          <button
                            type="button"
                            disabled={
                              !selectedFiles[question.id] ||
                              uploading[question.id] ||
                              remainingSeconds <= 0
                            }
                            onClick={() => handleImageUpload(question.id)}
                            className="mt-4 rounded-lg bg-indigo-700 px-5 py-2 font-semibold text-white hover:bg-indigo-800 disabled:cursor-not-allowed disabled:bg-slate-400"
                          >
                            {uploading[question.id]
                              ? "Uploading..."
                              : "Upload Image"}
                          </button>

                          {uploadStatus[question.id] && (
                            <p
                              className={`mt-3 text-sm font-semibold ${
                                uploadStatus[question.id].includes("successfully")
                                  ? "text-green-700"
                                  : "text-red-600"
                              }`}
                            >
                              {uploadStatus[question.id]}
                            </p>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}

            {/* Automatic submission message */}
            {autoSubmitMessage && (
              <div className="mt-6 rounded-xl border border-amber-300 bg-amber-50 p-4 text-center">
                <p className="font-semibold text-amber-800">
                  {autoSubmitMessage}
                </p>
              </div>
            )}

            {/* Final Submit Exam section */}
            <div className="mt-10 rounded-2xl border border-slate-200 bg-white p-6 shadow">
              <h3 className="text-xl font-bold text-slate-800">
                Finish Examination
              </h3>

              <p className="mt-2 text-sm text-slate-600">
                Make sure you have saved all your answers and uploaded all required images before submitting.
              </p>

              {submissionError && (
                <p className="mt-4 rounded-lg bg-red-50 p-3 text-sm font-semibold text-red-700">
                  {submissionError}
                </p>
              )}

              <button
                type="button"
                onClick={() => handleSubmitExam(false)}
                disabled={
                  submitting ||
                  questions.length === 0 ||
                  remainingSeconds <= 0
                }
                className="mt-5 w-full rounded-xl bg-red-600 px-6 py-3 font-bold text-white transition hover:bg-red-700 disabled:cursor-not-allowed disabled:bg-slate-400"
              >
                {submitting
                  ? "Submitting Examination..."
                  : remainingSeconds <= 0
                  ? "Time Over"
                  : "Submit Exam"}
              </button>

              <p className="mt-3 text-center text-xs text-slate-500">
                Submission is final. You cannot change your answers afterwards.
              </p>
            </div>
          </>
        )}
      </div>
    </main>
  );
}

