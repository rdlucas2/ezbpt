# Backend API – Copier Generator (FastAPI + Copier)
#
# Repository structure assumed (relative to this backend service):
# backend/
#   main.py
#   settings.py (optional – included below inline)
#   requirements.txt or pyproject.toml
#   Dockerfile
#   Makefile
#   templates/
#     python_click/  <-- your Copier template directory (contains copier.yml, etc.)
# frontend/
#   ... (not used here)
#
# This service exposes endpoints to:
#  - List available templates
#  - Inspect a template's questions (from copier.yml)
#  - Generate a project from a template and return a ZIP archive

```bash
# =========================================
# Example request body for POST /generate
# =========================================
# {
#   "template": "python_click",
#   "project_dir_name": "hello-cli",
#   "answers": {
#     "project_name": "Hello CLI",
#     "package_slug": "hello_cli",
#     "module_description": "A tiny greeting CLI",
#     "author_name": "Ryan Lucas",
#     "author_email": "ryan@example.com",
#     "license_name": "MIT",
#     "python_version": "3.11",
#     "version": "0.1.0"
#   }
# }
# Response: application/zip (attachment: hello-cli.zip)
```