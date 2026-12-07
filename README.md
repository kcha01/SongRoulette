# SongRoulette

[![CI](https://github.com/kcha01/SongRoulette/actions/workflows/ci.yml/badge.svg)](https://github.com/kcha01/SongRoulette/actions/workflows/ci.yml)

SongRoulette is a music discovery web app that gives you one Spotify song per day.

Pick a mood, genre and era, or let the roulette surprise you with a fully random track. The app works without logging in and uses the Spotify Web API to fetch real tracks.

**Live demo:** [song-roulette-gray.vercel.app](https://song-roulette-gray.vercel.app)

![SongRoulette main page with mood, genre and era options and today's song pick](docs/screenshots/main_page.PNG)

## Features

- One daily song per visitor, no login required
- Two modes: **guided** (mood, genre, era) and **surprise me** (fully random)
- Real tracks from the Spotify Web API, filtered to skip karaoke versions, covers, sped-up edits and similar low-quality results
- The same visitor gets the same song for the rest of the day, stored in PostgreSQL
- A new song becomes available at midnight Polish time (configurable time zone)
- Rate limiting on the daily song endpoint, with a countdown shown in the UI
- Spotify access token cached for its lifetime, so a recommendation needs far fewer Spotify API calls
- Open the recommended song directly in Spotify

### Planned

- Spotify login
- Higher daily limit and song history for logged-in users
- Basic listening statistics
- Adding recommended songs to Spotify playlists

## Tech Stack

| Area | Technologies |
| --- | --- |
| Frontend | React, TypeScript, Vite, Tailwind CSS, shadcn/ui, React Router |
| Backend | Python, FastAPI, SQLAlchemy, Alembic, Pydantic |
| Database | PostgreSQL |
| Integrations | Spotify Web API (Client Credentials Flow) |
| Testing & CI | pytest, ESLint, GitHub Actions |
| Hosting | Vercel (frontend), Render (backend), Neon (PostgreSQL) |
| Local development | Docker, Docker Compose |

## How It Works

```text
User selects recommendation options
        ↓
Frontend sends a request to the FastAPI backend
        ↓
Backend checks whether this anonymous visitor already has a song for today
        ↓
If yes: return the saved song from PostgreSQL
        ↓
If no: search Spotify, filter and pick a track, save it, and return it
        ↓
Frontend displays the daily song with a Spotify link
```

The anonymous visitor ID is generated in the browser. A unique database index guarantees one song per visitor per day, even when two requests arrive at the same time.

## Project Structure

```text
SongRoulette/
├── .github/workflows/   # CI: frontend lint + build, backend tests
├── backend/
│   ├── app/
│   │   ├── core/        # settings, rate limiting
│   │   ├── database/
│   │   ├── models/
│   │   ├── routers/
│   │   ├── schemas/
│   │   ├── services/    # recommendation logic, Spotify client
│   │   └── main.py
│   ├── alembic/         # database migrations
│   ├── tests/
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── layouts/
│   │   ├── lib/
│   │   ├── pages/
│   │   ├── services/
│   │   └── types/
│   ├── vercel.json
│   └── package.json
└── docker-compose.yml
```

## Run Locally

### Prerequisites

- Docker with Docker Compose
- Git
- A Spotify Developer app ([dashboard](https://developer.spotify.com/dashboard)) for the client ID and secret

### Steps

Clone the repository:

```bash
git clone https://github.com/kcha01/SongRoulette.git
cd SongRoulette
```

Create the backend environment file and fill in your Spotify credentials:

```bash
cp backend/.env.example backend/.env
```

Start the application:

```bash
docker compose up --build
```

Run database migrations:

```bash
docker compose exec backend alembic upgrade head
```

| Service | URL |
| --- | --- |
| Frontend | http://localhost:5173 |
| Backend API | http://localhost:8000 |
| Swagger docs (development only) | http://localhost:8000/docs |

## Environment Variables

Backend (`backend/.env`):

| Variable | Description | Default |
| --- | --- | --- |
| `ENVIRONMENT` | `development` or `production` (production hides API docs and test endpoints) | `development` |
| `DATABASE_URL` | PostgreSQL connection string (SQLAlchemy + psycopg) | local Docker database |
| `SPOTIFY_CLIENT_ID` | Spotify app client ID | – |
| `SPOTIFY_CLIENT_SECRET` | Spotify app client secret | – |
| `BACKEND_CORS_ORIGINS` | Comma-separated frontend URLs allowed to call the API | `http://localhost:5173,http://127.0.0.1:5173` |
| `APP_TIMEZONE` | Time zone that decides when a new daily song becomes available | `Europe/Warsaw` |
| `SONGS_DAILY_RATE_LIMIT_PER_MINUTE` | Requests per minute per client IP | `3` |
| `SONGS_DAILY_RATE_LIMIT_PER_HOUR` | Requests per hour per client IP | `20` |

Frontend:

| Variable | Description | Default |
| --- | --- | --- |
| `VITE_API_URL` | Backend base URL | `http://localhost:8000` |

The `.env` files are ignored by Git and must never be committed.

## Tests

Backend:

```bash
cd backend
pip install -r requirements-dev.txt
pytest
```

Frontend:

```bash
cd frontend
npm ci
npm run lint
npm run build
```

GitHub Actions runs both on every push to `main` and on every pull request.

## Database Migrations

Create a new migration after changing the models:

```bash
docker compose exec backend alembic revision --autogenerate -m "migration message"
```

## API

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/health` | Application health check |
| `GET` | `/health/db` | Database health check |
| `POST` | `/songs/daily` | Get or generate today's song |

Example request:

```json
{
  "mode": "guided",
  "anonymousId": "browser-generated-id",
  "mood": "chill",
  "genre": "indie",
  "era": "2010s"
}
```

`mode` can be `guided` or `random`. In random mode only `anonymousId` is needed.

Example response:

```json
{
  "id": "spotify_track_id",
  "title": "Song Title",
  "artist": "Artist Name",
  "album": "Album Name",
  "spotifyUrl": "https://open.spotify.com/track/...",
  "coverUrl": "https://i.scdn.co/image/...",
  "tags": ["chill", "indie", "2010s"],
  "isNew": true
}
```

`isNew` is `false` when the song was already generated earlier today.

## Author

Created by Krzysztof Chamera as a portfolio project.

## License

Released under the [MIT License](LICENSE).
