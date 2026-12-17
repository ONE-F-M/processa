# Copyright (c) 2026, one-fm and contributors
"""Connector operation handlers: the declarative HTTP executor and the Google operation wrappers (github.py is imported by path)."""

from processa.processa_connectors.operations import gmail, google_docs, google_drive, google_slides, http

__all__ = ["gmail", "google_docs", "google_drive", "google_slides", "http"]
