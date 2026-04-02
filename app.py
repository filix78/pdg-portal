import os
import sqlite3
import datetime
import smtplib
import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders

from flask import Flask, render_template, request, jsonify

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # python-dotenv is optional

app = Flask(__name__)

DB_PATH = os.path.join(os.path.dirname(__file__), "db/data.db")

# ── Email configuration (set via environment / .env) ──────
SMTP_HOST     = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT     = int(os.environ.get("SMTP_PORT", 587))
SMTP_USER     = os.environ.get("SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
EMAIL_FROM    = os.environ.get("EMAIL_FROM", SMTP_USER)
EMAIL_TO      = os.environ.get("EMAIL_TO", "")

logging.basicConfig(level=logging.INFO)

# Max upload size: 10 MB
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ── Email helper ────────────────────────────────────────
def send_report_email(
    report_text: str,
    source_ip: str,
    timestamp: datetime.datetime,
    filename: str | None = None,
    file_data: bytes | None = None,
) -> None:
    """
    Send a notification email with the report content.
    Raises on misconfiguration so the caller can decide whether to swallow it.
    """
    if not SMTP_USER or not EMAIL_TO:
        logging.warning("Email not configured — skipping notification.")
        return

    msg = MIMEMultipart()
    msg["From"]    = EMAIL_FROM
    msg["To"]      = EMAIL_TO
    msg["Subject"] = f"[PDG Portal] New anonymous report — {timestamp.strftime('%Y-%m-%d %H:%M')} UTC"

    body = (
        f"A new anonymous report was submitted.\n\n"
        f"Timestamp : {timestamp.strftime('%Y-%m-%d %H:%M:%S')} UTC\n"
#        f"Source IP : {source_ip}\n"
        f"{'-' * 60}\n\n"
        f"{report_text}\n"
    )
    msg.attach(MIMEText(body, "plain", "utf-8"))

    if file_data and filename:
        part = MIMEBase("application", "octet-stream")
        part.set_payload(file_data)
        encoders.encode_base64(part)
        safe_name = os.path.basename(filename)
        part.add_header("Content-Disposition", f'attachment; filename="{safe_name}"')
        msg.attach(part)

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
        server.ehlo()
        server.starttls()
        server.login(SMTP_USER, SMTP_PASSWORD)
        server.sendmail(EMAIL_FROM, EMAIL_TO, msg.as_string())

    logging.info("Report notification email sent to %s", EMAIL_TO)


def init_db():
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS Data (
                ID         INTEGER   PRIMARY KEY AUTOINCREMENT,
                SourceIP   TEXT,
                ReportText TEXT,
                File       BLOB,
                TimeStamp  TIMESTAMP
            )
            """
        )
        conn.commit()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/submit", methods=["POST"])
def submit():
    report_text = request.form.get("report_text", "").strip()

    if not report_text:
        return jsonify({"success": False, "error": "Report text is required."}), 400

    # Safely obtain the real client IP (behind a proxy if any)
    source_ip = request.headers.get("X-Forwarded-For", request.remote_addr)
    if source_ip:
        source_ip = source_ip.split(",")[0].strip()

    file_data = None
    filename   = None
    uploaded = request.files.get("attachment")
    if uploaded and uploaded.filename:
        filename  = uploaded.filename
        file_data = uploaded.read()

    timestamp = datetime.datetime.utcnow()

    with get_db() as conn:
        conn.execute(
            "INSERT INTO Data (SourceIP, ReportText, File, TimeStamp) VALUES (?, ?, ?, ?)",
            (source_ip, report_text, file_data, timestamp),
        )
        conn.commit()

    # Send notification email — failure must not affect the HTTP response
    try:
        send_report_email(report_text, source_ip, timestamp, filename, file_data)
    except Exception as exc:
        logging.error("Failed to send report email: %s", exc)

    return jsonify({"success": True})


if __name__ == "__main__":
    init_db()
    app.run(debug=True)

