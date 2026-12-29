import html
import smtplib
import uuid
from email.message import EmailMessage
import streamlit as st


def _send_email(
    to_emails: list[str],
    subject: str,
    body: str,
    bcc: bool = False,
    attachment_data: str | None = None,
    attachment_filename: str | None = None,
) -> None:
    sender = st.secrets.get("SMTP_EMAIL", "")
    app_pw = st.secrets.get("SMTP_APP_PASSWORD", "")
    clean_to = [e.strip() for e in to_emails if e and "@" in e]
    if not sender or not app_pw or not clean_to:
        return

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"B-Store Schedule <{sender}>"
    msg["X-Entity-Ref-ID"] = str(uuid.uuid4())  # Stops Gmail from collapsing repeated sends
    if bcc:
        msg["To"] = sender
        msg["Bcc"] = ", ".join(clean_to)
    else:
        msg["To"] = ", ".join(clean_to)

    msg.set_content(body)
    html_body = (
        "<div style='font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif;"
        "font-size:14px;line-height:1.5;color:#14215C;'>"
        + html.escape(body).replace("\n", "<br>")
        + "</div>"
    )
    msg.add_alternative(html_body, subtype="html")

    if attachment_data and attachment_filename:
        msg.add_attachment(
            attachment_data.encode("utf-8"),
            maintype="application",
            subtype="octet-stream",
            filename=attachment_filename,
        )

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
        smtp.login(sender, app_pw)
        smtp.send_message(msg)


def send_schedule_posted_emails(
    week_label: str,
    assignments: dict,
    open_days: list[str],
    shift_groups: list,
    employee_emails: dict[str, str],
    get_day_date_str,
    item_range_fn,
    to_minutes_fn,
    fmt_compact_fn,
    build_ics_fn,
    app_url: str,
    weekly_notes: str = "",
) -> int:
    """Sends each employee their shifts, weekly notes, app link, and .ics attachment."""
    sent = 0
    notes_clean = (weekly_notes or "").strip()
    notes_block = f"Notes for this week:\n{notes_clean}\n\n" if notes_clean else ""

    for emp, email in employee_emails.items():
        if not email or "@" not in email:
            continue

        lines = []
        for d in open_days:
            date_str = get_day_date_str(week_label, d)
            for b_label, b_start_s, b_end_s, _ in shift_groups:
                for it in assignments.get((d, b_label), []):
                    if it["emp"] != emp:
                        continue
                    a, b = item_range_fn(it, to_minutes_fn(b_start_s), to_minutes_fn(b_end_s))
                    clean_tag = " (Cleaning)" if it.get("is_clean") else ""
                    lines.append(f"• {d} ({date_str}): {fmt_compact_fn(a)}–{fmt_compact_fn(b)}{clean_tag}")

        shifts_text = "\n".join(lines) if lines else "No shifts assigned this week."
        ics_data = build_ics_fn(emp, week_label, assignments, open_days) if lines else None
        ics_filename = (
            f"bstore_{emp.lower()}_{week_label.replace(' ', '_').replace(',', '')}.ics"
            if ics_data
            else None
        )

        body = (
            f"Hey {emp}!\n\n"
            f"The B-Store schedule for {week_label} has been posted!\n\n"
            f"Your shifts:\n{shifts_text}\n\n"
            f"{notes_block}"
            f"View the full schedule here:\n{app_url}\n"
            + ("Download the attached .ics file to import these shifts to your Google or Apple Calendar.  \n\n" if ics_data else "")
        )
        _send_email(
            [email],
            f"Schedule Posted: {week_label}",
            body,
            bcc=False,
            attachment_data=ics_data,
            attachment_filename=ics_filename,
        )
        sent += 1
    return sent


def send_manager_schedule_posted_email(
    week_label: str,
    assignments: dict,
    open_days: list[str],
    shift_groups: list,
    manager_emails: list[str],
    get_day_date_str,
    open_shift_blocks: list[str],
    weekly_notes: str = "",
    app_url: str = "",
) -> None:
    """Sends a manager summary with first-day openers, open shifts, weekly notes, and app link."""
    recipients = [e.strip() for e in manager_emails if e and "@" in e]
    if not recipients:
        return

    # Find who is opening on the first open day of the week
    if open_days:
        first_day = open_days[0]
        first_date_str = get_day_date_str(week_label, first_day)
        first_block_label = shift_groups[0][0]
        openers = [it["emp"] for it in assignments.get((first_day, first_block_label), [])]
        if openers:
            opener_text = f"{' & '.join(openers)} ({first_day}, {first_date_str} · {first_block_label})"
        else:
            opener_text = f"No one assigned yet ({first_day}, {first_date_str} · {first_block_label})"
    else:
        opener_text = "No open days configured this week."

    # Format open shifts count and list
    open_count = len(open_shift_blocks)
    if open_count > 0:
        open_list = "\n".join(f"• {blk}" for blk in open_shift_blocks)
        open_shifts_text = f"{open_count} open shift(s):\n{open_list}"
    else:
        open_shifts_text = "0 — all shift blocks are covered."

    notes_clean = (weekly_notes or "").strip()
    notes_text = notes_clean if notes_clean else "None"

    body = (
        f"Hi!\n\n"
        f"The B-Store schedule for {week_label} has been posted!\n\n"
        f"First openers:\n{opener_text}\n\n"
        f"Open shifts:\n{open_shifts_text}\n\n"
        f"Notes for the week:\n{notes_text}\n\n"
        f"Log in to the app:\n{app_url}\n"
    )
    _send_email(
        recipients,
        f"Manager Summary — Schedule Posted: {week_label}",
        body,
        bcc=False,
    )


def send_shift_dropped_email(
    dropped_by: str,
    week_label: str,
    dropped_shifts: list[str],
    employee_emails: dict[str, str],
    app_url: str,
    reason: str = "",
) -> None:
    """Notifies all other employees on the roster that one or more shifts opened up."""
    recipients = [
        email
        for emp, email in employee_emails.items()
        if emp != dropped_by and email and "@" in email
    ]
    if not recipients or not dropped_shifts:
        return

    shifts_text = "\n".join(f"• {s}" for s in dropped_shifts)
    reason_clean = (reason or "").strip()
    reason_block = f"\nReason: {reason_clean}\n" if reason_clean else ""
    plural = "shifts" if len(dropped_shifts) > 1 else "shift"

    body = (
        f"Hi everyone,\n\n"
        f"{dropped_by} just dropped the following {plural} for {week_label}:\n"
        f"{shifts_text}\n"
        f"{reason_block}\n"
        f"Claim {'them' if len(dropped_shifts) > 1 else 'it'} on the schedule app:\n{app_url}\n"
    )
    subject_tag = f"{len(dropped_shifts)} Shifts Need Cover" if len(dropped_shifts) > 1 else f"Shift Needs Cover: {dropped_shifts[0]}"
    _send_email(
        recipients,
        subject_tag,
        body,
        bcc=True,
    )

def send_availability_reminders(
    week_label: str,
    missing_emps: list[str],
    email_map: dict[str, str],
) -> tuple[list[str], list[str]]:
    """Send reminder emails to employees who haven't submitted availability for week_label."""
    sent = []
    skipped = []

    smtp_user = st.secrets["SMTP_EMAIL"]
    smtp_password = st.secrets["SMTP_APP_PASSWORD"]
    app_url = st.secrets.get("APP_URL", "")
    smtp_host = st.secrets.get("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(st.secrets.get("SMTP_PORT", 465))

    link_line = f"\nSubmit here: {app_url}\n" if app_url else "\n"

    with smtplib.SMTP_SSL(smtp_host, smtp_port) as server:
        server.login(smtp_user, smtp_password)
        for emp in missing_emps:
            to_email = (email_map.get(emp) or "").strip()
            if not to_email:
                skipped.append(emp)
                continue

            msg = EmailMessage()
            msg["Subject"] = f"Reminder: Submit B-Store availability for {week_label}"
            msg["From"] = smtp_user
            msg["To"] = to_email
            msg.set_content(
                f"Hi {emp},\n\n"
                f"Friendly reminder to submit your B-Store availability for the week of {week_label} "
                f"when you get a chance so we can finalize the schedule."
                f"{link_line}\n"
                f"Thanks!\n"
            )
            server.send_message(msg)
            sent.append(emp)

    return sent, skipped