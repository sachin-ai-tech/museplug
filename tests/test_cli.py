import os, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from museplug.cli import parse_curl, slugify, generate, TEMPLATES

def test_slugify():
    assert slugify("Zoho Books!") == "zoho-books"

def test_parse_curl_never_returns_secret():
    c = parse_curl("curl -H 'Authorization: Bearer SECRET123' https://api.example.com/v1/items?api_key=SECRET123")
    assert c["host"] == "api.example.com" and c["method"] == "GET"
    assert "SECRET123" not in str(c)

def test_generate_pack():
    with tempfile.TemporaryDirectory() as d:
        base, files = generate("Razorpay", "api.razorpay.com", "bearer", "Payments",
                               ["GET /v1/payments"], ["POST /v1/refunds"], d)
        assert os.path.exists(os.path.join(base, "connector.yaml"))
        assert os.path.exists(os.path.join(base, "CONNECTOR.md"))
        doc = open(os.path.join(base, "CONNECTOR.md")).read()
        assert "approval" in doc and "Never put a key" in doc

def test_templates_indian_smb():
    for k in ["razorpay", "zoho-books", "whatsapp-business", "tally"]:
        assert k in TEMPLATES

def test_cli_template_run():
    with tempfile.TemporaryDirectory() as d:
        r = subprocess.run([sys.executable, "-m", "museplug", "generate",
                            "--template", "razorpay", "--out", d],
                           capture_output=True, text=True,
                           cwd=os.path.join(os.path.dirname(__file__), ".."))
        assert r.returncode == 0, r.stderr
        assert "Connector pack ready" in r.stdout

def test_parse_curl_strips_url_credentials_and_path_token():
    c = parse_curl("curl https://user:FAKEPASS123@api.example.com/reset/FAKETOKEN1234567890abcd")
    assert c["host"] == "api.example.com"
    assert "FAKEPASS123" not in str(c) and "FAKETOKEN" not in str(c)

def test_generate_rejects_host_injection_and_private_ip():
    import tempfile
    for host in ['a.com"\nimport os', "127.0.0.1", "169.254.169.254",
                 "api.example.com/path", "user@api.example.com"]:
        try:
            with tempfile.TemporaryDirectory() as d:
                generate("Test", host, "bearer", "desc", ["GET /"], [], d)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted unsafe host " + host)

def test_generate_rejects_newline_name_and_refuses_overwrite():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        try:
            generate("Bad\nName", "api.example.com", "bearer", "desc", ["GET /"], [], d)
            raise AssertionError("accepted newline name")
        except ValueError:
            pass
        generate("Acme", "api.example.com", "bearer", "desc", ["GET /"], [], d)
        try:
            generate("Acme", "api.example.com", "bearer", "desc", ["GET /"], [], d)
            raise AssertionError("overwrote existing pack")
        except FileExistsError:
            pass
        generate("Acme", "api.example.com", "bearer", "desc", ["GET /"], [], d, force=True)
