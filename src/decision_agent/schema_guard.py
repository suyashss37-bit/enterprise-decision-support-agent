"""Schema-grounded SQL verification layer to block invalid tool executions."""

from __future__ import annotations

import re

_MUTATING_SQL = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|ATTACH|DETACH|PRAGMA|VACUUM)\b",
    re.IGNORECASE,
)
_TABLE_REF = re.compile(r"\b(?:FROM|JOIN)\s+([a-zA-Z_][a-zA-Z0-9_]*)", re.IGNORECASE)
_ALIAS_COL_REF = re.compile(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\.([a-zA-Z_][a-zA-Z0-9_]*)\b")
_ALIAS_DEF = re.compile(r"\b(?:FROM|JOIN)\s+([a-zA-Z_][a-zA-Z0-9_]*)\s+(?:AS\s+)?([a-zA-Z_][a-zA-Z0-9_]*)\b", re.IGNORECASE)
_SQL_KEYWORDS = {"SELECT", "FROM", "WHERE", "JOIN", "ON", "AND", "OR", "GROUP", "BY", "ORDER", "LIMIT", "AS", "DESC", "ASC"}


class SchemaValidationError(Exception):
    """Raised when a proposed SQL tool call fails schema-grounded verification."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class SchemaGuard:
    """Verifies table allowlists, read-only clauses, and qualified column references."""

    def __init__(self, schema: dict[str, list[str]]) -> None:
        self.schema = schema

    def validate(self, query: str) -> list[str]:
        cleaned = query.strip().rstrip(";")
        if not cleaned:
            raise SchemaValidationError("EMPTY_QUERY", "Query string cannot be empty.")
        if ";" in cleaned:
            raise SchemaValidationError("MULTI_STATEMENT", "Multiple SQL statements are blocked.")
        if not re.match(r"^(SELECT|WITH)\b", cleaned, re.IGNORECASE):
            raise SchemaValidationError("NON_READONLY", "Only SELECT/WITH read-only queries are allowed.")
        if _MUTATING_SQL.search(cleaned):
            raise SchemaValidationError("FORBIDDEN_OP", "Mutating or administrative SQL keywords are blocked.")

        tables = _TABLE_REF.findall(cleaned)
        if not tables:
            raise SchemaValidationError("MISSING_TABLE", "Query must reference at least one table.")
        unknown_tables = [t for t in tables if t not in self.schema]
        if unknown_tables:
            raise SchemaValidationError(
                "UNKNOWN_TABLE",
                f"Unrecognized table(s): {unknown_tables}. Available: {sorted(self.schema)}",
            )

        # Map table aliases (e.g., `FROM accounts a`) so `a.col` can be verified against `accounts`
        alias_map: dict[str, str] = {t: t for t in tables}
        for table, alias in _ALIAS_DEF.findall(cleaned):
            if alias.upper() not in _SQL_KEYWORDS and table in self.schema:
                alias_map[alias] = table

        for qualifier, column in _ALIAS_COL_REF.findall(cleaned):
            resolved_table = alias_map.get(qualifier)
            if resolved_table and column not in self.schema[resolved_table]:
                raise SchemaValidationError(
                    "UNKNOWN_COLUMN",
                    f"Column '{column}' does not exist on table '{resolved_table}'. Valid columns: {self.schema[resolved_table]}",
                )

        return tables
