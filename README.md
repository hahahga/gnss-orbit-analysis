# GNSS Satellite Orbit Analysis System

## Project Overview
A comprehensive system for analyzing GNSS satellite orbits, comparing broadcast ephemeris with precise SP3 ephemeris, and visualizing satellite visibility.

## Features
- **Orbit Error Analysis**: Compare broadcast vs precise ephemeris
- **Satellite Visibility**: Calculate satellite visibility windows
- **3D Visualization**: Interactive orbit visualization
- **Accuracy Reports**: Generate RMS accuracy statistics
- **Pass Events**: Track satellite pass events

## Project Structure
```
├── app/              # Web application
│   ├── static/       # JavaScript files
│   └── templates/    # HTML templates
├── src/
│   ├── analysis.py   # Orbit error analysis
│   ├── ephemeris.py  # RINEX navigation parser
│   ├── sp3_parser.py # SP3 precise ephemeris parser
│   ├── visibility.py # Satellite visibility
│   └── utils.py      # Utility functions
└── data/             # Sample data files
```

## Key Technologies
- RINEX Navigation File Parsing
- SP3 Precise Ephemeris Processing
- Orbital Mechanics Calculations
- 3D Visualization
- FastAPI Web Framework

## Supported Data Formats
- RINEX Navigation Files (.25n, .rnx)
- SP3 Precise Ephemeris Files (.sp3)
- Compressed Files (.Z)

## Requirements
- Python 3.8+
- NumPy
- Pandas
- Matplotlib
- FastAPI
- uvicorn

## Usage
```bash
# Run orbit analysis
python src/analysis.py

# Start web application
python app/main.py
```

## Output
- 3D RMS accuracy statistics
- Satellite position errors (dX, dY, dZ)
- Visibility time windows
- CSV reports for further analysis
