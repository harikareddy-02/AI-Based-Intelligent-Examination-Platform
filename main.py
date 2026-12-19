
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routes.question import router as question_router
from routes.auth import router as auth_router
from routes.answer import router as answer_router
from routes.exam import router as exam_router
from routes.proctor import router as proctor_router
from routes.grading import router as grading_router
from routes.result import router as result_router
from routes.ai_question import router as ai_question_router

from services.exam_scheduler import (
    start_exam_scheduler,
    stop_exam_scheduler
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    start_exam_scheduler()
    yield
    stop_exam_scheduler()


app = FastAPI(
    title="AI Intelligent Examination Platform",
    description="Online Examination and Automated Proctoring System",
    version="1.0",
    lifespan=lifespan
)

app.include_router(auth_router)
app.include_router(question_router)
app.include_router(exam_router)
app.include_router(answer_router)
app.include_router(proctor_router)
app.include_router(grading_router)
app.include_router(result_router)
app.include_router(ai_question_router)


@app.get("/")
def home():
    return {
        "message": "Welcome to AI Intelligent Examination Platform"
    }


@app.get("/health")
def health():
    return {
        "status": "Backend is running successfully"
    }


# CORS configuration for local and deployed frontend
allowed_origins = ["http://localhost:3000"]

frontend_urls = os.getenv("FRONTEND_URLS", "")

if frontend_urls:
    allowed_origins.extend(
        url.strip().rstrip("/")
        for url in frontend_urls.split(",")
        if url.strip()
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
