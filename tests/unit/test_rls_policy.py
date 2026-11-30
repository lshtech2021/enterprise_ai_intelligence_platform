"""Smoke tests documenting expected RLS policy SQL from CORE-01 migration."""

from pathlib import Path

MIGRATION = (
    Path(__file__).resolve().parents[2]
    / "database"
    / "migrations"
    / "versions"
    / "001_core_schema_rls.py"
)


def _migration_source() -> str:
    return MIGRATION.read_text(encoding="utf-8")


def test_migration_file_exists() -> None:
    assert MIGRATION.is_file()


def test_rls_enabled_on_tenant_scoped_tables() -> None:
    src = _migration_source()
    for table in (
        "workspaces",
        "documents",
        "document_pages",
        "document_chunks",
        "audit_logs",
    ):
        assert f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY" in src
        assert f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY" in src


def test_acl_policy_predicate() -> None:
    src = _migration_source()
    assert "tenant_id = current_setting('app.tenant_id', true)::uuid" in src
    assert "acl_principals IS NULL" in src
    assert (
        "acl_principals && string_to_array(current_setting('app.principals', true), ',')"
        in src
    )


def test_acl_policies_on_documents_and_chunks() -> None:
    src = _migration_source()
    assert "CREATE POLICY tenant_acl_isolation ON documents" in src
    assert "CREATE POLICY tenant_acl_isolation ON document_chunks" in src


def test_tenant_only_policies_without_acl() -> None:
    src = _migration_source()
    assert "CREATE POLICY tenant_isolation ON workspaces" in src
    assert "CREATE POLICY tenant_isolation ON document_pages" in src
    assert "CREATE POLICY tenant_isolation ON audit_logs" in src


def test_vector_and_text_indexes() -> None:
    src = _migration_source()
    assert 'postgresql_using="hnsw"' in src or "postgresql_using='hnsw'" in src
    assert "ix_document_chunks_embedding_hnsw" in src
    assert "ix_document_chunks_content_tsv" in src
    assert 'postgresql_using="gin"' in src or "postgresql_using='gin'" in src
