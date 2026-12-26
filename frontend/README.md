# SafeSite AI — Frontend (Phase 5)

React + TypeScript + Vite dashboard for the SafeSite AI construction-site safety monitoring platform.

## Technology Stack

- **Framework:** React 19, TypeScript 5.8, Vite 6
- **Routing:** React Router 7
- **HTTP Client:** Axios with Bearer JWT interceptor and centralized 401 session handling
- **UI & Charts:** Custom industrial design system (`src/index.css` — dark navy, white, safety orange), Lucide React icons, Recharts
- **Testing:** Vitest, Testing Library, jsdom

## Configuration

Copy `.env.example` to `.env` and set the backend API base URL:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1
```

> Do not place backend secrets (`MONGODB_URI`, `JWT_SECRET_KEY`, `CAMERA_ENCRYPTION_KEY`, `GROQ_API_KEY`) in frontend environment variables. Every `VITE_*` value is bundled into client-side JavaScript.

## Commands

```powershell
cd frontend
npm install
npm run dev        # Starts Vite on http://127.0.0.1:5173
npm run typecheck  # Runs tsc -b --noEmit
npm run lint       # Runs ESLint
npm run test       # Runs Vitest unit & component tests
npm run build      # Builds production bundle into frontend/dist
```

## Application Routes

| Route | Access | Backend Integration |
| :--- | :--- | :--- |
| `/login` | Public | `POST /api/v1/auth/login` |
| `/register` | Public (always `SUPERVISOR`) | `POST /api/v1/auth/register` |
| `/` | Authenticated | `/cameras`, `/incidents`, `/videos/model-status`, `/ai/status`, `/documents/knowledge-base/status` |
| `/cameras` | Authenticated (Admin writes) | `/api/v1/cameras/*` |
| `/zones` | Authenticated (Admin writes) | `/api/v1/zones/*` (includes live polygon SVG preview) |
| `/safety-rules` | Authenticated (Admin writes) | `/api/v1/safety-rules/*` |
| `/videos` | Authenticated | `/api/v1/videos/*` (multipart upload with progress & CV trigger) |
| `/incidents` | Authenticated | `/api/v1/incidents` & `PATCH /incidents/{id}/status` |
| `/incidents/:incidentId` | Authenticated | Details, protected evidence image blob fetch, `/explain` & `/explanation` |
| `/chat` | Authenticated | `GET /api/v1/ai/status`, `POST /api/v1/ai/chat` |
| `/documents` | Authenticated (Admin delete/rebuild) | `/api/v1/documents/*` & `/knowledge-base/*` |
| `/reports` | Authenticated | `/api/v1/reports/*` (daily/weekly generation & JSON download) |
| `/users` | `ADMIN` only | `/api/v1/users/*` |
| `/profile` | Authenticated | `PATCH /api/v1/users/me`, `POST /api/v1/auth/change-password` |

## Honest Backend Capability Notes

- **Notifications API:** The backend does not yet expose `/api/v1/notifications`. The header bell popover derives alerts directly from `GET /api/v1/incidents?status=OPEN&page_size=5` and labels this transparently.
- **Live RTSP Probing:** Camera online/offline status reflects stored database metadata; live RTSP stream probing is not implemented on the backend.
- **YOLO PPE Inference:** Processing uploaded videos requires installing `ultralytics` and configuring a custom PPE `.pt` weight file via `YOLO_MODEL_PATH` on the backend.
- **Dashboard Metrics:** Summary counts and charts on `/` are calculated strictly from real records returned by `GET /api/v1/cameras` and `GET /api/v1/incidents`. No mock/placeholder statistics are shown, and `POST /api/v1/reports/*` is only called when the user explicitly clicks **Generate** on `/reports`.
