from django.shortcuts import render
import datetime
import os
import requests
from dotenv import load_dotenv

load_dotenv()


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

OPENWEATHER_API_KEY = os.environ.get('OPENWEATHER_API_KEY', '')
PEXELS_API_KEY = os.environ.get('PEXELS_API_KEY', '')

# A beautiful default city skyline if no image is found for the searched city.
FALLBACK_BACKGROUND = (
    'https://images.pexels.com/photos/1519088/pexels-photo-1519088.jpeg'
    '?auto=compress&cs=tinysrgb&w=1920&h=1080&fit=crop'
)

# Queries tried in order — from most specific to broadest.
# The first query that returns landscape-oriented results wins.
QUERY_TEMPLATES = [
    '{city} aesthetic travel photography golden hour',
    '{city} beautiful street colorful vibrant city',
    '{city} travel wanderlust moody scenic',
]

# Minimum aspect-ratio to accept (width / height).  Anything below this
# is too tall / portrait-like for a full-screen background.
MIN_ASPECT_RATIO = 1.3


# ---------------------------------------------------------------------------
# Background image helpers
# ---------------------------------------------------------------------------

def _score_photo(photo):
    """Score a Pexels photo for suitability as a full-screen background.

    Higher is better.  We reward:
      • Wide landscape aspect ratios
      • High resolution
      • Large file dimensions (proxy for image quality)
    """
    width = photo.get('width', 0)
    height = photo.get('height', 1)
    ratio = width / height

    score = 0

    # Strongly prefer landscape shots
    if ratio >= 1.7:      # ultrawide / cinematic
        score += 5
    elif ratio >= 1.5:    # standard landscape
        score += 4
    elif ratio >= MIN_ASPECT_RATIO:
        score += 2

    # Prefer higher resolution
    if width >= 4000:
        score += 3
    elif width >= 3000:
        score += 2
    elif width >= 2000:
        score += 1

    return score


def _best_photo_url(photos):
    """Pick the highest-scoring photo and return its landscape URL."""
    candidates = []
    for photo in photos:
        width = photo.get('width', 0)
        height = photo.get('height', 1)
        ratio = width / height

        # Skip portrait / square shots entirely
        if ratio < MIN_ASPECT_RATIO:
            continue

        candidates.append((_score_photo(photo), photo))

    if not candidates:
        return None

    candidates.sort(key=lambda pair: pair[0], reverse=True)
    best = candidates[0][1]

    # Pexels provides several pre-cropped sizes; 'landscape' is 1200×627
    # which is perfect for a background, but 'large2x' (up to 2000px wide)
    # is sharper on retina screens.
    src = best.get('src', {})
    return src.get('large2x') or src.get('landscape') or src.get('original')


def get_city_background(city):
    """Return a high-quality landscape background URL for *city*.

    Tries progressively broader Pexels queries.  Returns FALLBACK_BACKGROUND
    if every attempt fails or times out.
    """
    headers = {'Authorization': PEXELS_API_KEY}

    for template in QUERY_TEMPLATES:
        query = template.format(city=city)
        try:
            resp = requests.get(
                'https://api.pexels.com/v1/search',
                headers=headers,
                params={
                    'query': query,
                    'per_page': 15,
                    'orientation': 'landscape',
                    'size': 'large',
                },
                timeout=5,
            )
            resp.raise_for_status()
            data = resp.json()

            photos = data.get('photos', [])
            if photos:
                url = _best_photo_url(photos)
                if url:
                    return url

        except (requests.RequestException, ValueError, KeyError):
            # Network error, bad JSON, or unexpected schema — try next query
            continue

    return FALLBACK_BACKGROUND


# ---------------------------------------------------------------------------
# View
# ---------------------------------------------------------------------------

def home(request):
    city = request.POST.get('city', 'indore')

    # --- Fetch weather data ---------------------------------------------------
    weather_url = (
        f'https://api.openweathermap.org/data/2.5/weather'
        f'?q={city}&appid={OPENWEATHER_API_KEY}'
    )

    try:
        weather_resp = requests.get(
            weather_url, params={'units': 'metric'}, timeout=5
        )
        weather_resp.raise_for_status()
        weather_data = weather_resp.json()

        description = weather_data['weather'][0]['description']
        icon = weather_data['weather'][0]['icon']
        temp = weather_data['main']['temp']
    except (requests.RequestException, ValueError, KeyError, IndexError):
        description = 'Weather unavailable'
        icon = '01d'
        temp = '--'

    # --- Fetch background image -----------------------------------------------
    background_url = get_city_background(city)

    # --- Render ---------------------------------------------------------------
    return render(
        request,
        'weather/index.html',
        {
            'description': description,
            'icon': icon,
            'temp': temp,
            'day': datetime.date.today(),
            'city': city,
            'background_url': background_url,
        },
    )
