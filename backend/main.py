import os
import shutil

from fastapi import (
    FastAPI,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
)

from pydantic import BaseModel

from sqlalchemy.orm import Session

from database import (
    init_db,
    get_db,
    User,
    Department,
    Officer,
    Complaint,
    Appeal,
)

from users import (
    create_user,
    authenticate_user,
)

from complaints import (
    create_complaint,
    get_complaints,
    get_complaint,
    update_status,
    assign_officer,
    resolve_complaint,
)

from escalation import (
    submit_appeal,
    find_overdue_complaints,
    escalate_overdue_complaint,
)


app = FastAPI(
    title="CivicSense API",
    description="Urban civic grievance intelligence backend",
    version="1.0.0"
)


UPLOAD_FOLDER = "uploads"

os.makedirs(
    UPLOAD_FOLDER,
    exist_ok=True
)


@app.on_event("startup")
def startup():
    init_db()

    db = next(get_db())

    departments = [
        "Roads",
        "Sanitation",
        "Drainage",
        "Electricity",
        "Water"
    ]

    for department_name in departments:
        existing = (
            db.query(Department)
            .filter(
                Department.name == department_name
            )
            .first()
        )

        if not existing:
            db.add(
                Department(
                    name=department_name
                )
            )

    db.commit()
    db.close()


class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str
    role: str = "citizen"


class LoginRequest(BaseModel):
    email: str
    password: str


class StatusRequest(BaseModel):
    status: str
    note: str | None = None
    changed_by: int


class AssignRequest(BaseModel):
    officer_id: int
    assigned_by: int


class AppealRequest(BaseModel):
    citizen_id: int
    reason: str


@app.get("/")
def home():
    return {
        "message": "CivicSense backend is running",
        "status": "success"
    }


@app.post("/auth/register")
def register(
    request: RegisterRequest,
    db: Session = Depends(get_db)
):
    if request.role not in [
        "citizen",
        "officer",
        "admin"
    ]:
        raise HTTPException(
            status_code=400,
            detail="Invalid role"
        )

    user = create_user(
        db=db,
        name=request.name,
        email=request.email,
        password=request.password,
        role=request.role
    )

    if user is None:
        raise HTTPException(
            status_code=400,
            detail="Email already registered"
        )

    return {
        "message": "User registered successfully",
        "user_id": user.id,
        "role": user.role
    }


@app.post("/auth/login")
def login(
    request: LoginRequest,
    db: Session = Depends(get_db)
):
    user = authenticate_user(
        db,
        request.email,
        request.password
    )

    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    return {
        "message": "Login successful",
        "user_id": user.id,
        "name": user.name,
        "role": user.role
    }


@app.post("/complaints")
def create_new_complaint(
    citizen_id: int = Form(...),
    description: str = Form(...),
    latitude: float | None = Form(None),
    longitude: float | None = Form(None),
    image: UploadFile | None = File(None),
    db: Session = Depends(get_db)
):
    image_path = None

    if image:
        safe_filename = (
            f"{citizen_id}_{image.filename}"
        )

        image_path = os.path.join(
            UPLOAD_FOLDER,
            safe_filename
        )

        with open(image_path, "wb") as buffer:
            shutil.copyfileobj(
                image.file,
                buffer
            )

    complaint, ai_result = create_complaint(
        db=db,
        citizen_id=citizen_id,
        description=description,
        latitude=latitude,
        longitude=longitude,
        image_path=image_path
    )

    return {
        "message": "Complaint submitted successfully",
        "complaint_id": complaint.id,
        "category": ai_result["category"],
        "confidence": ai_result["confidence"],
        "status": complaint.status,
        "created_at": complaint.created_at
    }


@app.get("/complaints")
def list_complaints(
    db: Session = Depends(get_db)
):
    complaints = get_complaints(db)

    return [
        {
            "id": complaint.id,
            "description": complaint.description,
            "category": complaint.category,
            "status": complaint.status,
            "latitude": complaint.latitude,
            "longitude": complaint.longitude,
            "created_at": complaint.created_at,
            "assigned_officer_id":
                complaint.assigned_officer_id
        }
        for complaint in complaints
    ]


@app.get("/complaints/{complaint_id}")
def complaint_details(
    complaint_id: int,
    db: Session = Depends(get_db)
):
    complaint = get_complaint(
        db,
        complaint_id
    )

    if complaint is None:
        raise HTTPException(
            status_code=404,
            detail="Complaint not found"
        )

    return {
        "id": complaint.id,
        "citizen_id": complaint.citizen_id,
        "description": complaint.description,
        "image_path": complaint.image_path,
        "latitude": complaint.latitude,
        "longitude": complaint.longitude,
        "category": complaint.category,
        "department_id": complaint.department_id,
        "assigned_officer_id":
            complaint.assigned_officer_id,
        "status": complaint.status,
        "created_at": complaint.created_at,
        "updated_at": complaint.updated_at,
        "resolved_at": complaint.resolved_at,
        "resolution_image_path":
            complaint.resolution_image_path
    }


@app.patch("/complaints/{complaint_id}/status")
def change_complaint_status(
    complaint_id: int,
    request: StatusRequest,
    db: Session = Depends(get_db)
):
    complaint = get_complaint(
        db,
        complaint_id
    )

    if complaint is None:
        raise HTTPException(
            status_code=404,
            detail="Complaint not found"
        )

    allowed_statuses = [
        "SUBMITTED",
        "ASSIGNED",
        "IN_PROGRESS",
        "RESOLVED",
        "REOPENED",
        "ESCALATED"
    ]

    if request.status not in allowed_statuses:
        raise HTTPException(
            status_code=400,
            detail="Invalid complaint status"
        )

    complaint = update_status(
        db=db,
        complaint=complaint,
        new_status=request.status,
        changed_by=request.changed_by,
        note=request.note
    )

    return {
        "message": "Complaint status updated",
        "complaint_id": complaint.id,
        "status": complaint.status
    }


@app.get("/officers/available")
def available_officers(
    db: Session = Depends(get_db)
):
    officers = (
        db.query(Officer)
        .filter(
            Officer.availability_status == "AVAILABLE"
        )
        .all()
    )

    return [
        {
            "officer_id": officer.id,
            "user_id": officer.user_id,
            "department_id":
                officer.department_id,
            "availability":
                officer.availability_status,
            "current_assignments":
                officer.current_assignment_count
        }
        for officer in officers
    ]


@app.post("/complaints/{complaint_id}/assign")
def assign_complaint(
    complaint_id: int,
    request: AssignRequest,
    db: Session = Depends(get_db)
):
    complaint = get_complaint(
        db,
        complaint_id
    )

    if complaint is None:
        raise HTTPException(
            status_code=404,
            detail="Complaint not found"
        )

    officer = (
        db.query(Officer)
        .filter(
            Officer.id == request.officer_id
        )
        .first()
    )

    if officer is None:
        raise HTTPException(
            status_code=404,
            detail="Officer not found"
        )

    result = assign_officer(
        db=db,
        complaint=complaint,
        officer=officer,
        assigned_by=request.assigned_by
    )

    if result is None:
        raise HTTPException(
            status_code=400,
            detail="Officer is not currently available"
        )

    return {
        "message": "Complaint assigned successfully",
        "complaint_id": complaint.id,
        "officer_id": officer.id,
        "status": complaint.status
    }


@app.post("/complaints/{complaint_id}/resolve")
def resolve(
    complaint_id: int,
    officer_id: int = Form(...),
    resolution_image: UploadFile | None = File(None),
    db: Session = Depends(get_db)
):
    complaint = get_complaint(
        db,
        complaint_id
    )

    if complaint is None:
        raise HTTPException(
            status_code=404,
            detail="Complaint not found"
        )

    image_path = None

    if resolution_image:
        safe_filename = (
            f"resolution_{complaint_id}_"
            f"{resolution_image.filename}"
        )

        image_path = os.path.join(
            UPLOAD_FOLDER,
            safe_filename
        )

        with open(image_path, "wb") as buffer:
            shutil.copyfileobj(
                resolution_image.file,
                buffer
            )

    result = resolve_complaint(
        db=db,
        complaint=complaint,
        officer_id=officer_id,
        resolution_image_path=image_path
    )

    return {
        "message": "Complaint resolved successfully",
        "complaint_id": result.id,
        "status": result.status,
        "resolution_image":
            result.resolution_image_path
    }


@app.post("/complaints/{complaint_id}/appeal")
def appeal_complaint(
    complaint_id: int,
    request: AppealRequest,
    db: Session = Depends(get_db)
):
    complaint = get_complaint(
        db,
        complaint_id
    )

    if complaint is None:
        raise HTTPException(
            status_code=404,
            detail="Complaint not found"
        )

    appeal = submit_appeal(
        db=db,
        complaint=complaint,
        citizen_id=request.citizen_id,
        reason=request.reason
    )

    if appeal is None:
        raise HTTPException(
            status_code=400,
            detail="Only resolved complaints can be appealed"
        )

    return {
        "message":
            "Appeal submitted and complaint escalated",
        "appeal_id": appeal.id,
        "complaint_id": complaint.id,
        "status": appeal.status,
        "complaint_status": complaint.status
    }


@app.get("/escalations/overdue")
def overdue_complaints(
    db: Session = Depends(get_db)
):
    complaints = find_overdue_complaints(
        db,
        hours=24
    )

    return [
        {
            "complaint_id": complaint.id,
            "category": complaint.category,
            "status": complaint.status,
            "created_at": complaint.created_at
        }
        for complaint in complaints
    ]


@app.post("/escalations/{complaint_id}")
def escalate_complaint(
    complaint_id: int,
    changed_by: int | None = None,
    db: Session = Depends(get_db)
):
    complaint = get_complaint(
        db,
        complaint_id
    )

    if complaint is None:
        raise HTTPException(
            status_code=404,
            detail="Complaint not found"
        )

    result = escalate_overdue_complaint(
        db=db,
        complaint=complaint,
        changed_by=changed_by
    )

    return {
        "message": "Complaint escalated",
        "complaint_id": result.id,
        "status": result.status
    }