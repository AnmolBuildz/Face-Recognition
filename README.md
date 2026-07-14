# Smart Face Recognition Attendance System

A real-time attendance system that uses facial recognition to automatically 
log employee time-in and time-out, with late arrival detection, MySQL-backed 
storage, and optional ESP32-CAM hardware integration.

## 🎯 Features

- **Real-time face recognition** using a live camera feed (ESP32-CAM or webcam fallback)
- **Automatic Time-In / Time-Out logging** — first detection of the day logs time-in, 
  subsequent detections update time-out
- **Late arrival detection** based on a configurable shift start time
- **Cooldown throttling** (60s) to prevent duplicate database writes from repeated detections
- **Employee lifecycle handling** — inactive/deboarded employees are automatically ignored
- **Hardware buzzer trigger** on successful recognition (via ESP32-CAM relay)
- **Secure configuration** — all credentials managed through environment variables

## 🛠️ Tech Stack

- Python
- OpenCV
- face_recognition (dlib-based facial encoding)
- MySQL
- python-dotenv (secure config management)

## 📥 Setup Instructions

### 1. Clone the repository
```bash
git clone https://github.com/AnmolBuildz/Face-Recognition.git
cd Face-Recognition
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Set up MySQL
Make sure MySQL is installed and running locally. The script will 
automatically create the required tables (`employees`, `attendance`) 
on first run.

### 4. Configure environment variables
Copy the example file and fill in your actual values:
```bash
cp .env.example .env
```
Then edit `.env` with your MySQL credentials and (optional) ESP32-CAM IP:

DB_HOST=127.0.0.1

DB_PORT=3306

DB_USER=root

DB_PASSWORD=your_mysql_password

DB_NAME=attendance_system

ESP32_IP=your_esp32_ip_address

### 5. Add face images
Create a `TestCase_Dataset/` folder in the project root and add one photo 
per person, named after them:

TestCase_Dataset/

├── John_Doe.jpg

├── Jane_Smith.jpg

### 6. Run the system
```bash
python Face_Recognition.py
```
Press **Q** to safely stop the live feed.

## 📷 Camera Source

- If an ESP32-CAM is configured and reachable, the system streams from it automatically
- If unavailable, it **falls back to your device's default webcam** — no manual switching needed

## 🗄️ Database Schema

**employees** — stores employee profile metadata (name, department, designation, salary, join date)

**attendance** — stores daily logs (time-in, time-out, total hours, late flag) linked to each employee

## 🔒 Security Note

All sensitive configuration (database password, hardware IP) is loaded from 
a local `.env` file, which is excluded from version control via `.gitignore`. 
Use `.env.example` as a reference template.

## 📌 Possible Future Improvements

- Web dashboard for live monitoring and reports
- Cloud-hosted database support
- Multi-camera support for larger office layouts

## 📫 Contact

Built by Anmol — freelance Python automation & scripting.
[Fiverr link] | [Email]
