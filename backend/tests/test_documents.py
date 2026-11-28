import io
import zipfile

import pytest

PDF = b"%PDF-1.4\n% synthetic test document\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def docx_bytes(with_macro=False):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<w:document/>")
        if with_macro:
            archive.writestr("word/vbaProject.bin", "macro")
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def documents_dir(tmp_path, monkeypatch):
    from backend import documents

    monkeypatch.setattr(documents, "DOCUMENTS_DIR", (tmp_path / "docs").resolve())


def new_request(client):
    response = client.post("/api/v1/hr/services/hr-letter/requests", json={"message": "Employment certificate"})
    assert response.status_code == 201
    return response.json()["id"]


def upload(client, path, name, data, **form):
    return client.post(path, files={"file": (name, data, "application/octet-stream")}, data=form)


def test_employee_attaches_document_to_own_request(portal):
    employee = portal.login("emp.one@example.com")
    request_id = new_request(employee)
    response = upload(employee, f"/api/v1/requests/{request_id}/documents", "passport scan.pdf", PDF,
                      description="Copy of passport")
    assert response.status_code == 201, response.text
    document = response.json()
    assert document["name"] == "passport scan.pdf" and document["description"] == "Copy of passport"
    detail = employee.get(f"/api/v1/requests/{request_id}").json()
    assert [d["id"] for d in detail["documents"]] == [document["id"]]
    assert detail["timeline"][-1]["kind"] == "document_added"
    download = employee.get(document["download_url"])
    assert download.status_code == 200 and download.content == PDF
    assert download.headers["content-disposition"].startswith("attachment;")
    assert download.headers["content-type"] == "application/pdf"
    assert "sandbox" in download.headers["content-security-policy"]


def test_unsafe_or_disguised_files_are_rejected(portal):
    employee = portal.login("emp.one@example.com")
    path = f"/api/v1/requests/{new_request(employee)}/documents"
    assert upload(employee, path, "tool.exe", b"MZ\x90\x00").status_code == 415
    assert upload(employee, path, "script.html", b"<script>").status_code == 415
    assert upload(employee, path, "fake.pdf", b"MZ\x90\x00 not a pdf").status_code == 415
    assert upload(employee, path, "photo.png", PDF).status_code == 415
    assert upload(employee, path, "macro.docx", docx_bytes(with_macro=True)).status_code == 415
    assert upload(employee, path, "empty.pdf", b"").status_code == 422
    assert upload(employee, path, "letter.docx", docx_bytes()).status_code == 201
    assert upload(employee, path, "photo.png", PNG).status_code == 201


def test_size_limit_is_configurable(portal):
    admin = portal.login("hr.admin@example.com")
    employee = portal.login("emp.one@example.com")
    path = f"/api/v1/requests/{new_request(employee)}/documents"
    admin.put("/api/v1/admin/settings", json={"document_max_mb": 1})
    big = PDF + b"0" * (1024 * 1024)
    response = upload(employee, path, "big.pdf", big)
    assert response.status_code == 413 and "1" in response.json()["detail"]
    admin.put("/api/v1/admin/settings", json={"document_allowed_types": ["png"]})
    assert upload(employee, path, "small.pdf", PDF).status_code == 415


def test_access_control(portal):
    one = portal.login("emp.one@example.com")
    two = portal.login("e1002")
    admin = portal.login("hr.admin@example.com")
    request_id = new_request(one)
    mine = upload(one, f"/api/v1/requests/{request_id}/documents", "a.pdf", PDF).json()
    # Another employee can neither download nor attach.
    assert two.get(mine["download_url"]).status_code == 404
    assert upload(two, f"/api/v1/requests/{request_id}/documents", "b.pdf", PDF).status_code == 404
    # HR can download, add a document for the employee, and keep internal ones private.
    assert admin.get(mine["download_url"]).status_code == 200
    shared = upload(admin, f"/api/v1/admin/requests/{request_id}/documents", "certificate.pdf", PDF,
                    description="Signed copy").json()
    internal = upload(admin, f"/api/v1/admin/requests/{request_id}/documents", "notes.pdf", PDF,
                      internal="true").json()
    assert internal["internal"] is True
    seen = one.get(f"/api/v1/requests/{request_id}").json()
    assert {d["name"] for d in seen["documents"]} == {"a.pdf", "certificate.pdf"}
    assert "notes.pdf" not in str(seen)
    assert one.get(internal["download_url"]).status_code == 404
    assert one.get(shared["download_url"]).status_code == 200
    kinds = [n["kind"] for n in one.get("/api/v1/notifications").json()["items"]]
    assert kinds.count("request.document") == 1  # not for the internal one
    assert len(admin.get(f"/api/v1/admin/requests/{request_id}").json()["documents"]) == 3


def test_removal_is_soft_and_audited(portal):
    employee = portal.login("emp.one@example.com")
    admin = portal.login("hr.admin@example.com")
    request_id = new_request(employee)
    document = upload(employee, f"/api/v1/requests/{request_id}/documents", "a.pdf", PDF).json()
    assert admin.get(document["download_url"]).status_code == 200
    assert admin.delete(f"/api/v1/admin/documents/{document['id']}").status_code == 204
    assert employee.get(document["download_url"]).status_code == 404
    assert employee.get(f"/api/v1/requests/{request_id}").json()["documents"] == []
    listing = admin.get("/api/v1/admin/documents?include_removed=true").json()
    assert listing["items"][0]["removed"] is True and listing["items"][0]["reference"].startswith("LTR-")
    assert admin.get("/api/v1/admin/documents").json()["total"] == 0
    actions = [e["action"] for e in admin.get("/api/v1/admin/audit-logs").json()["items"]]
    assert {"document.uploaded", "document.downloaded", "document.removed"} <= set(actions)
    assert employee.delete(f"/api/v1/admin/documents/{document['id']}").status_code == 403


def test_closed_requests_do_not_accept_employee_uploads(portal):
    employee = portal.login("emp.one@example.com")
    request_id = new_request(employee)
    employee.post(f"/api/v1/requests/{request_id}/cancel")
    assert upload(employee, f"/api/v1/requests/{request_id}/documents", "a.pdf", PDF).status_code == 409
    assert employee.get(f"/api/v1/requests/{request_id}").json()["can_attach"] is False


def test_filename_is_sanitised(portal):
    employee = portal.login("emp.one@example.com")
    request_id = new_request(employee)
    document = upload(employee, f"/api/v1/requests/{request_id}/documents", "../../etc/شهادة.pdf", PDF).json()
    assert document["name"] == "شهادة.pdf"
    download = employee.get(document["download_url"])
    assert "filename*=UTF-8''" in download.headers["content-disposition"]
