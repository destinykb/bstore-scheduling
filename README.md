# B Store Automated Scheduling App

A Python and Streamlit web application built to replace a manual Google Doc scheduling workflow for a 9-person campus store team. It models existing store assignment rules into one-click auto-scheduling with Google OR-Tools and centralizes availability, shift changes, and manager controls in a single mobile-friendly interface.

<img width="1720" height="1508" alt="F8F1E7E8-C08E-4525-8E81-81782FEAAE0C_1_201_a" src="https://github.com/user-attachments/assets/ae34d592-0066-42a4-9ff1-c75cffcccccf" />

## Key Features

### For Staff
* **Weekly Schedule View:** Interactive, color-coded schedule with customizable name tags (pill color and emoji) and a mobile-friendly horizontal scroll layout with pinned shift time columns.
* **Availability & Time Off:** Submit weekly open windows with 15-minute granularity, copy availability from the previous week, and log time-off notices.
* **Self-Service Shift Management:**
  * Drop assigned shifts with optional reason tracking and email alerts to the team.
  * Pick up open shifts or partial shifts instantly (with real-time 15-hour weekly limit checks).
  * Log late arrivals (`@ time`) or adjust shift time ranges directly from the schedule dialog.
* **Calendar Export:** Download weekly shifts as an `.ics` file for Google Calendar or Apple Calendar.

### For Managers
* **Automated Scheduling:** One-click schedule generation using Google OR-Tools based on employee availability, store hours, and weekly staffing rules.
* **Store Settings:** Configure open days, custom daily operating hours, and weekly notes in chronological order.
* **Change Tracking & Checklists:** Centralized log of drops, pickups, partial shifts, and time edits alongside mobile-ready opening/closing checklists.

## Tech Stack
* **Frontend & App Framework:** Python, Streamlit
* **Optimization Engine:** Google OR-Tools
* **Data Persistence:** Google Sheets API (`storage.py`)
* **UI & Styling:** Custom CSS (`ui_blocks.py`) for responsive desktop and mobile layouts

## Live Demo
* https://bstore-schedule-demo.streamlit.app/
