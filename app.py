import os
import uuid
from datetime import datetime, timedelta, time

import cv2
import numpy as np
import requests
import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv
from hindsight_client import Hindsight


load_dotenv()

st.set_page_config(
    page_title="SentinelMind AI Live",
    page_icon="LIVE",
    layout="wide",
)

API_URL = os.getenv("HINDSIGHT_API_URL")
API_KEY = os.getenv("HINDSIGHT_API_KEY")
BANK_ID = os.getenv("HINDSIGHT_BANK_ID")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

if not all([API_URL, API_KEY, BANK_ID]):
    st.error("Hindsight configuration is incomplete. Configure .env before launch.")
    st.stop()


def get_client():
    return Hindsight(base_url=API_URL, api_key=API_KEY)


@st.cache_resource(ttl=300)
def get_hindsight_status():
    try:
        with get_client() as client:
            client.create_bank(
                bank_id=BANK_ID,
                name="SentinelMind Live Security Monitoring",
            )
            response = client.recall(
                bank_id=BANK_ID,
                query="SentinelMind live security connection test",
            )
        return True, f"{len(response.results or [])} memory check(s)"
    except Exception as exc:
        return False, f"{type(exc).__name__}: connection or configuration failed"


def retain_verified(content, context, verification_query):
    with get_client() as client:
        retain_result = client.retain(
            bank_id=BANK_ID,
            content=content,
            context=context,
        )
        recall_result = client.recall(
            bank_id=BANK_ID,
            query=verification_query,
        )
    return retain_result, recall_result


def send_telegram(message):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return False, "Telegram credentials are not configured"
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            json={
                "chat_id": TELEGRAM_CHAT_ID,
                "text": message,
                "disable_web_page_preview": True,
            },
            timeout=8,
        )
        if response.ok:
            return True, "Telegram notification sent"
        return False, f"Telegram HTTP {response.status_code}"
    except requests.RequestException as exc:
        return False, f"Telegram unavailable: {type(exc).__name__}"


def stop_camera():
    cap = st.session_state.camera
    if cap is not None:
        cap.release()
    st.session_state.camera = None
    st.session_state.previous_motion_frame = None
    st.session_state.camera_enabled = False
    st.session_state.last_motion_status = "Camera stopped"


def render_hindsight_status():
    ok, detail = get_hindsight_status()
    if ok:
        st.success(f"Hindsight connected - {detail}")
    else:
        st.error(f"Hindsight unavailable - {detail}")
    return ok


def within_monitoring_hours(start_time, end_time, now):
    current = now.time().replace(second=0, microsecond=0)
    if start_time <= end_time:
        return start_time <= current <= end_time
    return current >= start_time or current <= end_time


def severity_for(intensity):
    if intensity >= 15:
        return "Critical"
    if intensity >= 8:
        return "High"
    if intensity >= 4:
        return "Medium"
    return "Low"


def create_alert(kind, reason, intensity, camera_label, severity=None):
    timestamp = datetime.now()
    alert = {
        "incident_id": "SM-ALERT-" + uuid.uuid4().hex[:8].upper(),
        "kind": kind,
        "reason": reason,
        "timestamp": timestamp.isoformat(timespec="seconds"),
        "camera_label": camera_label,
        "motion_intensity": round(float(intensity), 2),
        "severity": severity or severity_for(intensity),
        "notification_status": "Pending",
    }
    st.session_state.alert_history.insert(0, alert)
    st.session_state.active_alert = alert
    st.session_state.pending_alert_reviews.insert(0, alert)
    st.session_state.last_alert_at = timestamp
    st.session_state.alarm_sequence += 1
    return alert


def play_alarm():
    if not st.session_state.alarm_enabled:
        return
    components.html(
        """
        <script>
        const context = new (window.AudioContext || window.webkitAudioContext)();
        for (let i = 0; i < 3; i++) {
          const oscillator = context.createOscillator();
          const gain = context.createGain();
          oscillator.type = "sine";
          oscillator.frequency.value = 880;
          gain.gain.value = 0.08;
          oscillator.connect(gain);
          gain.connect(context.destination);
          oscillator.start(context.currentTime + i * 0.35);
          oscillator.stop(context.currentTime + i * 0.35 + 0.2);
        }
        </script>
        """,
        height=0,
    )


defaults = {
    "camera_enabled": False,
    "camera": None,
    "previous_motion_frame": None,
    "motion_incidents": [],
    "alert_history": [],
    "pending_alert_reviews": [],
    "active_alert": None,
    "last_alert_at": None,
    "last_camera_disconnect_at": None,
    "last_motion_status": "Camera stopped",
    "live_motion": 0.0,
    "camera_error": None,
    "motion_started_at": None,
    "alarm_enabled": True,
    "alarm_sequence": 0,
}
for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


st.title("SentinelMind AI")
st.subheader("Real-Time Live Camera Security Monitoring")

page = st.sidebar.radio(
    "Select Page",
    [
        "Live Surveillance",
        "Dashboard",
        "Alert History",
        "Hindsight Memory",
        "Memory Insights",
    ],
    index=0,
)


if page == "Live Surveillance":
    st.header("Live Camera Surveillance")
    st.caption(
        "Motion-only monitoring. Alerts are immediate operational warnings, "
        "not criminal or person classifications."
    )

    render_hindsight_status()

    settings, controls = st.columns([2, 1])
    with settings:
        camera_label = st.text_input("Camera label", value="Laptop Front Camera")
        sensitivity = st.slider("Baseline motion threshold (%)", 1, 30, 5)
        unusual_intensity = st.slider("Unusual intensity threshold (%)", 2, 40, 8)
        unusual_duration = st.slider("Unusual duration (seconds)", 1, 60, 3)
        alert_cooldown = st.slider("Notification cooldown (seconds)", 5, 900, 30)
        st.markdown("**Monitoring hours**")
        start_hour = st.time_input("Start", value=time(0, 0))
        end_hour = st.time_input("End", value=time(23, 59))
        restricted_zone = st.checkbox("Enable restricted zone")

        zone_x1 = zone_y1 = zone_x2 = zone_y2 = None
        if restricted_zone:
            zone_x1 = st.slider("Zone left (%)", 0, 90, 35)
            zone_y1 = st.slider("Zone top (%)", 0, 90, 35)
            zone_x2 = st.slider("Zone right (%)", 10, 100, 65)
            zone_y2 = st.slider("Zone bottom (%)", 10, 100, 65)
            if zone_x2 <= zone_x1 or zone_y2 <= zone_y1:
                st.warning("Restricted zone right/bottom must exceed left/top.")

    with controls:
        st.markdown("### Camera Controls")
        start_button = st.button("Start Camera", type="primary", use_container_width=True)
        stop_button = st.button("Stop Camera", use_container_width=True)
        test_alert_button = st.button("Test Alert", use_container_width=True)
        clear_alert_button = st.button("Clear Active Alert", use_container_width=True)
        st.session_state.alarm_enabled = st.toggle(
            "Audible alarm",
            value=st.session_state.alarm_enabled,
        )

    if clear_alert_button:
        st.session_state.active_alert = None
        st.rerun()

    if test_alert_button:
        alert = create_alert(
            "Test Alert",
            "User-selected test alert",
            unusual_intensity,
            camera_label,
            "Medium",
        )
        sent, delivery = send_telegram(
            f"SentinelMind Test Alert\n"
            f"Incident: {alert['incident_id']}\n"
            f"Severity: {alert['severity']}\n"
            f"Time: {alert['timestamp']}\n"
            f"Reason: {alert['reason']}"
        )
        alert["notification_status"] = delivery
        play_alarm()
        if sent:
            st.success(delivery)
        else:
            st.warning(delivery)
        st.rerun()

    if start_button:
        st.session_state.camera_enabled = True
        st.session_state.camera_error = None
        st.rerun()

    if stop_button:
        stop_camera()
        st.rerun()

    status_col, motion_col, alert_col, time_col = st.columns(4)
    status_col.metric("Live Status", st.session_state.last_motion_status)
    motion_col.metric("Motion Intensity", f"{st.session_state.live_motion:.2f}%")
    alert_col.metric("Active Alerts", len(st.session_state.active_alert and [1] or []))
    time_col.metric("Timestamp", datetime.now().strftime("%H:%M:%S"))

    if st.session_state.active_alert:
        alert = st.session_state.active_alert
        st.error(
            f"{alert['severity']} alert | {alert['incident_id']} | "
            f"{alert['reason']} | {alert['timestamp']}"
        )

    if not st.session_state.camera_enabled:
        st.info("Camera stopped. Start it only for consented monitoring.")

    if st.session_state.camera_error:
        st.error(st.session_state.camera_error)

    if st.session_state.camera_enabled:
        if st.session_state.camera is None:
            try:
                cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
                if not cap.isOpened():
                    cap.release()
                    st.session_state.camera = None
                    st.session_state.camera_enabled = False
                    st.session_state.camera_error = (
                        "Unable to access camera 0. Check privacy permissions "
                        "and close other applications using the camera."
                    )
                    now = datetime.now()
                    if (
                        st.session_state.last_camera_disconnect_at is None
                        or now - st.session_state.last_camera_disconnect_at
                        >= timedelta(seconds=alert_cooldown)
                    ):
                        alert = create_alert(
                            "Camera Disconnection",
                            "Camera 0 could not be opened",
                            0,
                            camera_label,
                            "High",
                        )
                        sent, delivery = send_telegram(
                            f"SentinelMind Alert\n"
                            f"Incident: {alert['incident_id']}\n"
                            f"Severity: {alert['severity']}\n"
                            f"Time: {alert['timestamp']}\n"
                            f"Reason: {alert['reason']}"
                        )
                        alert["notification_status"] = delivery
                        st.session_state.last_camera_disconnect_at = now
                        play_alarm()
                else:
                    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                    st.session_state.camera = cap
                    st.session_state.camera_error = None
                    st.session_state.last_motion_status = "Camera active"
                    st.session_state.motion_started_at = None
            except cv2.error as exc:
                st.session_state.camera = None
                st.session_state.camera_enabled = False
                st.session_state.camera_error = f"Camera error: {exc}"

        @st.fragment(run_every=0.25)
        def live_camera_feed():
            cap = st.session_state.camera
            if cap is None or not cap.isOpened():
                st.session_state.last_motion_status = "Camera disconnected"
                st.error("Camera disconnected or unavailable.")
                now = datetime.now()
                if (
                    st.session_state.last_camera_disconnect_at is None
                    or now - st.session_state.last_camera_disconnect_at
                    >= timedelta(seconds=alert_cooldown)
                ):
                    alert = create_alert(
                        "Camera Disconnection",
                        "The camera feed disconnected",
                        0,
                        camera_label,
                        "High",
                    )
                    sent, delivery = send_telegram(
                        f"SentinelMind Alert\n"
                        f"Incident: {alert['incident_id']}\n"
                        f"Severity: {alert['severity']}\n"
                        f"Time: {alert['timestamp']}\n"
                        f"Reason: {alert['reason']}"
                    )
                    alert["notification_status"] = delivery
                    st.session_state.last_camera_disconnect_at = now
                    play_alarm()
                return

            ret, frame = cap.read()
            if not ret or frame is None:
                st.session_state.last_motion_status = "Frame unavailable"
                st.error("Unable to receive a camera frame.")
                return

            frame = cv2.resize(frame, (640, 480))
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            gray = cv2.GaussianBlur(gray, (5, 5), 0)

            motion = 0.0
            zone_motion = 0.0
            previous = st.session_state.previous_motion_frame
            if previous is not None:
                difference = cv2.absdiff(previous, gray)
                _, threshold = cv2.threshold(
                    difference,
                    25,
                    255,
                    cv2.THRESH_BINARY,
                )
                motion = (np.count_nonzero(threshold) / threshold.size) * 100

                if restricted_zone and zone_x2 > zone_x1 and zone_y2 > zone_y1:
                    h, w = threshold.shape
                    x1 = int(w * zone_x1 / 100)
                    x2 = int(w * zone_x2 / 100)
                    y1 = int(h * zone_y1 / 100)
                    y2 = int(h * zone_y2 / 100)
                    zone = threshold[y1:y2, x1:x2]
                    zone_motion = (
                        np.count_nonzero(zone) / zone.size
                    ) * 100 if zone.size else 0.0
                    cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 165, 255), 2)

            st.session_state.previous_motion_frame = gray
            st.session_state.live_motion = float(
                zone_motion if restricted_zone else motion
            )

            timestamp = datetime.now()
            measured_motion = zone_motion if restricted_zone else motion
            detected = measured_motion > sensitivity
            status = "Motion Detected" if detected else "Monitoring"
            st.session_state.last_motion_status = status

            cv2.putText(
                frame,
                "SentinelMind AI - LIVE",
                (15, 25),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (0, 255, 0),
                1,
            )
            cv2.putText(
                frame,
                timestamp.strftime("%d-%m-%Y %H:%M:%S"),
                (15, 50),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (0, 255, 255),
                1,
            )
            cv2.putText(
                frame,
                status,
                (15, 75),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (0, 0, 255) if detected else (0, 255, 0),
                1,
            )

            if not within_monitoring_hours(start_hour, end_hour, timestamp):
                st.session_state.motion_started_at = None
            elif detected:
                if st.session_state.motion_started_at is None:
                    st.session_state.motion_started_at = timestamp
                duration = (
                    timestamp - st.session_state.motion_started_at
                ).total_seconds()

                unusual = (
                    measured_motion >= unusual_intensity
                    and duration >= unusual_duration
                )
                if unusual:
                    last_alert = st.session_state.last_alert_at
                    cooldown_elapsed = (
                        last_alert is None
                        or timestamp - last_alert
                        >= timedelta(seconds=alert_cooldown)
                    )
                    if cooldown_elapsed:
                        reasons = [
                            f"motion intensity {measured_motion:.2f}% exceeded "
                            f"{unusual_intensity:.2f}%"
                        ]
                        if duration >= unusual_duration:
                            reasons.append(
                                f"duration {duration:.1f}s exceeded "
                                f"{unusual_duration}s"
                            )
                        if restricted_zone:
                            reasons.append("motion occurred in the restricted zone")

                        alert = create_alert(
                            "Unusual Motion",
                            "; ".join(reasons),
                            measured_motion,
                            camera_label.strip() or "Laptop Front Camera",
                        )
                        sent, delivery = send_telegram(
                            f"SentinelMind {alert['severity']} Alert\n"
                            f"Incident: {alert['incident_id']}\n"
                            f"Time: {alert['timestamp']}\n"
                            f"Camera: {alert['camera_label']}\n"
                            f"Intensity: {alert['motion_intensity']}%\n"
                            f"Reason: {alert['reason']}"
                        )
                        alert["notification_status"] = delivery
                        play_alarm()
                        st.session_state.motion_started_at = timestamp
            else:
                st.session_state.motion_started_at = None

            if st.session_state.active_alert:
                st.error(
                    "ACTIVE ALERT: "
                    f"{st.session_state.active_alert['incident_id']} - "
                    f"{st.session_state.active_alert['reason']}"
                )
            st.image(frame, channels="BGR", use_container_width=True)

        live_camera_feed()

    if st.session_state.pending_alert_reviews:
        event = st.session_state.pending_alert_reviews[0]
        st.subheader("Human Review of Alert")
        st.write(f"Incident ID: `{event['incident_id']}`")
        st.write(f"Timestamp: {event['timestamp']}")
        st.write(f"Severity: {event['severity']}")
        st.write(f"Reason: {event['reason']}")
        st.write(f"Notification: {event['notification_status']}")
        st.warning(
            "This is an unclassified motion alert, not evidence of a person "
            "or criminal activity."
        )

        with st.form("alert_review_form"):
            description = st.text_area(
                "Human-reviewed description",
                placeholder="Example: A consented user moved inside the demo zone.",
            )
            outcome = st.text_area(
                "Review outcome",
                placeholder="Example: Expected demonstration activity.",
            )
            confirmed = st.checkbox("I confirm this alert was reviewed.")
            submitted = st.form_submit_button("Save Reviewed Alert")

        if submitted:
            if not description.strip() or not outcome.strip():
                st.warning("Complete the description and review outcome.")
            elif not confirmed:
                st.warning("Confirm human review before storage.")
            else:
                report = f"""
Alert Incident ID: {event['incident_id']}
Timestamp: {event['timestamp']}
Camera Label: {event['camera_label']}
Severity: {event['severity']}
Reason: {event['reason']}
Motion Intensity: {event['motion_intensity']}%
Notification Status: {event['notification_status']}
Human-Reviewed Description: {description}
Review Outcome: {outcome}
Classification: Unclassified motion alert.
Source: Human-reviewed, consented demonstration data only.
No raw camera footage was stored or uploaded.
                """
                try:
                    _, recall_result = retain_verified(
                        report,
                        "SentinelMind reviewed security alert",
                        event["incident_id"],
                    )
                    st.session_state.pending_alert_reviews.pop(0)
                    st.session_state.motion_incidents.append(event)
                    st.success(
                        "Reviewed alert saved and recalled from Hindsight "
                        f"with {len(recall_result.results or [])} result(s)."
                    )
                except Exception as exc:
                    st.error(
                        f"Storage or recall failed ({type(exc).__name__})."
                    )


elif page == "Dashboard":
    st.header("Security Alert Dashboard")
    render_hindsight_status()

    a, b, c, d = st.columns(4)
    a.metric("Camera Mode", "Live OpenCV")
    b.metric("Active Alert", "Yes" if st.session_state.active_alert else "No")
    c.metric("Alert History", len(st.session_state.alert_history))
    d.metric("Reviewed Incidents", len(st.session_state.motion_incidents))

    if st.session_state.active_alert:
        alert = st.session_state.active_alert
        st.error(
            f"ACTIVE {alert['severity']} ALERT | {alert['incident_id']} | "
            f"{alert['reason']} | {alert['timestamp']}"
        )
    else:
        st.success("No active alert")

    st.markdown("### Recent Alerts")
    if st.session_state.alert_history:
        for alert in st.session_state.alert_history[:10]:
            st.write(
                f"{alert['severity']} | {alert['incident_id']} | "
                f"{alert['timestamp']} | {alert['reason']} | "
                f"{alert['notification_status']}"
            )
    else:
        st.info("No alerts in this session.")


elif page == "Alert History":
    st.header("Historical Security Alerts")

    if st.session_state.alert_history:
        for alert in st.session_state.alert_history:
            with st.expander(
                f"{alert['timestamp']} - {alert['severity']} - "
                f"{alert['incident_id']}"
            ):
                st.write(f"Type: {alert['kind']}")
                st.write(f"Camera: {alert['camera_label']}")
                st.write(f"Motion intensity: {alert['motion_intensity']}%")
                st.write(f"Reason: {alert['reason']}")
                st.write(f"Notification: {alert['notification_status']}")
    else:
        st.info("No alert history in this session.")


elif page == "Hindsight Memory":
    st.header("Historical Incidents and Memory")
    render_hindsight_status()

    query = st.text_input(
        "Search reviewed security alerts",
        placeholder="Find recent live motion observations",
    )
    if st.button("Recall Previous Incidents"):
        if not query.strip():
            st.warning("Enter a search query.")
        else:
            try:
                with get_client() as client:
                    result = client.recall(
                        bank_id=BANK_ID,
                        query=query,
                    )
                if result.results:
                    st.success(
                        f"{len(result.results)} relevant memories retrieved."
                    )
                    for index, memory in enumerate(result.results, start=1):
                        with st.expander(f"Memory {index}"):
                            st.write(memory.text)
                else:
                    st.info("No matching memories found.")
            except Exception as exc:
                st.error(f"Memory retrieval failed ({type(exc).__name__}).")


elif page == "Memory Insights":
    st.header("Relevant Memory Insights")
    render_hindsight_status()

    question = st.text_area(
        "Ask Hindsight about reviewed alerts",
        placeholder="Summarize recent reviewed motion alerts.",
    )
    if st.button("Generate Reflection"):
        if not question.strip():
            st.warning("Enter a reflection question.")
        else:
            try:
                with get_client() as client:
                    response = client.reflect(
                        bank_id=BANK_ID,
                        query=(
                            question
                            + "\nUse only stored reviewed alerts. "
                            "Do not interpret motion as criminal activity "
                            "and distinguish observations from conclusions."
                        ),
                    )
                st.subheader("Memory-Based Insight")
                st.write(response.text)
                st.caption("AI-generated insight; human verification required.")
            except Exception as exc:
                st.error(f"Reflection failed ({type(exc).__name__}).")


st.divider()
st.caption(
    "SentinelMind AI | Live Local Camera | Human-reviewed Hindsight Alerts"
)
