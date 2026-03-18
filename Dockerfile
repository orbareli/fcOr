# ── FC26 Pack Opener ─────────────────────────────────────────────────────────
# OR-SQL TCP server is assumed to be running externally.
# Set ORSQL_HOST and ORSQL_PORT env vars to point at it.
# ─────────────────────────────────────────────────────────────────────────────
 
FROM python:3.11-slim
WORKDIR /app
# העתקת הקבצים (server.py, index.html וכל השאר) לתוך הקונטיינר
COPY . .

# חשיפת הפורט שהאתר ירוץ עליו (דינמי ב-Railway)
EXPOSE 8765

# פקודת ההרצה של השרת
CMD ["python", "server.py"] 
