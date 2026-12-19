
import random
from collections import deque

from models.question import Question


def randomize_questions(question_ids, exam_id, student_id):
    """
    Generate deterministic question order.
    The same exam and student always receive the same order.
    """

    questions = list(question_ids)

    seed_value = f"{exam_id}-{student_id}"

    rng = random.Random(seed_value)
    rng.shuffle(questions)

    return questions


def select_exam_questions(
    db,
    subject,
    difficulty_distribution,
    question_type_distribution
):
    """
    Select questions satisfying both difficulty and
    question-type distributions using capacity-based matching.
    """

    if not subject:
        raise ValueError(
            "Subject is required for automatic question selection"
        )

    if not difficulty_distribution or not question_type_distribution:
        raise ValueError(
            "Both difficulty and question-type distributions are required"
        )

    if any(count <= 0 for count in difficulty_distribution.values()):
        raise ValueError("Difficulty counts must be greater than zero")

    if any(count <= 0 for count in question_type_distribution.values()):
        raise ValueError("Question-type counts must be greater than zero")

    if sum(difficulty_distribution.values()) != sum(
        question_type_distribution.values()
    ):
        raise ValueError(
            "Total difficulty count must equal total question-type count"
        )

    difficulties = list(difficulty_distribution)
    question_types = list(question_type_distribution)

    # Fetch eligible questions
    candidates = db.query(Question).filter(
        Question.subject == subject,
        Question.is_active == True
    ).all()

    # Group candidates by difficulty and question type
    grouped = {}

    for difficulty in difficulties:
        for question_type in question_types:
            grouped[(difficulty, question_type)] = []

    for question in candidates:
        question_type = question.question_type.value

        key = (question.difficulty, question_type)

        if key in grouped:
            grouped[key].append(question)

    # Build a flow network
    source = "source"
    sink = "sink"

    capacity = {}
    original_capacity = {}
    graph = {}

    def add_edge(start, end, amount):
        graph.setdefault(start, []).append(end)
        graph.setdefault(end, []).append(start)

        capacity[(start, end)] = amount
        capacity[(end, start)] = 0

        original_capacity[(start, end)] = amount

    # Source -> difficulty
    for difficulty in difficulties:
        add_edge(
            source,
            ("difficulty", difficulty),
            difficulty_distribution[difficulty]
        )

    # Difficulty -> question type
    for difficulty in difficulties:
        for question_type in question_types:

            available = len(grouped[(difficulty, question_type)])

            add_edge(
                ("difficulty", difficulty),
                ("type", question_type),
                available
            )

    # Question type -> sink
    for question_type in question_types:
        add_edge(
            ("type", question_type),
            sink,
            question_type_distribution[question_type]
        )

    # Edmonds-Karp maximum flow
    max_flow = 0

    while True:
        parent = {source: None}
        queue = deque([source])

        while queue and sink not in parent:
            current = queue.popleft()

            for neighbor in graph.get(current, []):
                if (
                    neighbor not in parent
                    and capacity[(current, neighbor)] > 0
                ):
                    parent[neighbor] = current
                    queue.append(neighbor)

        if sink not in parent:
            break

        flow = float("inf")
        current = sink

        while current != source:
            previous = parent[current]
            flow = min(
                flow,
                capacity[(previous, current)]
            )
            current = previous

        current = sink

        while current != source:
            previous = parent[current]

            capacity[(previous, current)] -= flow
            capacity[(current, previous)] += flow

            current = previous

        max_flow += flow

    required_total = sum(difficulty_distribution.values())

    if max_flow != required_total:
        raise ValueError(
            "Not enough matching questions to satisfy both distributions"
        )

    # Select the required number of questions from each combination
    selected_questions = []

    for difficulty in difficulties:
        for question_type in question_types:

            start = ("difficulty", difficulty)
            end = ("type", question_type)

            selected_count = (
                original_capacity[(start, end)]
                - capacity[(start, end)]
            )

            if selected_count > 0:
                chosen = random.sample(
                    grouped[(difficulty, question_type)],
                    selected_count
                )

                selected_questions.extend(chosen)

    return selected_questions
