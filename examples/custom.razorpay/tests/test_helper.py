import subprocess, sys, os
H = os.path.join(os.path.dirname(__file__), '..', 'bin', 'razorpay.py')
def run(*args):
    return subprocess.run([sys.executable, H, *args], capture_output=True, text=True)
def test_list():
    assert run('list').returncode == 0
def test_write_blocked_without_approval():
    assert run('write', 'POST /v1/refunds').returncode in (2, 3)
def test_unknown_operation_blocked():
    assert run('read', 'DELETE /everything').returncode == 2
