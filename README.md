# Technical Trace

Technical Trace is a Python-based desktop application developed as part of my CSM216 Python Project. The idea behind this project is to help users become more aware of their digital privacy and online safety.

## Features

- **Link Safety Checker**  
  Checks URLs for common warning signs and helps users decide whether to open a link.

- **Image Privacy Scanner**  
  Scans images and screenshots for potentially sensitive information such as phone numbers, email addresses, school names and locations.

- **Privacy Exposure Score**  
  Displays an exposure score along with a graphical breakdown and an explanation of potential risks.

- **Scan History**  
  Stores previous link check results locally using SQLite.

## Technologies Used

- Python
- PySide6
- Requests
- BeautifulSoup4
- Pillow
- SQLite
- Windows OCR

## How to Run

Download and extract the repository, open the technical_trace folder and run the following commands in the terminal.

    pip install -r requirements.txt
    python main.py

## Limitations

Link safety results are based on warning signs and cannot guarantee complete safety. Image scanning accuracy depends on image quality and text readability.

## Developed By

Tiksha Dagar  
CSM216 – Python Project  
Lovely Professional University
