import os, uuid
import pytest
os.environ["JWT_SECRET"]="test-suite-secret-which-is-longer-than-32-bytes"
os.environ["DATABASE_URL"]="sqlite:///./expense_test_"+str(uuid.uuid4())+".db"

@pytest.fixture(autouse=True)
def reset_auth_rate_limits():
    from app.main import _auth_attempts, _rate_lock
    with _rate_lock:
        _auth_attempts.clear()
    yield
