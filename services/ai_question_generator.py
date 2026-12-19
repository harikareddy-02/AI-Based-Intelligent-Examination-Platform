
import os
import json

from openai import OpenAI

from schemas.ai_question import (
    AIQuestionGenerationRequest,
    GeneratedQuestionBatch
)


def generate_questions(
    request: AIQuestionGenerationRequest
) -> GeneratedQuestionBatch:

    api_key = os.getenv("OPENAI_API_KEY")

    if not api_key:
        raise ValueError("OpenAI API key is not configured")

    client = OpenAI(api_key=api_key)

    prompt = f"""
    Generate exactly {request.number_of_questions} educational
    questions using the following details.

    Subject: {request.subject}
    Topic: {request.topic}
    Difficulty: {request.difficulty}
    Question Type: {request.question_type}
    Marks: {request.marks}

    Requirements:

    1. Questions must be technically accurate and relevant.
    2. Avoid duplicate questions.
    3. Use clear and grammatically correct language.
    4. Provide correct expected answers.
    5. Provide detailed model answers for subjective questions.
    6. For MCQ, generate at least 4 options with exactly
       one correct option.
    7. For multi_select, generate at least 4 options with
       at least 2 correct options.
    8. For short_answer and long_answer, return an empty
       options list.
    9. Include relevant subject tags.

    Return JSON in this exact structure:

    {{
        "questions": [
            {{
                "question_text": "Question here",
                "question_type": "{request.question_type}",
                "subject_tags": ["topic"],
                "expected_answer": "Correct answer",
                "model_answer": "Detailed answer",
                "options": [
                    {{
                        "option_text": "Option A",
                        "is_correct": true
                    }}
                ]
            }}
        ]
    }}
    """

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {
                "role": "system",
                "content": "You are an expert educational question generator. Generate accurate questions and follow the requested JSON structure."
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        response_format={"type": "json_object"},
        temperature=0.7
    )

    content = response.choices[0].message.content

    if not content:
        raise ValueError("OpenAI returned an empty response")

    generated_data = json.loads(content)

    result = GeneratedQuestionBatch.model_validate(
        generated_data
    )

    if len(result.questions) != request.number_of_questions:
        raise ValueError(
            "Generated question count does not match requested count"
        )

    return result
