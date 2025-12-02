# Football Manager - Team Planner

## Overview
A Python Flask web application for football team management. Users can upload Excel files containing player rosters with position ratings, and the app generates optimal lineups, substitution schedules, and playing time distributions.

## Features
- Excel file upload for team rosters
- Automatic lineup generation based on player ratings
- Substitution planning for fair playing time
- Support for multiple teams in one file
- First half and second half lineup views
- Playing time tracking per player

## Project Structure
```
/
├── app.py              # Main Flask application
├── templates/
│   └── index.html      # Frontend HTML template
├── requirements.txt    # Python dependencies
└── .gitignore          # Git ignore rules
```

## Technical Stack
- Python 3.11
- Flask (web framework)
- Pandas (data processing)
- NumPy (numerical operations)
- OpenPyXL (Excel file handling)
- Gunicorn (production server)

## Running the App
- Development: `python app.py` (runs on port 5000)
- Production: `gunicorn --bind=0.0.0.0:5000 --reuse-port app:app`

## Excel File Format
The uploaded Excel file should contain:
- **Name**: Player name
- **Team**: Team name
- **Position columns** (ratings 1-5):
  - Defence Left (or DL)
  - Defence Right (or DR)
  - Centre Midfield (or CM)
  - Wing Right (or RW)
  - Wing Left (or LW)
  - Attack (or AT)
  - Goalkeeper (or GK)

## Recent Changes
- December 1, 2025: Initial deployment setup on Replit
