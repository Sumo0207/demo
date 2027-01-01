# Odoo-Hackathon-2027

Initial project scaffold for the **College Complaint Management System** (`college_complaint_management`) targeting **Odoo 20 Community Edition**.

> **Status:** Initial repository scaffold on `main`. No models, views, security rules, or business logic have been implemented yet.

## Project Structure

```text
Odoo-Hackathon-2027/
├── .gitignore
├── README.md
├── documentation/
└── custom_addons/
    └── college_complaint_management/
        ├── __init__.py
        ├── __manifest__.py
        ├── controllers/
        ├── data/
        ├── demo/
        ├── models/
        ├── reports/
        ├── security/
        ├── static/
        │   └── src/
        │       ├── css/
        │       ├── img/
        │       ├── js/
        │       └── xml/
        └── views/
```

## Team Collaboration & Branching Workflow

This scaffold is structured so three developers can work independently with minimal merge conflicts before integrating into `main`:

| Developer | Branch | Owned Directories / Files |
| :--- | :--- | :--- |
| **Member 1 (Backend)** | `Backend` | `models/`, `controllers/` |
| **Member 2 (Frontend)** | `frontend` | `views/`, `reports/`, `static/src/` |
| **Member 3 (Security & Integration)** | `testing-&-Security` | `security/`, `data/`, `demo/`, `documentation/`, `__manifest__.py`, `__init__.py` |

### Branching Guidelines
1. Keep `main` clean as the protected baseline scaffold and verified release branch.
2. Create feature work in `Backend`, `frontend`, and `testing-&-Security` branches off `main`.
3. Coordinate model names, field names, and XML IDs before opening Pull Requests into `main`.
4. Do not modify core Odoo files or external modules (`estate`, `student_management`).
