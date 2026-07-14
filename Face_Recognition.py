import face_recognition
import cv2
import numpy as np
import os
from dotenv import load_dotenv
load_dotenv()
import datetime
import json
import mysql.connector
from mysql.connector import Error
import requests

# Suppress annoying OpenCV warning logs
os.environ["OPENCV_LOG_LEVEL"] = "SILENT"

# ================================================================
# ---- SYSTEM CONFIGURATION --------------------------------------
# ================================================================
DB_CONFIG = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("DB_PORT", 3306)),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD"),
    "database": os.getenv("DB_NAME", "attendance_system")
}

ESP32_IP = os.getenv("ESP32_IP", "172.18.48.68")
SHIFT_START_TIME = "09:15:00"  # Grace period until 9:15 AM
STANDARD_WORK_HOURS = 8        # Baseline shift duration (Hours)

# ================================================================
# ---- HARDWARE & CORE DATABASE UTILITIES ------------------------
# ================================================================
def trigger_beep():
    """Triggers the ESP32-CAM physical buzzer relay asynchronously."""
    try:
        requests.get(f"http://{ESP32_IP}/beep", timeout=2)
    except requests.exceptions.RequestException:
        pass  # Fails silently to prevent blocking the real-time camera stream

def get_connection():
    """Returns a fresh, active MySQL connection instance."""
    return mysql.connector.connect(**DB_CONFIG)

def get_cursor(conn):
    """Returns a buffered database cursor to handle concurrent row evaluations."""
    return conn.cursor(buffered=True)

def setup_database():
    """Initializes the normalized corporate HR schema if not built."""
    conn = get_connection()
    cursor = get_cursor(conn)

    # 1. Employee Profile Metadata Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS employees (
            emp_id INT AUTO_INCREMENT PRIMARY KEY,
            full_name VARCHAR(100) NOT NULL UNIQUE,
            department VARCHAR(50) DEFAULT 'Unassigned',
            designation VARCHAR(50) DEFAULT 'Employee',
            base_salary DECIMAL(10,2) DEFAULT 0.00,
            date_joined DATETIME DEFAULT CURRENT_TIMESTAMP
        ) AUTO_INCREMENT=1000
    """)

    # 2. Daily Log Attendance Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS attendance (
            record_id INT AUTO_INCREMENT PRIMARY KEY,
            emp_id INT NOT NULL,
            date DATE NOT NULL,
            time_in TIME NOT NULL,
            time_out TIME,
            total_hours TIME,
            is_late BOOLEAN DEFAULT FALSE,
            FOREIGN KEY (emp_id) REFERENCES employees(emp_id),
            UNIQUE KEY unique_daily (emp_id, date)
        )
    """)

    conn.commit()
    cursor.close()
    conn.close()
    print("✅ Corporate HR & Attendance tables verified/ready.")

def ensure_employee_exists(conn, name):
    """Validates presence of employee profile or registers a skeleton record."""
    cursor = get_cursor(conn)
    try:
        cursor.execute("INSERT IGNORE INTO employees (full_name) VALUES (%s)", (name,))
        conn.commit()
        cursor.execute("SELECT emp_id FROM employees WHERE full_name = %s", (name,))
        row = cursor.fetchone()
        return row[0] if row else None
    finally:
        cursor.close()

# ================================================================
# ---- DYNAMIC ATTENDANCE MECHANISMS -----------------------------
# ================================================================
def process_attendance(conn, name, now_dt):
    """Evaluates presence and orchestrates Time-In logs or rolling Time-Out updates."""
    emp_id = ensure_employee_exists(conn, name)
    if emp_id is None:
        return False

    date_str = now_dt.strftime('%Y-%m-%d')
    time_str = now_dt.strftime('%H:%M:%S')
    cursor = get_cursor(conn)
    
    try:
        # Check for existing records today
        cursor.execute("""
            SELECT a.time_in, e.status 
            FROM employees e 
            LEFT JOIN attendance a ON e.emp_id = a.emp_id AND a.date = %s
            WHERE e.emp_id = %s
        """, (date_str, emp_id))
        result = cursor.fetchone()

        # If the employee status is not Active, ignore them completely
        if result and result[1] != 'Active':
            print(f"🚫 Deboarded user detected ({name}). Access Denied.")
            return False

        # result[0] is time_in — None means no attendance row exists yet today
        already_checked_in = result and result[0] is not None

        if not already_checked_in:
            # --- ACTION: INITIAL TIME-IN LOG ---
            is_late = time_str > SHIFT_START_TIME
            cursor.execute("""
                INSERT INTO attendance (emp_id, date, time_in, is_late)
                VALUES (%s, %s, %s, %s)
            """, (emp_id, date_str, time_str, is_late))
            conn.commit()
            print(f"👋 TIME IN: {name} registered at {time_str} (Late: {is_late})")
            return True
        else:  # already_checked_in — update Time-Out
            # --- ACTION: ROLLING TIME-OUT OVERWRITE ---
            # Automatically evaluates dynamic total_hours work duration on the database engine level
            cursor.execute("""
                UPDATE attendance 
                SET time_out = %s, 
                    total_hours = TIMEDIFF(%s, time_in)
                WHERE emp_id = %s AND date = %s
            """, (time_str, time_str, emp_id, date_str))
            conn.commit()
            print(f"🚶 TIME OUT UPDATED: {name} captured at {time_str}")
            return True

    except Error as e:
        print(f"⚠️ Transaction Failure for {name}: {e}")
        conn.rollback()
        return False
    finally:
        cursor.close()

# ================================================================
# ---- INITIALIZATION & BOOTSTRAP PHASE --------------------------
# ================================================================
setup_database()
db_conn = get_connection()

# JSON metadata sync is deprecated — all employee profiles are now
# managed via the web dashboard and stored directly in MySQL.
employee_json_data = {}
if os.path.exists("employee_details.json"):
    try:
        with open("employee_details.json", "r") as file:
            employee_json_data = json.load(file)
        print("📊 Legacy JSON map detected. Syncing any extra metadata to DB...")
    except Exception as e:
        print(f"⚠️ Formatting error in JSON config file: {e}")

known_face_encodings = []
known_face_names     = []
images_path = r"C:\Anmol\PROJECTS\Freelancing\Face_recognition\TestCase_Dataset"

print("🔄 Loading face encodings from dataset...")
for filename in os.listdir(images_path):
    file_path = os.path.join(images_path, filename)
    if not os.path.isfile(file_path): 
        continue
    
    try:
        img = face_recognition.load_image_file(file_path)
        encodings = face_recognition.face_encodings(img)
        if encodings:
            known_face_encodings.append(encodings[0])
            name = os.path.splitext(filename)[0]
            known_face_names.append(name)

            # Only insert a skeleton row if this employee isn't in the DB yet.
            # If they were onboarded via the web dashboard, this is a safe no-op
            # because ensure_employee_exists uses INSERT IGNORE.
            ensure_employee_exists(db_conn, name)

            # Optional: sync legacy JSON metadata if the file exists and has an entry
            if name in employee_json_data:
                details = employee_json_data[name]
                cursor = get_cursor(db_conn)
                cursor.execute("""
                    UPDATE employees 
                    SET department = %s, designation = %s, base_salary = %s 
                    WHERE full_name = %s
                """, (details["department"], details["designation"], details["base_salary"], name))
                db_conn.commit()
                cursor.close()
                print(f"   [Legacy Sync]: {name} -> {details['designation']}")
            else:
                # No JSON entry is expected — profile already exists in DB via web onboarding
                print(f"   [Loaded]: {name} ✅")
                
    except Exception as e:
        print(f"❌ Failed to load encoding from {filename}: {e}")

# ================================================================
# ---- LIVE FEED HARDWARE SUBSYSTEM ------------------------------
# ================================================================
video_capture = cv2.VideoCapture(f"http://{ESP32_IP}:81/stream")
if not video_capture.isOpened():
    print("⚠️ ESP32 Network stream unavailable. Falling back to default onboard index camera!")
    video_capture = cv2.VideoCapture(0)
else:
    print("✅ Video ingestion stream established successfully with ESP32 node!")

video_capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
video_capture.set(cv2.CAP_PROP_FPS, 15)

print("\n🚀 Smart Corporate System fully loaded. Processing live analytics loop. Press 'Q' to abort.")

frame_count = 0
last_db_update = {}  # Cooldown throttle cache dictionary mapping
face_locations = []
face_encodings = []
face_names     = []

# ================================================================
# ---- MAIN PROCESSING LOOP --------------------------------------
# ================================================================
while True:
    ret, frame = video_capture.read()
    if not ret: 
        break

    # Guard connection persistence
    if not db_conn.is_connected():
        db_conn = get_connection()

    # Scale frame metrics down to 1/4 size to compress computer vision overhead profiles
    small_frame = cv2.resize(frame, (0, 0), fx=0.25, fy=0.25)
    rgb_small   = cv2.cvtColor(small_frame, cv2.COLOR_BGR2RGB)

    # Throttling inference to every 4 frames to preserve execution rates
    if frame_count % 4 == 0:
        face_locations = face_recognition.face_locations(rgb_small)
        face_encodings = face_recognition.face_encodings(rgb_small, face_locations)
        face_names     = []

        for enc in face_encodings:
            matches = face_recognition.compare_faces(known_face_encodings, enc)
            name = 'Unknown'
            face_distances = face_recognition.face_distance(known_face_encodings, enc)

            if len(face_distances) > 0:
                best_match = np.argmin(face_distances)
                if matches[best_match]:
                    name = known_face_names[best_match]

            face_names.append(name)

            # Core validation pipeline handling with an anti-spam database filter (60s)
            if name != 'Unknown':
                now_dt = datetime.datetime.now()
                should_update = False
                
                if name not in last_db_update:
                    should_update = True
                else:
                    time_since_last_update = (now_dt - last_db_update[name]).total_seconds()
                    if time_since_last_update > 60:
                        should_update = True
                
                if should_update:
                    success = process_attendance(db_conn, name, now_dt)
                    if success:
                        last_db_update[name] = now_dt
                        trigger_beep()

    # Draw localized spatial overlays onto full-sized output matrix coordinates
    for (top, right, bottom, left), name in zip(face_locations, face_names):
        top *= 4; right *= 4; bottom *= 4; left *= 4
        color = (0, 255, 0) if name != 'Unknown' else (0, 0, 255)
        
        cv2.rectangle(frame, (left, top), (right, bottom), color, 2)
        cv2.putText(frame, name, (left, top - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)

    cv2.imshow('Smart Corporate Attendance System', frame)
    frame_count += 1

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

# ================================================================
# ---- CLEANUP ---------------------------------------------------
# ================================================================
video_capture.release()
cv2.destroyAllWindows()
db_conn.close()
print("🔒 Active runtime session ended securely. Local connection nodes released.")