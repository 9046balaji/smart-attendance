# SmartClass Attendance Frontend — VFSTR

React 18 + Vite + TypeScript + Tailwind CSS dashboard for SmartClass Attendance System at Vignan's Foundation for Science, Technology & Research (VFSTR), Guntur, Andhra Pradesh.

## 🚀 Quick Start

### Prerequisites
- Node.js 20+ 
- npm 9+

### Development Setup

```bash
# Install dependencies
npm install

# Copy environment example
cp .env.example .env

# Start development server
npm run dev
```

Access at: http://localhost:5173

## 📦 Build & Deploy

```bash
# Production build
npm run build

# Preview production build
npm run preview

# Lint check
npm run lint
```

## 🐳 Docker Deployment

### Build Image
```bash
docker build -t smartclass-frontend:latest .
```

### Run Container
```bash
docker run -p 3000:3000 smartclass-frontend:latest
```

### Docker Compose
```bash
# Start all services
docker compose up -d

# View logs
docker compose logs -f frontend
```

Access at: http://localhost:3000

## 🔐 Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `VITE_API_URL` | Backend API URL | `http://localhost:8000` |

## 🎯 Role-Based Access

| Page | superadmin | admin | faculty | viewer | student |
|------|------------|-------|---------|--------|---------|
| Overview | ✅ | ✅ | ✅ | ✅ | ❌ |
| Attendance | ✅ | ✅ | ✅ | ✅ | ✅ |
| Sessions | ✅ | ✅ | ✅ | ❌ | ❌ |
| Override | ✅ | ✅ | ✅ | ❌ | ❌ |
| Students | ✅ | ✅ | ❌ | ❌ | ❌ |
| Timetable | ✅ | ✅ | ✅ | ❌ | ❌ |
| Summary | ✅ | ✅ | ✅ | ✅ | ❌ |
| Devices | ✅ | ✅ | ❌ | ❌ | ❌ |
| Compliance | ✅ | ✅ | ❌ | ❌ | ❌ |
| Leave & OD | ✅ | ✅ | ✅ | ❌ | ❌ |
| Notifications | ✅ | ✅ | ❌ | ❌ | ❌ |
| Analytics | ✅ | ✅ | ✅ | ✅ | ❌ |
| MOOC | ✅ | ✅ | ❌ | ❌ | ❌ |
| Users | ✅ | ✅ | ❌ | ❌ | ❌ |
| Audit | ✅ | ❌ | ❌ | ❌ | ❌ |
| Student Portal | ❌ | ❌ | ❌ | ❌ | ✅ |

## 📁 Project Structure

```
src/
├── api/              # API client & endpoints
├── components/
│   ├── charts/       # Recharts components
│   ├── layout/       # AppLayout, Sidebar, Header
│   └── ui/           # Reusable UI components
├── hooks/            # Custom React hooks
├── pages/            # Route pages
├── store/            # Zustand stores
├── types/            # TypeScript types
└── utils/            # Utilities & constants
```

## 🎨 Design System

**Colors:**
- Background: `#0a0f1e` (darkest), `#0d1530` (base)
- Primary: `#00d4ff` (electric cyan)
- Secondary: `#7c3aed` (violet)
- Accent: `#003087` (Vignan blue)

**Fonts:**
- Headings: Sora (600/700)
- Body: DM Sans (400/500)

## 🛠 Tech Stack

- **Framework:** React 18 + Vite
- **Language:** TypeScript 5
- **Styling:** Tailwind CSS v3
- **State:** Zustand
- **Routing:** React Router v6
- **Forms:** React Hook Form + Zod
- **Charts:** Recharts
- **HTTP:** Axios + TanStack Query v5
- **Animations:** Framer Motion

## 📝 Features

- ✅ Role-based access control (RBAC)
- ✅ Real-time attendance monitoring
- ✅ R22 compliance tracking (Week 4, 8, 12, 15)
- ✅ Face recognition integration
- ✅ Manual override with audit trail
- ✅ Student self-service portal
- ✅ MOOC tracking
- ✅ Leave & OD management
- ✅ Analytics dashboard
- ✅ Responsive design (mobile-first)

## 🧪 Testing

```bash
# Run tests (when configured)
npm run test
```

## 📄 License

VFSTR Internal Use Only
