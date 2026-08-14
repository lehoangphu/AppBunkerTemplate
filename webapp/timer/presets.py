"""The built-in chains, offered by purpose.

These ship in code rather than in the database for two reasons: they are the same for everybody, and
they must still be there when the database is not — a first-time visitor with no storage configured
should still be able to pick "Meditation" and press Start.

Every name is carried in both languages the page speaks. The client picks the field for the
language it is showing, so a preset never appears half-translated.
"""

from __future__ import annotations


def _round(count: int, work: int, rest: int, work_en: str, work_vi: str,
           rest_en: str, rest_vi: str) -> list[dict]:
    """Expand ``count`` work/rest rounds into flat steps.

    A chain is a flat list by design — it is what the user edits, drags and reorders — so interval
    training is expanded here rather than modelled as a loop the UI would have to explain.
    """
    steps: list[dict] = []
    for index in range(1, count + 1):
        steps.append({
            "labelEn": f"{work_en} {index}/{count}",
            "labelVi": f"{work_vi} {index}/{count}",
            "seconds": work,
        })
        if rest and index < count:
            steps.append({
                "labelEn": f"{rest_en} {index}/{count}",
                "labelVi": f"{rest_vi} {index}/{count}",
                "seconds": rest,
            })
    return steps


PRESETS: list[dict] = [
    {
        "id": "yoga",
        "nameEn": "Yoga flow",
        "nameVi": "Chuỗi yoga",
        "purposeEn": "Yoga",
        "purposeVi": "Yoga",
        "steps": [
            {"labelEn": "Warm up", "labelVi": "Khởi động", "seconds": 300},
            {"labelEn": "Sun salutations", "labelVi": "Chào mặt trời", "seconds": 600},
            {"labelEn": "Standing poses", "labelVi": "Tư thế đứng", "seconds": 600},
            {"labelEn": "Floor poses", "labelVi": "Tư thế sàn", "seconds": 480},
            {"labelEn": "Savasana", "labelVi": "Thư giãn cuối", "seconds": 300},
        ],
    },
    {
        "id": "meditation",
        "nameEn": "Meditation sit",
        "nameVi": "Buổi ngồi thiền",
        "purposeEn": "Meditation",
        "purposeVi": "Ngồi thiền",
        "steps": [
            {"labelEn": "Settle", "labelVi": "Ổn định", "seconds": 120},
            {"labelEn": "Breath counting", "labelVi": "Đếm hơi thở", "seconds": 300},
            {"labelEn": "Open awareness", "labelVi": "Quán chiếu", "seconds": 900},
            {"labelEn": "Close", "labelVi": "Kết thúc", "seconds": 180},
        ],
    },
    {
        "id": "pomodoro",
        "nameEn": "Pomodoro ×4",
        "nameVi": "Pomodoro ×4",
        "purposeEn": "Focus",
        "purposeVi": "Tập trung",
        "steps": _round(4, 1500, 300, "Focus", "Tập trung", "Break", "Nghỉ") + [
            {"labelEn": "Long break", "labelVi": "Nghỉ dài", "seconds": 900},
        ],
    },
    {
        "id": "tabata",
        "nameEn": "Tabata ×8",
        "nameVi": "Tabata ×8",
        "purposeEn": "Workout",
        "purposeVi": "Tập luyện",
        "steps": [
            {"labelEn": "Warm up", "labelVi": "Khởi động", "seconds": 180},
        ] + _round(8, 20, 10, "Work", "Gắng sức", "Rest", "Nghỉ") + [
            {"labelEn": "Cool down", "labelVi": "Thả lỏng", "seconds": 180},
        ],
    },
    {
        "id": "hiit",
        "nameEn": "HIIT ×6",
        "nameVi": "HIIT ×6",
        "purposeEn": "Workout",
        "purposeVi": "Tập luyện",
        "steps": [
            {"labelEn": "Warm up", "labelVi": "Khởi động", "seconds": 300},
        ] + _round(6, 40, 20, "Work", "Gắng sức", "Rest", "Nghỉ") + [
            {"labelEn": "Cool down", "labelVi": "Thả lỏng", "seconds": 300},
        ],
    },
    {
        "id": "stretch",
        "nameEn": "Evening stretch",
        "nameVi": "Giãn cơ buổi tối",
        "purposeEn": "Stretching",
        "purposeVi": "Giãn cơ",
        "steps": [
            {"labelEn": "Neck and shoulders", "labelVi": "Cổ và vai", "seconds": 120},
            {"labelEn": "Back", "labelVi": "Lưng", "seconds": 180},
            {"labelEn": "Hips", "labelVi": "Hông", "seconds": 180},
            {"labelEn": "Hamstrings", "labelVi": "Gân kheo", "seconds": 180},
            {"labelEn": "Calves", "labelVi": "Bắp chân", "seconds": 120},
        ],
    },
    {
        "id": "tea",
        "nameEn": "Tea brewing",
        "nameVi": "Pha trà",
        "purposeEn": "Kitchen",
        "purposeVi": "Bếp",
        "steps": [
            {"labelEn": "Rinse leaves", "labelVi": "Tráng trà", "seconds": 10},
            {"labelEn": "First steep", "labelVi": "Nước thứ nhất", "seconds": 45},
            {"labelEn": "Second steep", "labelVi": "Nước thứ hai", "seconds": 60},
            {"labelEn": "Third steep", "labelVi": "Nước thứ ba", "seconds": 90},
        ],
    },
]


def as_payload() -> list[dict]:
    """The presets in the shape the page consumes, each with its total duration precomputed."""
    out = []
    for preset in PRESETS:
        out.append({
            **preset,
            "totalSeconds": sum(int(step["seconds"]) for step in preset["steps"]),
        })
    return out
