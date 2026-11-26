# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Intense-Finance
from pathlib import Path

import pytest

from joomla2wp.config import Config
from joomla2wp.convert import convert

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixture_dump():
    return FIXTURES / "joomla-mini.sql"


@pytest.fixture
def fixture_sql(fixture_dump):
    return fixture_dump.read_text(encoding="utf-8")


@pytest.fixture
def fixture_images_dir():
    return FIXTURES / "images"


@pytest.fixture
def fixture_images_zip():
    return FIXTURES / "images.zip"


@pytest.fixture
def sample_config():
    return Config(
        old_hosts=["www.example.com", "example.com"],
        permalink_structure="/blog/%postname%/",
        uploads_subdir="joomla",
        posts_per_page=20,
        site_title="Fixture Site",
        canonical_host="www.example.com",
        menu_types=["main"],
        widget_areas={"sidebar": "sidebar"},
    )


@pytest.fixture
def built(fixture_dump, fixture_images_zip, sample_config):
    return convert(fixture_dump, fixture_images_zip, sample_config)
