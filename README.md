# Focus — a minimalist Streamlit task manager

Focus is a local-first, single-user todo application built with **Python, Streamlit and
plain object-oriented Python**. It pairs a calm, premium dashboard with a strict
productivity rule: **no more than 10 active tasks at a time**.

Everything is stored in one human-readable JSON file. There is no database, no
JavaScript framework, no external API and no account system.

---

## Features

- Create, edit, complete, reopen and delete tasks.
- Organise tasks into lists: **Personal**, **Work**, **Grocery**, plus custom lists.
- Due dates and optional due times with overdue / due-soon / today / tomorrow labels.
- A **My Day** view that combines flagged tasks with anything overdue or due today.
- **Next 7 Days** view grouped by day.
- **All Tasks** view grouped by list, with completed tasks collapsed.
- Sidebar search across titles, notes and subtasks.
- Filters for status, list and due-date range.
- Nested **subtasks** with a progress indicator.
- Free-form **notes** per task.
- **Plan My Day** one-click planning.
- Rolling JSON backup, atomic writes and corrupted-file quarantine.
- Hard enforcement of the **10 active task** limit in the business layer.

---

## Technology stack

| Layer | Technology |
| --- | --- |
| Language | Python 3.11+ |
| UI | Streamlit 1.50+ (tested with 1.66.1) |
| Architecture | Object-oriented Python with layers |
| Persistence | JSON file (`data/app_data.json`) |
| Styling | Custom CSS (`assets/styles.css`) + Streamlit theme config |
| Tests | `unittest` + `streamlit.testing.v1.AppTest` |
| Dependencies | Streamlit only (plus the Python standard library) |

No React, Node.js, Tailwind, external database or external API is used.

---

## Folder structure

```
TO DO List APP V2/
├── app.py                      # Entry point: page config, session bootstrap, routing
├── requirements.txt
├── README.md
├── .gitignore
├── .streamlit/
│   └── config.toml             # Native Streamlit theme tokens
├── config/
│   ├── __init__.py
│   └── settings.py             # Business rules, paths, colours, session keys
├── models/
│   ├── __init__.py
│   ├── category.py             # List entity
│   ├── subtask.py              # Checklist item entity
│   └── task.py                 # Task entity + invariants
├── repositories/
│   ├── __init__.py
│   ├── category_repository.py  # Load/save lists
│   ├── json_store.py           # Atomic file I/O, backups, corruption recovery
│   └── task_repository.py      # Load/save tasks
├── services/
│   ├── __init__.py
│   ├── category_manager.py     # List rules (defaults, uniqueness, deletion)
│   ├── reminder_manager.py     # Due-date classification and labels
│   └── task_manager.py         # Task rules + the 10-active-task guard
├── controllers/
│   ├── __init__.py
│   └── app_controller.py       # Use cases, error translation, view models
├── ui/
│   ├── __init__.py
│   ├── components.py           # Shared HTML primitives
│   ├── dashboard.py            # Main canvas, filters, alerts, view routing
│   ├── quick_add.py            # Bottom capture bar
│   ├── sidebar.py              # Profile, search, navigation, list management
│   ├── task_card.py            # Task row rendering and actions
│   ├── task_details.py         # Details dialog
│   └── theme.py                # Page configuration, CSS injection, flash messages
├── utils/
│   ├── __init__.py
│   ├── exceptions.py           # Application exception hierarchy
│   └── helpers.py              # Date parsing/formatting, ids, escaping
├── assets/
│   └── styles.css
├── data/
│   ├── .gitkeep
│   └── app_data.json           # Created automatically on first run (gitignored)
└── tests/
    ├── __init__.py
    ├── test_app_controller.py
    ├── test_app_smoke.py
    ├── test_models.py
    ├── test_reminders.py
    ├── test_repositories.py
    └── test_task_manager.py
```

---

## OOP architecture

The project uses four layers with a single, one-way dependency direction:

```
ui  →  controllers  →  services  →  repositories  →  data/app_data.json
```

| Class | Responsibility |
| --- | --- |
| `SubTask` | Checklist item. Validates its title, serialises itself. |
| `Task` | Task entity. Enforces title/notes/date invariants, exposes derived state (`is_active`, `is_overdue`, `subtask_progress`) and supports `to_dict` / `from_dict`. |
| `Category` | A list (Personal, Work, …) with a name and colour. |
| `JsonStore` | The only class that touches the file system. Atomic writes, rolling backup, corruption quarantine. |
| `TaskRepository` | Maps JSON ↔ `Task`, preserving the categories section. |
| `CategoryRepository` | Maps JSON ↔ `Category`, preserving the tasks section. |
| `TaskManager` | All task use cases and the **10-active-task invariant**. |
| `CategoryManager` | Default list seeding, create/rename/delete rules, active counts. |
| `ReminderManager` | Stateless due-date classification and human labels. |
| `AppController` | Coordinates the managers, converts exceptions into friendly results, builds view models. |
| UI modules | Rendering and widget state only. They never read JSON or enforce rules. |

Design principles:

- **Encapsulation** — task and category collections are private; callers use methods.
- **Composition** — a `Task` owns its `SubTask`s; the controller owns the managers.
- **Inheritance** — used once, for the exception hierarchy. No speculative base classes.
- **Single responsibility** — one file, one job. `app.py` contains no business logic.
- **Dependency injection** — `TaskManager(repository)` is testable without Streamlit or disk.

---

## The maximum of 10 active tasks

The rule is enforced in `services/task_manager.py`, **not** in the UI.

- An **active** task is any task with `completed == False`.
- `TaskManager.create_task()` calls `_assert_active_limit()` before creating anything and
  raises `ActiveTaskLimitError` when 10 active tasks exist.
- `TaskManager.set_completed(..., False)` re-checks the same guard: reopening a task
  consumes a slot, so it is blocked at the limit.
- Editing uses `Task.copy_with()` and replaces the task **in place** by id. It cannot
  append a task or change the active count.
- Completing or deleting a task frees a slot immediately.
- Active counts are always recalculated from the in-memory collection; nothing is cached
  across reruns.
- `_assert_invariants()` runs before **every** save, so a bad state can never be written.
- On startup, if a hand-edited file already contains more than 10 active tasks, the app
  warns the user, blocks new tasks, and still allows completing/deleting to recover.

The UI additionally shows the count, progress and a friendly banner — but disabling the
button is never the enforcement mechanism. The controller turns the exception into a
readable warning:

> You already have 10 active tasks, which is the maximum of 10. Complete or delete one
> before you create a new task.

---

## Installation requirements

- Python **3.11 or newer** (tested on 3.12)
- pip
- A modern browser
- Windows, macOS or Linux

No other system software is required.

---

## Step-by-step setup

### 1. Get the project

Place the project folder anywhere and open a terminal in it:

```bash
cd "TO DO List APP V2"
```

### 2. Create a virtual environment

**Windows (PowerShell / CMD):**

```powershell
python -m venv venv
venv\Scripts\activate
```

**macOS / Linux:**

```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Run the application

```bash
streamlit run app.py
```

Streamlit prints a local URL (normally <http://localhost:8501>) and opens it in your
browser. The first run creates `data/app_data.json` and seeds the Personal, Work and
Grocery lists.

### 5. Stop the application

Press **Ctrl + C** in the terminal that is running Streamlit.

---

## JSON data storage

All state lives in `data/app_data.json`, written atomically:

1. The current file is copied to `app_data.json.bak`.
2. The new document is written to `app_data.json.tmp`.
3. The temporary file replaces the main file with `os.replace()`.

If the JSON is malformed, the file is renamed to
`app_data.corrupt.YYYYMMDD-HHMMSS.json`, the last valid backup is restored when possible,
and the user is warned on the next page load.

Structure:

```json
{
  "schema_version": 1,
  "meta": { "updated_at": "2026-12-05T09:20:11" },
  "categories": [
    { "id": "cat_personal", "name": "Personal", "color": "#0084FF", "is_default": true }
  ],
  "tasks": [
    {
      "id": "tsk_4f9a1c7b2d10",
      "title": "Book dentist appointment",
      "category_id": "cat_personal",
      "created_at": "2026-12-05T09:12:00",
      "updated_at": "2026-12-05T09:12:00",
      "due_date": "2026-12-05",
      "due_time": "17:30",
      "completed": false,
      "completed_at": null,
      "is_my_day": true,
      "reminder_enabled": true,
      "notes": "Ask for a morning slot.",
      "subtasks": [
        { "id": "sub_a1", "title": "Find clinic phone number", "completed": true }
      ]
    }
  ]
}
```

To reset the workspace, stop the app and delete `data/app_data.json` (and the `.bak`
file). A fresh file is created on the next launch.

---

## Tests

Run the full suite from the project root:

```bash
python -m unittest discover -s tests -v
```

The suite covers:

- model validation and serialisation;
- task creation, editing, deletion and completion;
- subtask add / toggle / rename / delete;
- JSON persistence, backups and corrupted-file recovery;
- the complete 10-active-task matrix, including rejecting the 11th task, allowing new
  tasks after completion or deletion, blocking reopen at the limit, and editing not
  consuming a slot;
- reminder classification;
- controller flows and **Streamlit UI flows** through `AppTest` (quick add, the 11th-task
  warning, search, list management, details editing).

---

## Troubleshooting

| Problem | Solution |
| --- | --- |
| `streamlit is not recognized` | Activate the virtual environment, then run `pip install -r requirements.txt` again. |
| `python` opens the Microsoft Store (Windows) | Use `py -3.12 -m venv venv` and `py -3.12 -m streamlit run app.py`, or install Python from python.org and disable the Store alias. |
| Permission error when saving | Close other programs that may hold `data/app_data.json`, and make sure the folder is writable. |
| Data appears reset | Check the `data/` folder for a `.corrupt.*.json` file; the app restored the last backup. |
| Styles look plain | Confirm `assets/styles.css` exists and reload the page. |
| Port 8501 already in use | Run `streamlit run app.py --server.port 8502`. |
| Limit prevents adding tasks | That is intended. Complete or delete a task, or reopen a list item after freeing a slot. |

---

## Known limitations

- Single local user; there is no login or multi-user sync.
- Reminders are in-app only (badges, banner, toast). Streamlit cannot schedule OS
  notifications or run background jobs.
- The task details UI is a modal dialog (Streamlit's native overlay) rather than a
  JavaScript slide-over drawer; it is the closest stable native equivalent.
- Drag-and-drop reordering is not supported by Streamlit.
- Editing in two browser tabs at once is last-write-wins; the app refreshes from disk when
  it detects a changed file.

---

## Future improvements

- Recurring tasks and task templates.
- Archive instead of delete, with restore.
- Keyboard shortcuts and command palette.
- CSV / Markdown import and export.
- Weekly review statistics and streak tracking.
- Optional local notifications on desktop.
- Multi-user storage behind the same repository interface.

---

## License

MIT — free to use, modify and learn from.
