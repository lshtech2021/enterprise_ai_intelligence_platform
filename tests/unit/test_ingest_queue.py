from eaip_api.providers.ingest_queue import job_key, set_job_status, get_job_status
from eaip_api.settings import Settings


def test_job_key_namespace() -> None:
    assert job_key("abc").startswith("eaip:ingest:")


def test_set_job_status_without_valkey_is_noop() -> None:
    settings = Settings(valkey_url="")
    set_job_status("job-1", status="queued", settings=settings)
    assert get_job_status("job-1", settings=settings) is None
