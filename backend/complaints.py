from datetime import datetime

from sqlalchemy.orm import Session

from database import (
    Complaint,
    ComplaintStatusHistory,
    Assignment,
    Officer,
)

from ai import predict_category


def create_complaint(
    db: Session,
    citizen_id: int,
    description: str,
    latitude=None,
    longitude=None,
    image_path=None
):
    ai_result = predict_category(description)

    complaint = Complaint(
        citizen_id=citizen_id,
        description=description,
        latitude=latitude,
        longitude=longitude,
        image_path=image_path,
        category=ai_result["category"],
        status="SUBMITTED"
    )

    db.add(complaint)
    db.commit()
    db.refresh(complaint)

    history = ComplaintStatusHistory(
        complaint_id=complaint.id,
        old_status=None,
        new_status="SUBMITTED",
        changed_by=citizen_id,
        note="Complaint submitted"
    )

    db.add(history)
    db.commit()

    return complaint, ai_result


def get_complaints(db: Session):
    return (
        db.query(Complaint)
        .order_by(Complaint.created_at.asc())
        .all()
    )


def get_complaint(
    db: Session,
    complaint_id: int
):
    return (
        db.query(Complaint)
        .filter(Complaint.id == complaint_id)
        .first()
    )


def update_status(
    db: Session,
    complaint: Complaint,
    new_status: str,
    changed_by: int,
    note: str = None
):
    old_status = complaint.status

    complaint.status = new_status
    complaint.updated_at = datetime.utcnow()

    if new_status == "RESOLVED":
        complaint.resolved_at = datetime.utcnow()

    history = ComplaintStatusHistory(
        complaint_id=complaint.id,
        old_status=old_status,
        new_status=new_status,
        changed_by=changed_by,
        note=note
    )

    db.add(history)
    db.commit()
    db.refresh(complaint)

    return complaint


def assign_officer(
    db: Session,
    complaint: Complaint,
    officer: Officer,
    assigned_by: int
):
    if officer.availability_status != "AVAILABLE":
        return None

    complaint.assigned_officer_id = officer.id
    complaint.status = "ASSIGNED"

    officer.current_assignment_count += 1
    officer.availability_status = "BUSY"

    assignment = Assignment(
        complaint_id=complaint.id,
        officer_id=officer.id,
        assigned_by=assigned_by
    )

    history = ComplaintStatusHistory(
        complaint_id=complaint.id,
        old_status="SUBMITTED",
        new_status="ASSIGNED",
        changed_by=assigned_by,
        note=f"Assigned to officer {officer.id}"
    )

    db.add(assignment)
    db.add(history)

    db.commit()
    db.refresh(complaint)

    return complaint


def resolve_complaint(
    db: Session,
    complaint: Complaint,
    officer_id: int,
    resolution_image_path=None
):
    complaint.status = "RESOLVED"
    complaint.resolved_at = datetime.utcnow()
    complaint.resolution_image_path = resolution_image_path

    officer = (
        db.query(Officer)
        .filter(Officer.id == officer_id)
        .first()
    )

    if officer:
        if officer.current_assignment_count > 0:
            officer.current_assignment_count -= 1

        if officer.current_assignment_count == 0:
            officer.availability_status = "AVAILABLE"

    history = ComplaintStatusHistory(
        complaint_id=complaint.id,
        old_status="IN_PROGRESS",
        new_status="RESOLVED",
        changed_by=officer.user_id if officer else None,
        note="Complaint marked resolved"
    )

    db.add(history)

    db.commit()
    db.refresh(complaint)

    return complaint