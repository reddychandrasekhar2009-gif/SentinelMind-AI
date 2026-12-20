import cv2
import streamlit as st
import numpy as np
from datetime import datetime

def stop_camera():
    cap = st.session_state.pop("camera", None)

    if cap is not None:
        cap.release()

    st.session_state.pop("previous_frame", None)


def live_surveillance():

    st.title("🛡️ SentinelMind AI")
    st.subheader("Intelligent Live CCTV Surveillance")

    enabled = st.toggle("Enable Live Surveillance")

    if not enabled:
        stop_camera()
        st.info("Camera offline")
        return

    sensitivity = st.sidebar.slider(
        "Motion Threshold (%)", 1, 30, 5
    )

    if "camera" not in st.session_state:

        cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)

        if not cap.isOpened():
            cap.release()
            st.error("Unable to open camera")
            return

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

        st.session_state.camera = cap

    @st.fragment(run_every=0.5)
    def monitor():

        cap = st.session_state.get("camera")

        if cap is None or not cap.isOpened():
            st.error("Camera disconnected")
            return

        ret, frame = cap.read()

        if not ret or frame is None:
            st.error("Unable to receive camera frame")
            return

        frame = cv2.resize(frame, (640, 480))

        gray = cv2.cvtColor(
            frame, cv2.COLOR_BGR2GRAY
        )

        gray = cv2.GaussianBlur(gray, (5, 5), 0)

        motion = 0.0

        previous = st.session_state.get(
            "previous_frame"
        )

        if previous is not None:

            difference = cv2.absdiff(
                previous, gray
            )

            _, threshold = cv2.threshold(
                difference,
                25,
                255,
                cv2.THRESH_BINARY
            )

            motion = (
                np.count_nonzero(threshold)
                / threshold.size
            ) * 100

        st.session_state.previous_frame = gray

        if motion > sensitivity:
            status = "Motion Detected"
            color = (0, 0, 255)
        else:
            status = "Monitoring"
            color = (0, 255, 0)

        timestamp = datetime.now().strftime(
            "%d-%m-%Y %H:%M:%S"
        )

        cv2.putText(
            frame,
            "SentinelMind AI - LIVE",
            (15, 25),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 0),
            2
        )

        cv2.putText(
            frame,
            timestamp,
            (15, 50),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (0, 255, 255),
            2
        )

        cv2.putText(
            frame,
            status,
            (15, 75),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            color,
            2
        )

        col1, col2, col3 = st.columns(3)

        col1.metric("Motion Level", f"{motion:.1f}%")
        col2.metric("System Status", status)
        col3.metric("Detection Mode", "Motion only")

        if motion > sensitivity:
            st.warning(
                "Movement detected. Review live footage."
            )
        else:
            st.success("Surveillance active")

        st.image(
            frame,
            channels="BGR",
            width="stretch"
        )

    monitor()


if __name__ == "__main__":

    st.set_page_config(
        page_title="SentinelMind AI",
        page_icon="🛡️",
        layout="wide"
    )

    live_surveillance()