# Backend Models — `college_complaint_management`

Backend ORM models and business logic for the **College Complaint Management System** (Odoo 20 Community Edition).

## Scope

Owned by **Member 1 (Backend)** per the repository workflow:

- `models/__init__.py`
- `models/complaint_category.py`
- `models/complaint.py`
- `models/README.md`

No XML views, CSS, JavaScript, security files, `__init__.py` (module root), or `__manifest__.py` were modified so Frontend and Security/Integration branches can integrate cleanly without merge conflicts.

---

## Models

### 1. `college.complaint.category` (`models/complaint_category.py`)

Represents complaint categories (seed data to be provided in `data/` XML: `Academic`, `Infrastructure`, `Hostel`, `Transportation`, `Library`, `Other`).

| Field | Type | Attributes | Description |
| :--- | :--- | :--- | :--- |
| `name` | `Char` | `required`, `index` | Category display name (trimmed, unique case-insensitively) |
| `code` | `Char` | `index` | Optional short code (trimmed & uppercased, unique when set) |
| `description` | `Text` | — | Category description |
| `sequence` | `Integer` | `default=10` | Display sort order |
| `active` | `Boolean` | `default=True` | Archive toggle |
| `color` | `Integer` | `default=0` | Odoo color index for badges/kanban |
| `complaint_ids` | `One2many` | `college.complaint` (`category_id`) | Linked complaints |
| `complaint_count` | `Integer` | `compute` | Total complaints in this category (via `_read_group`) |
| `open_complaint_count` | `Integer` | `compute` | Open (`new`, `in_progress`) complaints (via `_read_group`) |

**Database Constraints (Odoo 20 `models.UniqueIndex`):**
- `_name_unique`: Case-insensitive trimmed unique index on `name`.
- `_code_unique`: Case-insensitive trimmed partial unique index on non-empty `code`.

**Methods:**
- `action_view_complaints()`: Opens complaints filtered to this category.

---

### 2. `college.complaint` (`models/complaint.py`)

Stores student complaints and manages validation, sequence generation, status workflow, and live ORM dashboard analytics.

| Field | Type | Attributes | Description |
| :--- | :--- | :--- | :--- |
| `complaint_id` | `Char` | `required`, `readonly`, `copy=False`, `index`, `default='New'` | Auto-generated via `ir.sequence` code `college.complaint` |
| `student_name` | `Char` | `required`, `index` | Student full name |
| `student_email` | `Char` | `required`, `index` | Student email (trimmed, lowercased, regex-validated) |
| `student_phone` | `Char` | — | Optional phone (validated format, 7–15 digits) |
| `student_user_id` | `Many2one` | `res.users`, `readonly`, `copy=False`, `index`, `default=env.user` | Submitting user account (supports student record rules) |
| `title` | `Char` | `required`, `index` | Complaint subject/title |
| `description` | `Text` | `required` | Detailed complaint description |
| `category_id` | `Many2one` | `college.complaint.category`, `required`, `ondelete='restrict'`, `index` | Complaint category |
| `submission_date` | `Datetime` | `required`, `readonly`, `copy=False`, `index`, `default=now` | Creation/submission timestamp |
| `assigned_user_id` | `Many2one` | `res.users`, `ondelete='set null'`, `index` | Assigned staff member |
| `priority` | `Selection` | `low`, `medium`, `high` (`default='medium'`, `required`, `index`) | Complaint priority |
| `state` | `Selection` | `new`, `in_progress`, `resolved`, `rejected` (`default='new'`, `required`, `copy=False`, `index`) | Workflow status |
| `resolution_date` | `Datetime` | `readonly`, `copy=False` | Auto-set when resolved/rejected; cleared on reopen |
| `resolution_notes` | `Text` | — | Optional resolution/rejection remarks |

**Database Constraints (Odoo 20 `models.Constraint` / `models.UniqueIndex`):**
- `_complaint_id_unique`: `UNIQUE (complaint_id)`
- `_valid_priority`: `CHECK (priority IN ('low', 'medium', 'high'))`
- `_valid_state`: `CHECK (state IN ('new', 'in_progress', 'resolved', 'rejected'))`
- `_resolution_after_submission`: `CHECK (resolution_date IS NULL OR submission_date IS NULL OR resolution_date >= submission_date)`
- `_open_duplicate_unique`: Partial unique index on `(lower(btrim(student_email)), lower(btrim(title)), category_id) WHERE state IN ('new', 'in_progress')`

**Allowed State Transitions:**
- `new` → `in_progress`, `resolved`, `rejected`
- `in_progress` → `resolved`, `rejected`, `new`
- `resolved` → `in_progress` (reopen, clears `resolution_date`)
- `rejected` → `new` (reopen, clears `resolution_date`)

**Workflow Action Methods** (each returns an Odoo `display_notification` client action with `next: ir.actions.act_window_close` to refresh the view):
- `action_start_progress()`
- `action_resolve()`
- `action_reject()`
- `action_reset_to_new()`
- `action_assign_to_me()`

**ORM Dashboard Methods** (all respect caller ACLs and record rules — no `sudo()`):
- `get_status_counts()` → `{'total', 'new', 'in_progress', 'resolved', 'rejected'}`
- `get_priority_statistics()` → `[{'priority', 'label', 'count'}, ...]`
- `get_category_statistics()` → `[{'category_id', 'category_name', 'category_code', 'count'}, ...]` (includes active categories with 0 complaints, plus archived categories that still have visible complaints)
- `get_recent_complaints(limit=5)` → list of recent complaint dicts (capped at 50)
- `get_dashboard_stats(recent_limit=5)` → combined payload with status totals, `high_priority_complaints`, `category_stats`, `priority_stats`, and `recent_complaints`

---

## Integration Contract (For Frontend & Security/Integration)

1. **Module root `__init__.py`:**
   ```python
   from . import models
   ```
2. **Module `__manifest__.py`:**
   - Minimum dependency: `'depends': ['base']`
3. **Sequence (`data/sequence.xml`):**
   - Must define an `ir.sequence` record with `code = "college.complaint"` (e.g., prefix `CMP/%(year)s/`, padding `4`).
4. **Default Categories (`data/` XML):**
   - Create `college.complaint.category` records for: `Academic`, `Infrastructure`, `Hostel`, `Transportation`, `Library`, `Other`.
5. **Security (`security/`):**
   - Record rules can filter:
     - **Student:** `[('student_user_id', '=', user.id)]`
     - **Staff:** `[('assigned_user_id', '=', user.id)]`
     - **Administrator:** `[(1, '=', 1)]`
   - Note: `ir.model.access.csv` is required for both `college.complaint` and `college.complaint.category`.

---

## Testing Checklist (Once Integrated with Sequence & Security)

1. Create a complaint and verify `complaint_id` is generated from `ir.sequence` (not `'New'`).
2. Verify blank `student_name`, `title`, or `description` raises `ValidationError`.
3. Verify invalid `student_email` and invalid `student_phone` raise `ValidationError`.
4. Verify duplicate open complaint (same email, title, category) raises `ValidationError`, and creating again after resolving succeeds.
5. Verify state transitions (`action_start_progress`, `action_resolve`, `action_reject`, `action_reset_to_new`) populate/clear `resolution_date` and block invalid transitions (`resolved` → `rejected`).
6. Verify `complaint_id` cannot be mutated via `write()`.
7. Verify `get_dashboard_stats()` returns live PostgreSQL counts scoped to the current user's access rights.
8. Verify category name/code uniqueness and `complaint_count` / `open_complaint_count` computation.
