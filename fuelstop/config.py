"""Runtime configuration: plain environment variables, never committed. `app.py` calls
`envfile.load_dotenv()` and `envfile.load_secrets()` first, so a local `.env` and Streamlit
Cloud secrets both end up here. PROVIDER selects the data path: google | fallback | fixture."""
import os

PROVIDER = os.environ.get("PROVIDER", "fixture").lower()
EIA_API_KEY = os.environ.get("EIA_API_KEY")
GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY")          # Places + Routes (server side)
GOOGLE_MAPS_JS_KEY = os.environ.get("GOOGLE_MAPS_JS_KEY")  # separate, referrer-restricted key
MAX_PLACES_CALLS = int(os.environ.get("MAX_PLACES_CALLS", "6"))  # per search, protects quota
MAX_ROUTE_CALLS = int(os.environ.get("MAX_ROUTE_CALLS", "10"))  # stations measured per trip, 2 calls each
GROQ_API_KEY = os.environ.get("GROQ_API_KEY")        # free-tier LLM; used when set
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")  # fallback when Groq key absent


def opens_on_demo_trip(flag, provider, google_key):
    """Start from the demo trip (Sarasota → Orlando, a 27.2 mpg car) instead of the empty app?
    FUEL_DEMO_TRIP=1 or 0 decides; unset, only an app without live data does, so a visitor of the
    public demo sees an answer at once and opening the app never starts a paid search."""
    if flag:
        return flag == "1"
    return not (provider == "google" and google_key)


DEMO_TRIP = opens_on_demo_trip(os.environ.get("FUEL_DEMO_TRIP"), PROVIDER, GOOGLE_API_KEY)
# Without live EIA data, show the saved series (data/eia_weekly.csv, real and public) instead of
# a synthetic one. The test suite turns it off, so its figures do not move with the file.
USE_SAVED_SERIES = True
