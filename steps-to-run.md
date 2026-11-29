python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

python -m alembic -c alembic.ini upgrade head


