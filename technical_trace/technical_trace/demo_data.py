from technical_trace.analyzer import analyze_html
from technical_trace.models import AnalysisReport


DEMO_URL = "demo://technical-trace/synthetic-profile"

DEMO_HTML = """
<!doctype html>
<html>
<head>
  <title>Synthetic Student Portfolio</title>
  <meta name="author" content="Aarav Sharma">
  <meta name="description" content="Synthetic profile used only to demonstrate Technical Trace.">
  <meta property="og:title" content="Aarav Sharma - Student Portfolio">
  <script type="application/ld+json">
  {"@type":"Person","name":"Aarav Sharma","email":"aarav.demo@example.com",
   "alumniOf":{"name":"Example Institute of Technology"},
   "homeLocation":{"name":"Bengaluru, Karnataka"}}
  </script>
</head>
<body>
  <h1>Aarav's Portfolio</h1>
  <p>Name: Aarav Sharma</p>
  <p>Email: aarav.demo@example.com</p>
  <p>Phone: +91 98765 43210</p>
  <p>Location: Bengaluru, Karnataka</p>
  <p>University: Example Institute of Technology</p>
  <p>Hobbies: Photography and chess</p>
  <a href="https://www.instagram.com/aarav.synthetic/">Photo profile</a>
</body>
</html>
"""


def build_demo_report() -> AnalysisReport:
    """Analyze fixed synthetic data for a reliable, clearly labelled demonstration."""
    return analyze_html(DEMO_HTML, DEMO_URL)
