from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from database import (
    Complaint,
    Appeal,
    ComplaintStatusHistory,
)


def submit_appeal(
    db: Session,
    complaint: Complaint,
    citizen_id: int,
    reason: str
):
    if complaint.status != "RESOLVED":
        return None

    appeal = Appeal(
        complaint_id=complaint.id,
        citizen_id=citizen_id,
        reason=reason,
        status="SUBMITTED"
    )

    complaint.status = "ESCALATED"
    complaint.updated_at = datetime.utcnow()

    history = ComplaintStatusHistory(
        complaint_id=complaint.id,
        old_status="RESOLVED",
        new_status="ESCALATED",
        changed_by=citizen_id,
        note="Citizen submitted an appeal"
    )

    db.add(appeal)
    db.add(history)

    db.commit()
    db.refresh(appeal)

    return appeal


def find_overdue_complaints(
    db: Session,
    hours: int = 24
):
    threshold = datetime.utcnow() - timedelta(
        hours=hours
    )

    complaints = (
        db.query(Complaint)
        .filter(
            Complaint.status.in_([
                "SUBMITTED",
                "ASSIGNED",
                "IN_PROGRESS"
            ]),
            Complaint.created_at < threshold
        )
        .all()
    )

    return complaints


def escalate_overdue_complaint(
    db: Session,
    complaint: Complaint,
    changed_by=None
):
    old_status = complaint.status

    complaint.status = "ESCALATED"
    complaint.updated_at = datetime.utcnow()

    history = ComplaintStatusHistory(
        complaint_id=complaint.id,
        old_status=old_status,
        new_status="ESCALATED",
        changed_by=changed_by,
        note="Complaint exceeded expected handling time"
    )

    db.add(history)
    db.commit()
    db.refresh(complaint)

    return complaint