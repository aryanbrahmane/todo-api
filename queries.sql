-- Stage 4: Direct SQL queries executed against tasks.db
-- (Run in DB Browser for SQLite -> "Execute SQL" tab or via Python sqlite3)

-- 1. List every task
SELECT * FROM tasks;

-- 2. Only completed tasks
SELECT * FROM tasks WHERE done = 1;

-- 3. Count total tasks
SELECT COUNT(*) FROM tasks;

-- 4. Mark every task completed
UPDATE tasks SET done = 1;

-- 5. Delete all completed tasks
DELETE FROM tasks WHERE done = 1;
