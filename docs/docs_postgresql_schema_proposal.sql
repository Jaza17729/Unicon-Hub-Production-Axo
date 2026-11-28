-- =============================================================================
-- Propuesta de Esquema Relacional PostgreSQL (Foundathyon) — Axo
-- Roles (Profesor / Alumno), Grupos, Calificaciones y Valoración Diagnóstica
-- Nota: Propuesta de referencia desde hack/exercises para revisión del dueño
-- de hack/backend (no modifica migraciones existentes sin aprobación).
-- =============================================================================

-- 1. Usuarios y Roles (vinculados al token validado de Foundathyon Accounts)
CREATE TABLE IF NOT EXISTS axo_users (
    user_id            TEXT PRIMARY KEY,
    role               TEXT NOT NULL CHECK (role IN ('teacher', 'student')),
    display_name       TEXT NOT NULL,
    institutional_alias TEXT,
    active_mascot      TEXT NOT NULL DEFAULT 'axolotl'
                       CHECK (active_mascot IN ('axolotl', 'jaguar', 'quetzal')),
    is_synthetic_demo  BOOLEAN NOT NULL DEFAULT FALSE,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Grupos Escolares administrados por un Profesor
CREATE TABLE IF NOT EXISTS axo_classrooms (
    classroom_id     TEXT PRIMARY KEY,
    name             TEXT NOT NULL,
    grade_band       TEXT NOT NULL,
    join_code        TEXT NOT NULL UNIQUE,
    teacher_user_id  TEXT NOT NULL REFERENCES axo_users(user_id) ON DELETE RESTRICT,
    student_capacity INTEGER NOT NULL DEFAULT 45 CHECK (student_capacity > 0),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Inscripción de Alumnos en Grupos (máx. 45 por grupo demo)
CREATE TABLE IF NOT EXISTS axo_classroom_members (
    classroom_id TEXT NOT NULL REFERENCES axo_classrooms(classroom_id) ON DELETE CASCADE,
    student_id   TEXT NOT NULL REFERENCES axo_users(user_id) ON DELETE CASCADE,
    roster_code  TEXT NOT NULL,
    joined_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (classroom_id, student_id),
    UNIQUE (classroom_id, roster_code)
);

-- 4. Banco de Ejercicios (importado desde data/exercises/exercises.json)
CREATE TABLE IF NOT EXISTS axo_exercises (
    id                  TEXT PRIMARY KEY,
    skill_id            TEXT NOT NULL,
    subject             TEXT NOT NULL CHECK (subject IN ('math', 'reading', 'spelling')),
    difficulty          TEXT NOT NULL CHECK (difficulty IN ('easy', 'medium', 'hard')),
    type                TEXT NOT NULL CHECK (type IN ('multiple_choice', 'numeric', 'short_text')),
    prompt              TEXT NOT NULL,
    passage             JSONB,
    evidence_paragraphs JSONB,
    options             JSONB,
    answer_key          JSONB NOT NULL,
    hints               JSONB NOT NULL,
    explanation         TEXT NOT NULL,
    source              TEXT NOT NULL,
    tags                JSONB
);

CREATE INDEX IF NOT EXISTS idx_axo_exercises_filter
    ON axo_exercises (subject, skill_id, difficulty);

-- 5. Examen Diagnóstico Inicial (17 reactivos) y su Valoración para el Profesor
CREATE TABLE IF NOT EXISTS axo_diagnostic_submissions (
    submission_id           TEXT PRIMARY KEY,
    student_id              TEXT NOT NULL UNIQUE REFERENCES axo_users(user_id) ON DELETE CASCADE,
    raw_answers             JSONB NOT NULL, -- Arreglo de 17 índices enteros [0..7 lectura, 8..16 matemáticas]
    lectura_correct         INTEGER NOT NULL CHECK (lectura_correct BETWEEN 0 AND 8),
    matematicas_correct     INTEGER NOT NULL CHECK (matematicas_correct BETWEEN 0 AND 9),
    lectura_initial_level   INTEGER NOT NULL CHECK (lectura_initial_level BETWEEN 1 AND 3),
    matematicas_initial_level INTEGER NOT NULL CHECK (matematicas_initial_level BETWEEN 1 AND 3),
    priority_alert          TEXT NOT NULL CHECK (priority_alert IN ('alta', 'media', 'en_ruta')),
    recommended_start_nodes JSONB NOT NULL, -- Ej. ["lectura-1a", "suma"]
    weak_skills             JSONB NOT NULL, -- Habilidades marcadas como "por_reforzar"
    skill_breakdown         JSONB NOT NULL, -- Desglose completo por habilidad para vista docente
    duration_ms             INTEGER NOT NULL CHECK (duration_ms >= 0),
    submitted_at            TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. Calificaciones por Actividad / Ronda (Prácticas libres y nodos)
CREATE TABLE IF NOT EXISTS axo_activity_grades (
    grade_id     TEXT PRIMARY KEY,
    student_id   TEXT NOT NULL REFERENCES axo_users(user_id) ON DELETE CASCADE,
    activity     TEXT NOT NULL, -- 'calculation', 'missing-number', 'error-hunt', 'word-completion', 'reading-assessment', 'skill-node'
    subject      TEXT NOT NULL CHECK (subject IN ('math', 'reading', 'spelling')),
    score        INTEGER NOT NULL CHECK (score >= 0),
    max_score    INTEGER NOT NULL CHECK (max_score > 0),
    percentage   NUMERIC(5,2) NOT NULL CHECK (percentage BETWEEN 0 AND 100),
    assisted     BOOLEAN NOT NULL DEFAULT FALSE,
    completed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_axo_grades_student
    ON axo_activity_grades (student_id, completed_at DESC);

-- 7. Intentos Individuales (Contrato compartido POST /api/v1/attempts, idempotente por attempt_id)
CREATE TABLE IF NOT EXISTS axo_exercise_attempts (
    attempt_id  TEXT PRIMARY KEY,
    student_id  TEXT NOT NULL REFERENCES axo_users(user_id) ON DELETE CASCADE,
    exercise_id TEXT NOT NULL REFERENCES axo_exercises(id) ON DELETE RESTRICT,
    skill_id    TEXT NOT NULL,
    subject     TEXT NOT NULL CHECK (subject IN ('math', 'reading', 'spelling')),
    answer      JSONB NOT NULL,
    correct     BOOLEAN NOT NULL,
    hints_used  INTEGER NOT NULL DEFAULT 0 CHECK (hints_used >= 0),
    duration_ms INTEGER NOT NULL DEFAULT 0 CHECK (duration_ms >= 0),
    xp_awarded  INTEGER NOT NULL DEFAULT 0 CHECK (xp_awarded >= 0),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_axo_attempts_student_skill
    ON axo_exercise_attempts (student_id, skill_id, created_at DESC);

-- 8. Progreso Gamificado Consolidado del Alumno (sincronizable con axo.progress.v1)
CREATE TABLE IF NOT EXISTS axo_student_progress (
    student_id       TEXT PRIMARY KEY REFERENCES axo_users(user_id) ON DELETE CASCADE,
    xp               INTEGER NOT NULL DEFAULT 0 CHECK (xp >= 0),
    level            INTEGER NOT NULL DEFAULT 1 CHECK (level >= 1),
    coins            INTEGER NOT NULL DEFAULT 0 CHECK (coins >= 0),
    mastered_nodes   JSONB NOT NULL DEFAULT '[]'::jsonb,
    placed_nodes     JSONB NOT NULL DEFAULT '[]'::jsonb,
    hints_used_total INTEGER NOT NULL DEFAULT 0 CHECK (hints_used_total >= 0),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 9. Vista SQL lista para el Panel del Profesor (Tablero de Diagnóstico y Calificaciones)
CREATE OR REPLACE VIEW v_teacher_classroom_report AS
SELECT
    c.classroom_id,
    c.name AS classroom_name,
    c.teacher_user_id,
    cm.roster_code,
    u.user_id AS student_id,
    u.display_name AS student_alias,
    u.active_mascot,
    COALESCE(d.submission_id IS NOT NULL, FALSE) AS diagnostic_completed,
    d.lectura_correct,
    d.matematicas_correct,
    d.lectura_initial_level,
    d.matematicas_initial_level,
    COALESCE(d.priority_alert, 'pendiente') AS priority_alert,
    d.weak_skills,
    d.recommended_start_nodes,
    COALESCE(p.xp, 0) AS xp,
    COALESCE(p.level, 1) AS level,
    COALESCE(p.hints_used_total, 0) AS hints_used_total,
    (
        SELECT ROUND(AVG(g.percentage), 1)
        FROM axo_activity_grades g
        WHERE g.student_id = u.user_id
    ) AS avg_activity_percentage
FROM axo_classrooms c
JOIN axo_classroom_members cm ON cm.classroom_id = c.classroom_id
JOIN axo_users u ON u.user_id = cm.student_id
LEFT JOIN axo_diagnostic_submissions d ON d.student_id = u.user_id
LEFT JOIN axo_student_progress p ON p.student_id = u.user_id
ORDER BY c.classroom_id, cm.roster_code;
